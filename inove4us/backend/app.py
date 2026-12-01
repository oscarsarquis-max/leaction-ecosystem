"""API Flask — inove4us (Mesa do Inovador autônoma)."""

from __future__ import annotations

import mimetypes
import os
import re
import sys

from dotenv import load_dotenv
from flask import Flask, jsonify, request, send_from_directory, session
from flask_cors import CORS

# Python slim / alguns hosts não registram WebP — necessário para /imagens/**/*.webp
mimetypes.add_type("image/webp", ".webp")

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
# Em produção (ECS), a task definition prevalece. Nunca sobrescrever com .env
# local/bakeado (já vimos ACTION_HUB_API_URL=localhost apagar o Hub em prod).
_is_prod = (os.environ.get("INOVE4US_ENV") or os.environ.get("FLASK_ENV") or "").lower() in (
    "production",
    "prod",
)
if not _is_prod:
    # Local: .env da raiz prevalece sobre env herdado do shell (ex.: DB_NAME
    # de outro app no mesmo terminal). Em produção a task definition manda.
    load_dotenv(os.path.join(ROOT, ".env"), override=True)
    # backend/.env só completa chaves ainda ausentes.
    load_dotenv(os.path.join(os.path.dirname(__file__), ".env"), override=False)

sys.path.insert(0, os.path.dirname(__file__))

from db import (  # noqa: E402
    AccessCodeError,
    access_code_age_seconds,
    aulas_simples_quota,
    create_lead_solicitacao,
    dismiss_hub_notice,
    ensure_creditos_ia_column,
    find_cliente_by_email,
    get_creditos_ia,
    list_active_hub_notices,
    set_nina_onboarding_done,
    upsert_access_code,
    verify_access_code,
)
from institutional_ia_credits import (  # noqa: E402
    ensure_credito_ia_concessoes_table,
)
from mail import send_access_code_email  # noqa: E402
from paneldx_port.inovador_routes import inovador_bp  # noqa: E402
from wizard_routes import wizard_bp  # noqa: E402
from agenda_routes import agenda_bp  # noqa: E402
from desafios_routes import desafios_bp  # noqa: E402
from webhook_routes import webhook_bp  # noqa: E402
from webhook_school_routes import webhook_school_bp  # noqa: E402
from school_integracao_routes import school_integracao_bp  # noqa: E402
from feedback_routes import feedback_bp  # noqa: E402
from version_info import version_payload  # noqa: E402
from billing_routes import billing_bp  # noqa: E402
from tracking_routes import tracking_bp  # noqa: E402
from daily_routes import daily_bp  # noqa: E402  (reexport → routes.daily_routes)
from gatekeeper_routes import register_gatekeeper  # noqa: E402
from cms_noticias_routes import cms_noticias_bp  # noqa: E402
from assistente_chat_routes import assistente_chat_bp  # noqa: E402
from instituicoes_routes import instituicoes_bp  # noqa: E402
from cursos_disciplinas_routes import cursos_disciplinas_bp  # noqa: E402
from importacoes_routes import importacoes_bp  # noqa: E402
from kanban_pei_routes import kanban_pei_bp  # noqa: E402
from school_bridge_routes import school_bridge_bp  # noqa: E402


EMAIL_RE = re.compile(
    r"^[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9]"
    r"(?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?"
    r"(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)+$"
)


def _valid_email(value: str) -> bool:
    email = (value or "").strip()
    return bool(email) and len(email) <= 254 and bool(EMAIL_RE.match(email))


def _is_solicitacao_ativa(cliente: dict) -> bool:
    """Solicitação ativa = registro com e-mail em ctdi_clie."""
    return bool(cliente and cliente.get("id_clie") and cliente.get("mail_clie"))


def _session_user(cliente: dict) -> dict:
    id_clie = cliente["id_clie"]
    try:
        quota = aulas_simples_quota(int(id_clie))
    except Exception:
        quota = None
    inst_raw = cliente.get("instituicao_b2b_id")
    inst_id = str(inst_raw).strip() if inst_raw else None
    if inst_id in ("", "None", "null"):
        inst_id = None
    inst_name = str(cliente.get("institutional_name") or "").strip() or None
    return {
        "id_clie": id_clie,
        "nome_clie": cliente.get("nome_clie") or "",
        "mail_clie": cliente.get("mail_clie") or "",
        "empresa_clie": cliente.get("empresa_clie") or "",
        "creditos_ia": int(cliente.get("creditos_ia") or 0),
        "plan_tier": str(cliente.get("plan_tier") or "starter"),
        "nina_onboarding_done": bool(cliente.get("nina_onboarding_done")),
        "aulas_mes": quota,
        # Chave Mestra UX: solo vs institucional (School B2B)
        "is_institutional": bool(inst_id),
        "instituicao_b2b_id": inst_id,
        "institutional_name": inst_name,
    }


