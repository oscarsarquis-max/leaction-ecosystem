"""Código de acesso do gestor School (LA-XXXXXX).

Regras copiadas do inove4us (db.gerar_codigo_acesso / verify_access_code):
15 minutos, uso único, 5 erros invalidam, reenvio só depois de 60 s,
aceita com ou sem o prefixo LA-, sem diferenciar maiúsculas.
Persiste só o hash.
"""
from __future__ import annotations

import os
import random
import re
import string
import time
from typing import Any

from flask import jsonify, request
from psycopg2.extras import RealDictCursor
from werkzeug.security import check_password_hash, generate_password_hash

from plano_validade import vencer_planos

from db import get_conn

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_UFS = {
    "AC", "AL", "AM", "AP", "BA", "CE", "DF", "ES", "GO", "MA", "MG", "MS",
    "MT", "PA", "PB", "PE", "PI", "PR", "RJ", "RN", "RO", "RR", "RS", "SC",
    "SE", "SP", "TO",
}
ZONAS = ("administrativo", "operacional", "pedagogico")

_HITS: dict[tuple[str, str], list[float]] = {}


class AccessCodeError(Exception):
    def __init__(self, message: str, *, code: str | None = None):
        super().__init__(message)
        self.message = message
        self.code = code


def gerar_codigo_acesso() -> str:
    sufixo = "".join(random.choices(string.ascii_uppercase + string.digits, k=6))
    return f"LA-{sufixo}"


def _canonico(code: str) -> str:
    provided = (code or "").strip().upper()
    if provided.startswith("LA-"):
        return provided
    return f"LA-{provided}" if provided else ""


def _dev_mode() -> bool:
    return os.environ.get("EMAIL_DEV_MODE", "").strip() in ("1", "true", "True", "yes")


def _client_ip() -> str:
    """IP que o nginx do School grava. X-Forwarded-For o cliente forja."""
    real = (request.headers.get("X-Real-IP") or "").strip()
    if real:
        return real
    return (request.remote_addr or "").strip() or "unknown"


def limitado(rota: str, max_por_hora: int) -> bool:
    """True se este IP já passou do limite na última hora."""
    now = time.time()
    key = (_client_ip(), rota)
    janela = [t for t in _HITS.get(key, []) if now - t < 3600]
    if len(janela) >= max_por_hora:
        _HITS[key] = janela
        return True
    janela.append(now)
    _HITS[key] = janela
    return False


def email_valido(email: str) -> bool:
    return bool(email) and len(email) <= 255 and bool(_EMAIL_RE.match(email))


def _gestor_ativo(cur: Any, email: str) -> dict[str, Any] | None:
    cur.execute(
        """
        SELECT g.id, g.nome, g.email, g.instituicao_id, i.razao_social AS escola_nome
          FROM public.school_gestores g
          JOIN public.school_instituicoes i ON i.id = g.instituicao_id
         WHERE lower(g.email) = %s AND g.ativo = TRUE
         LIMIT 1
        """,
        (email,),
    )
    return cur.fetchone()


def _idade_codigo(cur: Any, gestor_id: str) -> float | None:
    cur.execute(
        """
        SELECT EXTRACT(EPOCH FROM (now() - criado_em)) AS age_s
          FROM public.school_gestor_codigos
         WHERE gestor_id = %s
        """,
        (gestor_id,),
    )
    row = cur.fetchone()
    if not row or row.get("age_s") is None:
        return None
    return float(row["age_s"])


def _gravar_codigo(cur: Any, gestor_id: str, codigo: str) -> None:
    cur.execute(
        """
        INSERT INTO public.school_gestor_codigos (
            gestor_id, codigo_hash, criado_em, tentativas_erradas, usado_em
        ) VALUES (%s, %s, now(), 0, NULL)
        ON CONFLICT (gestor_id) DO UPDATE SET
            codigo_hash = EXCLUDED.codigo_hash,
            criado_em = now(),
            tentativas_erradas = 0,
            usado_em = NULL
        """,
        (gestor_id, generate_password_hash(codigo)),
    )


