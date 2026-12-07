"""Auth da Torre de Controle — entrada por código enviado ao e-mail.

POST /api/auth/check-email
POST /api/auth/register-escola
POST /api/auth/verify-code
POST /api/auth/login   — 410 (a senha deixou de existir)
GET  /api/auth/me
POST /api/auth/logout
"""
from __future__ import annotations

import uuid
from typing import Any

from flask import Blueprint, jsonify, request, session
from psycopg2.extras import RealDictCursor

from plano_validade import data_iso, vencer_planos
from acesso_codigo import (
    AccessCodeError,
    _gestor_ativo,
    avisar_sponge_escola_gratuita,
    criar_escola_gratuita,
    email_valido,
    emitir_codigo_para_gestor,
    limitado,
    validar_cadastro,
    verificar_codigo,
)
from db import get_conn

bp = Blueprint("auth", __name__)

SESSION_KEY = "school_gestor"


def _text(value: Any) -> str:
    return str(value or "").strip()


def _pode_homologar(cur: Any, row: dict[str, Any]) -> bool:
    """Linha ativa em school_homologadores, ou a instituição Escola Teste."""
    cur.execute(
        """
        SELECT 1
          FROM public.school_homologadores
         WHERE gestor_id = %s AND ativo = TRUE
         LIMIT 1
        """,
        (str(row["id"]),),
    )
    if cur.fetchone():
        return True
    cur.execute(
        """
        SELECT 1
          FROM public.school_instituicoes
         WHERE id = %s
           AND (
                lower(razao_social) = 'escola teste'
                OR lower(COALESCE(dominio_email, '')) = 'escolateste.edu.br'
           )
         LIMIT 1
        """,
        (str(row["instituicao_id"]),),
    )
    return cur.fetchone() is not None


def _serialize_gestor(row: dict[str, Any], zonas: list[str], *, homologacao: bool) -> dict:
    unidade = row.get("unidade_id")
    nome_inst = row.get("instituicao_nome") or row.get("razao_social")
    return {
        "id": str(row["id"]),
        "instituicao_id": str(row["instituicao_id"]),
        "instituicao_nome": (str(nome_inst).strip() if nome_inst else None) or None,
        "unidade_id": str(unidade) if unidade else None,
        "nome": row["nome"],
        "email": row["email"],
        "cargo": row["cargo"],
        "zonas": zonas,
        "plano": (str(row.get("plano") or "pago").strip().lower() or "pago"),
        "plano_valido_ate": data_iso(row.get("plano_valido_ate")),
        "homologacao": bool(homologacao),
    }


def _load_zonas(cur: Any, gestor_id: uuid.UUID) -> list[str]:
    cur.execute(
        """
        SELECT zona
        FROM public.school_gestor_perfis
        WHERE gestor_id = %s AND ativo = TRUE
        ORDER BY zona
        """,
        (str(gestor_id),),
    )
    return [r["zona"] for r in cur.fetchall()]


def _abrir_sessao(row: dict[str, Any]) -> dict:
    with get_conn() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            zonas = _load_zonas(cur, uuid.UUID(str(row["id"])))
            homologacao = _pode_homologar(cur, row)
    user = _serialize_gestor(row, zonas, homologacao=homologacao)
    session[SESSION_KEY] = user
    session.permanent = True
    return user


@bp.post("/api/auth/login")
def login():
    return (
        jsonify({"error": "O acesso agora é por código enviado ao seu e-mail."}),
        410,
    )


@bp.post("/api/auth/check-email")
def check_email():
    if limitado("check-email", 20):
        return jsonify({"error": "Muitas tentativas. Tente de novo mais tarde."}), 429
    body = request.get_json(silent=True) or {}
    email = _text(body.get("email")).lower()
    if not email_valido(email):
        return jsonify({"error": "Informe um e-mail válido."}), 400
    with get_conn() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            gestor = _gestor_ativo(cur, email)
    if not gestor:
        return jsonify({"status": "escola_required"})
    return emitir_codigo_para_gestor(gestor)


@bp.post("/api/auth/register-escola")
def register_escola():
    if limitado("register-escola", 5):
        return jsonify({"error": "Muitas tentativas. Tente de novo mais tarde."}), 429
    body = request.get_json(silent=True) or {}
    dados = validar_cadastro(body if isinstance(body, dict) else {})
    if isinstance(dados, tuple):
        return dados
    with get_conn() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            gestor = _gestor_ativo(cur, dados["email"])
    if gestor:
        return emitir_codigo_para_gestor(gestor)
    criado = criar_escola_gratuita(dados)
    avisar_sponge_escola_gratuita(dados, criado["instituicao_id"])
    return emitir_codigo_para_gestor(criado)


@bp.post("/api/auth/verify-code")
def verify_code():
    body = request.get_json(silent=True) or {}
    email = _text(body.get("email")).lower()
    code = _text(body.get("code"))
    if not email_valido(email) or not code:
        return jsonify({"error": "Informe o e-mail e o código."}), 400
    try:
        row = verificar_codigo(email, code)
    except AccessCodeError as exc:
        payload = {"error": exc.message}
        if exc.code:
            payload["code"] = exc.code
        return jsonify(payload), 401
    user = _abrir_sessao(row)
    return jsonify({"user": user})


@bp.get("/api/auth/me")
def me():
    user = session.get(SESSION_KEY)
    if not user:
        # 200 (não 401): visita anônima é estado normal; evita ruído no DevTools.
        return jsonify({"authenticated": False, "user": None})
    # Atualiza nome da instituição / zonas ativas sem forçar relogin
    # (implicação RBAC é avaliada em runtime; isto só sincroniza o payload).
    try:
        gid = uuid.UUID(str(user.get("id") or ""))
    except (ValueError, TypeError, AttributeError):
        return jsonify({"authenticated": True, "user": user})
    try:
        with get_conn() as conn:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                instituicao_id = str(user.get("instituicao_id") or "").strip()
                if instituicao_id:
                    vencer_planos(cur, instituicao_id)
                cur.execute(
                    """
                    SELECT g.*, i.razao_social AS instituicao_nome, i.plano AS plano,
                           i.plano_valido_ate AS plano_valido_ate
                    FROM public.school_gestores g
                    JOIN public.school_instituicoes i ON i.id = g.instituicao_id
                    WHERE g.id = %s AND g.ativo = TRUE
                    LIMIT 1
                    """,
                    (str(gid),),
                )
                row = cur.fetchone()
                if not row:
                    session.pop(SESSION_KEY, None)
                    return jsonify({"authenticated": False, "user": None})
                zonas = _load_zonas(cur, gid)
                user = _serialize_gestor(row, zonas, homologacao=_pode_homologar(cur, row))
                session[SESSION_KEY] = user
    except Exception:
        pass
    return jsonify({"authenticated": True, "user": user})


@bp.post("/api/auth/logout")
def logout():
    session.pop(SESSION_KEY, None)
    return jsonify({"ok": True})
