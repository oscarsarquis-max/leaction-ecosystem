"""Entrada por código de e-mail (GESTAO-030) — um jeito só de entrar, para todos.

As regras seguem a entrada por código do inove4us: um código ativo por conta (o
pedido novo substitui o anterior), comparação normalizada e envio pelo SES. O que
o inove4us não tem hoje e o desenho pede fica explícito nas configurações
(`GESTAO_CODIGO_*`): validade de 15 minutos, 5 tentativas por código e limite de
pedidos por e-mail e por IP (a rota responde sempre 204, sem revelar nada).

Só o HMAC do código fica guardado, como o token de sessão.
"""

from __future__ import annotations

import hmac
import logging
import os
import re
import secrets
from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.domain.acessos import acessos
from app.domain.auth import _emitir_sessao, agora, digest, normalizar_usuario
from app.domain.errors import AuthError
from app.models.assinatura import CodigoAcesso
from app.models.usuarios import Usuario

log = logging.getLogger("gestao.codigos")

_EMAIL_RE = re.compile(r"^[^@\s]{1,64}@[^@\s]{1,255}\.[^@\s]{2,}$")


def email_valido(email: str) -> bool:
    return bool(_EMAIL_RE.match(email or "")) and len(email) <= 200


def _hash_codigo(settings: Settings, email: str, codigo: str) -> str:
    return digest(settings.session_secret, f"codigo:{email}:{codigo}")


def _usuario_do_email(db: Session, email: str) -> Usuario | None:
    """A conta do e-mail: pelo login, ou pela caixa de contato quando ela é única."""
    usuario = db.scalar(select(Usuario).where(Usuario.usuario == email))
    if usuario is not None:
        return usuario
    candidatos = db.scalars(
        select(Usuario).where(Usuario.email_contato == email, Usuario.ativo.is_(True))
    ).all()
    return candidatos[0] if len(candidatos) == 1 else None


def _destino(db: Session, email: str) -> str:
    """Para onde o código vai: o `email_contato` da conta, quando existe; senão o próprio e-mail."""
    usuario = db.scalar(select(Usuario).where(Usuario.usuario == email))
    if usuario is not None and (usuario.email_contato or "").strip():
        return usuario.email_contato.strip().lower()
    return email


def _dentro_do_limite(db: Session, settings: Settings, email: str, ip: str) -> bool:
    janela = agora() - timedelta(hours=1)
    por_email = db.scalar(
        select(func.count())
        .select_from(CodigoAcesso)
        .where(CodigoAcesso.email == email, CodigoAcesso.criado_em >= janela)
    )
    if int(por_email or 0) >= settings.codigo_max_por_email_hora:
        return False
    if ip:
        por_ip = db.scalar(
            select(func.count())
            .select_from(CodigoAcesso)
            .where(CodigoAcesso.ip == ip, CodigoAcesso.criado_em >= janela)
        )
        if int(por_ip or 0) >= settings.codigo_max_por_ip_hora:
            return False
    return True


def _enviar_codigo_email(para: str, codigo: str) -> str:
    """Envia o código pelo SES (`GESTAO_SES_*`). Devolve o MessageId."""
    if (os.environ.get("GESTAO_SES_SIMULADO") or "").strip() == "1":
        return "simulado"
    from app.domain.demo import _enviar_email_ses, _remetente

    corpo = (
        "Seu código de entrada no Gestão é:\n\n"
        f"{codigo}\n\n"
        "Ele vale por 15 minutos. Se você não pediu este código, ignore esta mensagem.\n"
    )
    return _enviar_email_ses(
        de=_remetente(), para=para, assunto="Seu código de entrada — Gestão", corpo=corpo
    )


def solicitar_codigo(db: Session, settings: Settings, *, email: str, ip: str) -> str | None:
    """Gera e envia o código. Devolve o código (a rota ignora) ou `None` se nada foi enviado.

    Nunca levanta: e-mail inválido, sessão não configurada, limite de pedidos ou
    falha de envio terminam em `None`/log — a rota responde sempre 204.
    """
    email = normalizar_usuario(email)
    if not email_valido(email) or not settings.session_ready:
        return None
    if not _dentro_do_limite(db, settings, email, ip):
        log.info("código não enviado para %s: limite de pedidos", email)
        return None
    # Um código ativo por e-mail: o novo substitui o anterior.
    for anterior in db.scalars(
        select(CodigoAcesso).where(
            CodigoAcesso.email == email, CodigoAcesso.usado_em.is_(None)
        )
    ).all():
        anterior.usado_em = agora()
    codigo = f"{secrets.randbelow(1_000_000):06d}"
    db.add(
        CodigoAcesso(
            email=email,
            codigo_hash=_hash_codigo(settings, email, codigo),
            ip=(ip or "")[:80] or None,
            expira_em=agora() + timedelta(minutes=settings.codigo_validade_minutos),
        )
    )
    db.flush()
    try:
        _enviar_codigo_email(_destino(db, email), codigo)
    except Exception:
        log.exception("falha ao enviar o código para %s", email)
    return codigo


def entrar_com_codigo(
    db: Session, settings: Settings, *, email: str, codigo: str, cliente: str
) -> tuple[str, str, Usuario, object, bool]:
    """Confere o código e abre a sessão. Devolve (token, csrf, usuário, sessão, precisa_padaria).

    Sem conta para o e-mail, a pessoa nasce sem organização (`precisa_padaria`).
    Erro é sempre a mesma mensagem, para não revelar se a conta ou o código existe.
    """
    if not settings.session_ready:
        raise AuthError("código inválido ou vencido")
    email = normalizar_usuario(email)
    codigo = (codigo or "").strip()
    registro = db.scalar(
        select(CodigoAcesso)
        .where(CodigoAcesso.email == email, CodigoAcesso.usado_em.is_(None))
        .order_by(CodigoAcesso.criado_em.desc())
        .limit(1)
    )
    if registro is None or registro.expira_em <= agora():
        raise AuthError("código inválido ou vencido")
    if registro.tentativas >= settings.codigo_max_tentativas:
        raise AuthError("código inválido ou vencido")
    if not hmac.compare_digest(
        registro.codigo_hash, _hash_codigo(settings, email, codigo)
    ):
        registro.tentativas += 1
        db.flush()
        raise AuthError("código inválido ou vencido")
    registro.usado_em = agora()
    db.flush()

    usuario = _usuario_do_email(db, email)
    if usuario is not None and not usuario.ativo:
        raise AuthError("código inválido ou vencido")
    if usuario is None:
        nome = email.split("@")[0].replace(".", " ").replace("_", " ").strip() or email
        usuario = Usuario(usuario=email, nome=nome[:120], senha_hash=None)
        db.add(usuario)
        db.flush()
    token, csrf, sessao = _emitir_sessao(db, settings, usuario, cliente)
    precisa_padaria = len(acessos(db, usuario.id)) == 0
    return token, csrf, usuario, sessao, precisa_padaria