def _enviar_codigo(email: str, codigo: str, escola_nome: str) -> dict[str, Any]:
    from b2c_integration_service import dispatch_event_to_b2c

    try:
        result = dispatch_event_to_b2c(
            "SCHOOL_ACCESS_CODE",
            {"email": email, "codigo": codigo, "escola_nome": escola_nome or ""},
        )
    except Exception as exc:
        result = {"ok": False, "error": str(exc)}
    if _dev_mode():
        print(
            f"[school][DEV-MAIL] código para {email}: {codigo}",
            flush=True,
        )
        return {
            "ok": True,
            "channel": "dev_log",
            "dev_access_code": codigo,
            "b2c": result,
        }
    if not result.get("ok"):
        return {"ok": False, "channel": "email", "b2c": result}
    return {"ok": True, "channel": "email", "b2c": result}


def resposta_codigo(envio: dict[str, Any], *, email: str, resent: bool) -> Any:
    payload: dict[str, Any] = {
        "status": "code_sent",
        "channel": envio.get("channel") or "email",
        "email": email,
        "resent": resent,
    }
    if envio.get("channel") == "dev_log" and envio.get("dev_access_code"):
        payload["dev_access_code"] = envio["dev_access_code"]
    return jsonify(payload)


def emitir_codigo_para_gestor(gestor: dict[str, Any]) -> Any:
    """Gera e envia, ou devolve o aviso de espera de 60 s sem trocar o código."""
    gestor_id = str(gestor["id"])
    email = str(gestor["email"]).strip().lower()
    escola = str(gestor.get("escola_nome") or "").strip()
    with get_conn() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            age = _idade_codigo(cur, gestor_id)
            if age is not None and age < 60:
                channel = "dev_log" if _dev_mode() else "email"
                return resposta_codigo(
                    {"ok": True, "channel": channel},
                    email=email,
                    resent=False,
                )
    codigo = gerar_codigo_acesso()
    envio = _enviar_codigo(email, codigo, escola)
    if not envio.get("ok"):
        return (
            jsonify(
                {
                    "error": (
                        "Não conseguimos enviar o código agora. "
                        "Tente de novo em instantes."
                    )
                }
            ),
            502,
        )
    with get_conn() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            _gravar_codigo(cur, gestor_id, codigo)
    return resposta_codigo(envio, email=email, resent=True)


def verificar_codigo(email: str, code: str) -> dict[str, Any]:
    """Valida e marca uso. Levanta AccessCodeError. Devolve a linha do gestor."""
    email_n = (email or "").strip().lower()
    provided = _canonico(code)
    if not email_n or not provided or provided == "LA-":
        raise AccessCodeError("Código inválido para este e-mail.")

    with get_conn() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                """
                SELECT g.*, i.razao_social AS instituicao_nome, i.plano AS plano,
                       i.plano_valido_ate AS plano_valido_ate,
                       c.codigo_hash, COALESCE(c.tentativas_erradas, 0) AS tentativas,
                       c.usado_em, c.criado_em
                  FROM public.school_gestores g
                  JOIN public.school_instituicoes i ON i.id = g.instituicao_id
                  JOIN public.school_gestor_codigos c ON c.gestor_id = g.id
                 WHERE lower(g.email) = %s AND g.ativo = TRUE
                 LIMIT 1
                """,
                (email_n,),
            )
            row = cur.fetchone()
            if not row:
                raise AccessCodeError("Código inválido para este e-mail.")

            gestor_id = str(row["id"])
            tentativas = int(row.get("tentativas") or 0)
            if tentativas >= 5:
                raise AccessCodeError(
                    "Código bloqueado após muitas tentativas. Solicite um novo.",
                    code="codigo_bloqueado",
                )

            cur.execute(
                "SELECT (%s::timestamptz) <= (now() - interval '15 minutes') AS expired",
                (row.get("criado_em"),),
            )
            expired_row = cur.fetchone() or {}
            if bool(expired_row.get("expired")):
                raise AccessCodeError(
                    "Código expirado. Solicite um novo.",
                    code="codigo_expirado",
                )

            if row.get("usado_em") is not None:
                raise AccessCodeError("Código inválido para este e-mail.")

            if not check_password_hash(row.get("codigo_hash") or "", provided):
                cur.execute(
                    """
                    UPDATE public.school_gestor_codigos
                       SET tentativas_erradas = COALESCE(tentativas_erradas, 0) + 1
                     WHERE gestor_id = %s
                 RETURNING tentativas_erradas
                    """,
                    (gestor_id,),
                )
                upd = cur.fetchone() or {}
                new_t = int(upd.get("tentativas_erradas") or tentativas + 1)
                falha = AccessCodeError(
                    "Código bloqueado após muitas tentativas. Solicite um novo.",
                    code="codigo_bloqueado",
                ) if new_t >= 5 else AccessCodeError("Código inválido para este e-mail.")
            else:
                falha = None
                cur.execute(
                    """
                    UPDATE public.school_gestor_codigos
                       SET usado_em = now()
                     WHERE gestor_id = %s
                       AND usado_em IS NULL
                    """,
                    (gestor_id,),
                )
            if vencer_planos(cur, str(row["instituicao_id"])):
                row["plano"] = "gratuito"
            limpo = dict(row)
    if falha is not None:
        raise falha
    for key in ("codigo_hash", "tentativas", "usado_em", "criado_em", "senha_hash"):
        limpo.pop(key, None)
    return limpo


