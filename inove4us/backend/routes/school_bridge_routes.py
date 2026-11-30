"""Ponte School ↔ B2C — aceite de convite + alocações espelhadas (sessão professor)."""
from __future__ import annotations

from functools import wraps

from flask import Blueprint, jsonify, request, session

from psycopg2.extras import RealDictCursor

from db import ensure_instituicao_b2b_columns, get_conn
from services.school_academic_mirror import accept_invite_for_cliente, list_alocacoes_escola

school_bridge_bp = Blueprint("school_bridge", __name__)


def require_session(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        user = session.get("user")
        if not user or not user.get("id_clie"):
            return jsonify({"error": "Não autenticado"}), 401
        return view(*args, **kwargs)

    return wrapped


def _refresh_session_user(id_clie: int) -> dict | None:
    ensure_instituicao_b2b_columns()
    with get_conn() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                """
                SELECT id_clie, nome_clie, mail_clie, empresa_clie,
                       creditos_ia, plan_tier,
                       COALESCE(nina_onboarding_done, FALSE) AS nina_onboarding_done,
                       instituicao_b2b_id, institutional_name
                  FROM public.ctdi_clie
                 WHERE id_clie = %s
                 LIMIT 1
                """,
                (int(id_clie),),
            )
            row = cur.fetchone()
    if not row:
        return None
    inst_raw = row.get("instituicao_b2b_id")
    inst_id = str(inst_raw).strip() if inst_raw else None
    if inst_id in ("", "None", "null"):
        inst_id = None
    user = {
        "id_clie": int(row["id_clie"]),
        "nome_clie": row.get("nome_clie") or "",
        "mail_clie": row.get("mail_clie") or "",
        "empresa_clie": row.get("empresa_clie") or "",
        "creditos_ia": int(row.get("creditos_ia") or 0),
        "plan_tier": str(row.get("plan_tier") or "starter"),
        "nina_onboarding_done": bool(row.get("nina_onboarding_done")),
        "is_institutional": bool(inst_id),
        "instituicao_b2b_id": inst_id,
        "institutional_name": str(row.get("institutional_name") or "").strip() or None,
    }
    # preserva aulas_mes se já na sessão
    prev = session.get("user") or {}
    if prev.get("aulas_mes") is not None:
        user["aulas_mes"] = prev.get("aulas_mes")
    session["user"] = user
    return user


@school_bridge_bp.post("/api/school/aceitar-convite")
@require_session
def aceitar_convite():
    # Ignora email/instituicao_id/vinculo_id do corpo — só a sessão (código validado).
    _ = request.get_json(silent=True) or {}
    id_clie = int(session["user"]["id_clie"])
    mail = str(session["user"].get("mail_clie") or "").strip().lower() or None
    result = accept_invite_for_cliente(id_clie=id_clie, email=mail)
    if not result.get("ok"):
        code = result.get("code") or result.get("reason") or ""
        payload = {
            "error": result.get("reason") or "Falha ao aceitar convite.",
            "code": code,
            **{k: v for k, v in result.items() if k not in ("ok",)},
        }
        if code == "convite_nao_encontrado":
            return jsonify(payload), 403
        if code == "school_indisponivel":
            return jsonify(payload), 502
        return jsonify(payload), 400
    user = _refresh_session_user(id_clie)
    return jsonify({"ok": True, "user": user, "result": result})


@school_bridge_bp.get("/api/me/alocacoes-escola")
@require_session
def me_alocacoes_escola():
    id_clie = int(session["user"]["id_clie"])
    items = list_alocacoes_escola(id_clie)
    return jsonify({"alocacoes": items, "count": len(items)})