def _grant(cliente: dict, message: str, *, status_code: int = 200, extra: dict | None = None):
    session.permanent = True
    session["user"] = _session_user(cliente)
    payload = {
        "status": "granted",
        "user": session["user"],
        "message": message,
    }
    if extra:
        payload.update(extra)
    return jsonify(payload), status_code


def _send_access_code_for_cliente(cliente: dict, email: str):
    """Gera/envia código sem abrir sessão. Respeita cooldown de 60s (resent:false)."""
    id_clie = int(cliente["id_clie"])
    age = access_code_age_seconds(id_clie)
    if age is not None and age < 60:
        channel = (
            "dev_log"
            if os.environ.get("EMAIL_DEV_MODE", "").strip() in ("1", "true", "True", "yes")
            else "email"
        )
        return (
            jsonify(
                {
                    "status": "code_sent",
                    "email": email,
                    "channel": channel,
                    "resent": False,
                    "message": "Código já enviado. Aguarde um momento antes de solicitar outro.",
                }
            ),
            200,
        )

    access_code = upsert_access_code(id_clie)
    mail_info = send_access_code_email(email, access_code)
    channel = mail_info.get("channel")
    payload = {
        "status": "code_sent",
        "email": email,
        "channel": channel,
        "resent": True,
        "message": "Código gerado e enviado. Informe-o para entrar.",
    }
    if channel == "dev_log":
        payload["dev_access_code"] = access_code
        payload["message"] = (
            "Modo local (EMAIL_DEV_MODE): o código não é enviado por e-mail. "
            "Use o código exibido abaixo."
        )
    return jsonify(payload), 200