def _texto(value: Any, limite: int) -> str:
    return str(value or "").strip()[:limite]


def validar_cadastro(body: dict[str, Any]) -> dict[str, str] | tuple[Any, int]:
    nome = _texto(body.get("nome"), 200)
    email = _texto(body.get("email"), 255).lower()
    escola = _texto(body.get("escola"), 255)
    cidade = _texto(body.get("cidade"), 120)
    uf = _texto(body.get("uf"), 2).upper()
    if len(nome) < 2:
        return jsonify({"error": "Informe o seu nome."}), 400
    if not email_valido(email):
        return jsonify({"error": "Informe um e-mail válido."}), 400
    if len(escola) < 2:
        return jsonify({"error": "Informe o nome da escola."}), 400
    if len(cidade) < 2:
        return jsonify({"error": "Informe a cidade."}), 400
    if uf not in _UFS:
        return jsonify({"error": "Informe a UF."}), 400
    return {"nome": nome, "email": email, "escola": escola, "cidade": cidade, "uf": uf}


def criar_escola_gratuita(dados: dict[str, str]) -> dict[str, Any]:
    """Cria instituição, gestor, 3 zonas e licenças zeradas. Uma transação."""
    dominio = dados["email"].split("@", 1)[1]
    with get_conn() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                """
                INSERT INTO public.school_instituicoes (
                    razao_social, cnpj, dominio_email, status, plano, cidade, uf
                ) VALUES (%s, NULL, %s, 'ativa', 'gratuito', %s, %s)
                RETURNING id
                """,
                (dados["escola"], dominio, dados["cidade"], dados["uf"]),
            )
            instituicao_id = str(cur.fetchone()["id"])
            cur.execute(
                """
                INSERT INTO public.school_gestores (
                    instituicao_id, nome, email, senha_hash, cargo, ativo
                ) VALUES (%s, %s, %s, NULL, 'Diretor', TRUE)
                RETURNING id
                """,
                (instituicao_id, dados["nome"], dados["email"]),
            )
            gestor_id = str(cur.fetchone()["id"])
            for zona in ZONAS:
                cur.execute(
                    """
                    INSERT INTO public.school_gestor_perfis (gestor_id, zona, ativo)
                    VALUES (%s, %s, TRUE)
                    """,
                    (gestor_id, zona),
                )
            cur.execute(
                """
                INSERT INTO public.school_licencas (
                    instituicao_id, total_assentos, assentos_em_uso
                ) VALUES (%s, 0, 0)
                ON CONFLICT (instituicao_id) DO NOTHING
                """,
                (instituicao_id,),
            )
    return {
        "id": gestor_id,
        "email": dados["email"],
        "escola_nome": dados["escola"],
        "instituicao_id": instituicao_id,
    }


def avisar_sponge_escola_gratuita(dados: dict[str, str], instituicao_id: str) -> None:
    """Mesmo encaminhamento do tracking. Falha não desfaz a escola."""
    from tracking_routes import encaminhar_evento_crm

    try:
        encaminhar_evento_crm(
            tipo_evento="escola_gratuita_criada",
            id_sessao=instituicao_id,
            url_pagina="/acesso",
            ip_real=_client_ip(),
            user_agent=(request.headers.get("User-Agent") or "")[:500],
        )
    except Exception as exc:
        print(f"[school] CRM escola gratuita: {exc}", flush=True)
