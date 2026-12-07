"""Bloqueio único do plano gratuito: IA e convite de professores."""
from __future__ import annotations

from typing import Any

from flask import jsonify
from psycopg2.extras import RealDictCursor

from db import get_conn

_MENSAGENS = {
    "ia": (
        "plano_sem_ia",
        "A inteligência artificial faz parte dos planos pagos.",
    ),
    "convite": (
        "plano_sem_convite",
        "Convidar professores faz parte dos planos pagos.",
    ),
}


def plano_da_instituicao(instituicao_id: Any) -> str:
    """'gratuito' ou 'pago'. Instituição ausente ou sem coluna conta como paga."""
    iid = str(instituicao_id or "").strip()
    if not iid:
        return "pago"
    with get_conn() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                "SELECT plano FROM public.school_instituicoes WHERE id = %s",
                (iid,),
            )
            row = cur.fetchone()
    if not row:
        return "pago"
    plano = str(row.get("plano") or "pago").strip().lower()
    return "gratuito" if plano == "gratuito" else "pago"


def exigir_plano_pago(instituicao_id: Any, recurso: str):
    """None se a escola pode usar o recurso. Senão a resposta 403 do Flask.

    recurso: 'ia' ou 'convite'.
    """
    if plano_da_instituicao(instituicao_id) != "gratuito":
        return None
    code, error = _MENSAGENS.get(recurso, _MENSAGENS["ia"])
    return jsonify({"code": code, "error": error}), 403