def create_app() -> Flask:
    static_dir = os.path.join(os.path.dirname(__file__), "static")
    # Não usar static_url_path="" — ele sombreia /assets do Vite e devolve 404.
    app = Flask(__name__, static_folder=None)
    is_prod = os.environ.get("FLASK_ENV", "").lower() == "production" or os.environ.get(
        "INOVE4US_ENV", ""
    ).lower() == "production"
    app.secret_key = os.environ.get("SECRET_KEY", "inove4us-dev-secret")
    app.config.update(
        SESSION_COOKIE_NAME="inove4us_session",
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=is_prod,
        PERMANENT_SESSION_LIFETIME=60 * 60 * 24 * 14,
    )

    default_origin = (
        "https://inove4us.com.br"
        if is_prod
        else "http://localhost:5174"
    )
    origins = [
        o.strip()
        for o in os.environ.get("CORS_ORIGINS", default_origin).split(",")
        if o.strip()
    ]
    CORS(app, supports_credentials=True, origins=origins)

    try:
        ensure_creditos_ia_column()
    except Exception as exc:
        print(f"[inove4us] aviso creditos_ia: {exc}", file=sys.stderr)
    try:
        ensure_credito_ia_concessoes_table()
    except Exception as exc:
        print(f"[inove4us] aviso credito_ia_concessoes: {exc}", file=sys.stderr)

    # Oficina do Inovador — cópia fiel do PanelDX (inovador_dashboard + APIs)
    app.register_blueprint(inovador_bp, url_prefix="/inovador")
    # Fluxo guiado Mesa do Inovador (wizard 4 etapas)
    app.register_blueprint(wizard_bp)
    # Agenda executiva (calendário + compromissos)
    app.register_blueprint(agenda_bp)
    app.register_blueprint(desafios_bp)
    # Action Hub — webhooks S2S (sem login de sessão)
    app.register_blueprint(webhook_bp)
    # Ponte interna School → B2C (JWT HS256 / METHODOLOGY_OVERRIDE_UPDATED)
    app.register_blueprint(webhook_school_bp)
    # School → B2C (comunicados / mural + planejamento escolar)
    app.register_blueprint(school_integracao_bp)
    # Billing — proxy S2S checkout (secret fica só no backend)
    app.register_blueprint(billing_bp)
    # Programa de Co-criação — ideias / bugs / melhorias
    app.register_blueprint(feedback_bp)
    # Action-Sponge — proxy de tracking PLG (S2S → gateway :4001)
    app.register_blueprint(tracking_bp)
    # Vetor Dia a Dia — aulas simples (~50 min); schema via migration 007 (ainda pendente em prod)
    app.register_blueprint(daily_bp)
    # Headless CMS — notícias do Action Hub (cache S2S + graceful degradation)
    app.register_blueprint(cms_noticias_bp)
    # Assistente de navegação (árvore CMS + fallback local)
    app.register_blueprint(assistente_chat_bp)
    app.register_blueprint(instituicoes_bp)
    app.register_blueprint(cursos_disciplinas_bp)
    app.register_blueprint(school_bridge_bp)
    app.register_blueprint(importacoes_bp)
    # Adaptação Inclusiva (PEI) — subcards do Kanban via IA
    app.register_blueprint(kanban_pei_bp)
    # Gatekeeper (lock/unlock/bypass) — mesmo contrato mudaedu/PanelDX
    register_gatekeeper(app)

    @app.get("/api/health")
    def health():
        return jsonify(
            version_payload(
                ok=True,
                db=os.environ.get("DB_NAME"),
            )
        )

    @app.get("/api/auth/me")
    def auth_me():
        user = session.get("user")
        if not user:
            return jsonify({"authenticated": False, "user": None})

        # Saldo fresco do banco (webhook Hub atualiza ctdi_clie.creditos_ia)
        email = str(user.get("mail_clie") or "").strip().lower()
        id_clie = user.get("id_clie")
        try:
            notices = list_active_hub_notices(email) if email else []
            cliente = find_cliente_by_email(email) if email else None
            if cliente:
                fresh_user = {**_session_user(cliente), "hub_notices": notices}
                session["user"] = _session_user(cliente)
                return jsonify({"authenticated": True, "user": fresh_user})

            if id_clie:
                fresh = get_creditos_ia(int(id_clie))
                session["user"] = {**user, "creditos_ia": fresh}
                return jsonify(
                    {
                        "authenticated": True,
                        "user": {**session["user"], "hub_notices": notices},
                    }
                )
        except Exception as exc:
            print(f"[inove4us] auth/me refresh creditos: {exc}", file=sys.stderr)

        return jsonify({"authenticated": True, "user": user})

    @app.post("/api/notices/<int:notice_id>/dismiss")
    def dismiss_notice(notice_id: int):
        user = session.get("user")
        if not user:
            return jsonify({"error": "Não autenticado"}), 401
        email = str(user.get("mail_clie") or "").strip().lower()
        if not email:
            return jsonify({"error": "Sessão sem e-mail"}), 400
        ok = dismiss_hub_notice(email, notice_id)
        return jsonify({"ok": ok, "id": notice_id}), 200 if ok else 404

    @app.post("/api/auth/check-email")
    def check_email():
        data = request.get_json(silent=True) or {}
        email = str(data.get("email") or "").strip().lower()
        if not _valid_email(email):
            return jsonify({"error": "Informe um e-mail válido."}), 400

        try:
            cliente = find_cliente_by_email(email)
        except Exception as exc:
            print(f"[inove4us] DB error check-email: {exc}", file=sys.stderr)
            return jsonify({"error": "Falha ao consultar o banco de dados."}), 500

        if cliente and _is_solicitacao_ativa(cliente):
            try:
                return _send_access_code_for_cliente(cliente, email)
            except Exception as exc:
                print(f"[inove4us] DB error check-email code: {exc}", file=sys.stderr)
                return jsonify({"error": "Falha ao gerar o código de acesso."}), 500

        return jsonify(
            {
                "status": "lead_required",
                "email": email,
                "message": "Complete o cadastro rápido para receber o código de acesso.",
            }
        )

    @app.post("/api/auth/register-lead")
    def register_lead():
        data = request.get_json(silent=True) or {}
        nome = str(data.get("nome") or data.get("nome_clie") or "").strip()
        email = str(data.get("email") or data.get("mail_clie") or "").strip().lower()
        empresa = str(data.get("empresa") or data.get("empresa_clie") or "").strip()

        if not nome:
            return jsonify({"error": "Informe o nome."}), 400
        if not _valid_email(email):
            return jsonify({"error": "Informe um e-mail válido."}), 400
        # empresa é opcional no cadastro freemium

        try:
            existente = find_cliente_by_email(email)
            if existente and _is_solicitacao_ativa(existente):
                # Conta existente: não abre sessão — mesmo fluxo do check-email.
                return _send_access_code_for_cliente(existente, email)

            cliente = create_lead_solicitacao(nome=nome, email=email, empresa=empresa)
            resp, status = _send_access_code_for_cliente(cliente, email)
            return resp, 201 if status == 200 else status
        except ValueError as ve:
            return jsonify({"error": str(ve)}), 400
        except Exception as exc:
            print(f"[inove4us] DB error register-lead: {exc}", file=sys.stderr)
            return jsonify({"error": "Falha ao gravar a solicitação."}), 500

    @app.post("/api/auth/verify-code")
    def verify_code():
        data = request.get_json(silent=True) or {}
        email = str(data.get("email") or "").strip().lower()
        code = str(data.get("code") or data.get("access_code") or "").strip()

        if not _valid_email(email):
            return jsonify({"error": "Informe um e-mail válido."}), 400
        if not code:
            return jsonify({"error": "Informe o código recebido."}), 400

        try:
            cliente = verify_access_code(email, code)
        except AccessCodeError as ace:
            payload = {"error": ace.message}
            if ace.code:
                payload["code"] = ace.code
            return jsonify(payload), 401
        except Exception as exc:
            print(f"[inove4us] DB error verify-code: {exc}", file=sys.stderr)
            return jsonify({"error": "Falha ao validar o código."}), 500

        return _grant(cliente, "Código validado. Acesso liberado.")

    @app.post("/api/auth/logout")
    def logout():
        """Encerra a sessão e expira o cookie (evita /auth/me reautenticar)."""
        session.clear()
        session.modified = True
        resp = jsonify({"ok": True, "authenticated": False})
        cookie_name = app.config.get("SESSION_COOKIE_NAME", "inove4us_session")
        resp.set_cookie(
            cookie_name,
            "",
            expires=0,
            max_age=0,
            httponly=True,
            samesite=app.config.get("SESSION_COOKIE_SAMESITE", "Lax"),
            secure=bool(app.config.get("SESSION_COOKIE_SECURE")),
            path="/",
        )
        return resp

    @app.post("/api/auth/nina-onboarding")
    def nina_onboarding():
        """Marca ou reinicia o onboarding da Nina (fonte da verdade no DB)."""
        user = session.get("user")
        if not user or not user.get("id_clie"):
            return jsonify({"error": "Não autenticado"}), 401

        data = request.get_json(silent=True) or {}
        reset = bool(data.get("reset"))
        done = False if reset else bool(data.get("done", True))

        try:
            ok = set_nina_onboarding_done(int(user["id_clie"]), done)
        except Exception as exc:
            print(f"[inove4us] nina-onboarding: {exc}", file=sys.stderr)
            return jsonify({"error": "Falha ao gravar onboarding."}), 500

        if not ok:
            return jsonify({"error": "Cliente não encontrado."}), 404

        session["user"] = {**user, "nina_onboarding_done": done}
        return jsonify(
            {
                "ok": True,
                "nina_onboarding_done": done,
                "user": session["user"],
            }
        )

    @app.get("/imagens/<path:filename>")
    def serve_imagens(filename: str):
        return send_from_directory(os.path.join(static_dir, "imagens"), filename)

    # SPA React (Vite build) — em produção o Dockerfile gera frontend/dist
    spa_dir = os.environ.get("SPA_DIR") or os.path.join(ROOT, "frontend", "dist")
    if os.path.isdir(spa_dir):

        @app.get("/", defaults={"path": ""})
        @app.get("/<path:path>")
        def spa_fallback(path: str):
            # /api e /inovador já têm rotas próprias; /imagens tem rota dedicada
            if path.startswith("api/") or path.startswith("inovador") or path.startswith("internal"):
                return jsonify({"error": "Not found"}), 404
            candidate = os.path.join(spa_dir, path)
            if path and os.path.isfile(candidate):
                return send_from_directory(spa_dir, path)
            return send_from_directory(spa_dir, "index.html")

    return app


app = create_app()


if __name__ == "__main__":
    port = int(os.environ.get("FLASK_PORT", os.environ.get("PORT", "5010")))
    app.run(host="0.0.0.0", port=port, debug=not os.environ.get("INOVE4US_ENV") == "production")
