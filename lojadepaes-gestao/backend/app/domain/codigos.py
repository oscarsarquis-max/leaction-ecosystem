"""Entrada por código de e-mail (GESTAO-030/031) — um jeito só de entrar, para todos.

As regras seguem a entrada por código do inove4us: um código ativo por conta (o
pedido novo substitui o anterior), comparação normalizada e envio pelo SES. O que
o inove4us não tem hoje e o desenho pede fica explícito nas configurações
(`GESTAO_CODIGO_*`): validade de 30 minutos, 5 tentativas por código e limite de
pedidos por identificador e por IP (limite estourado, a rota responde 429; em todos
os outros casos, 204, sem revelar se a conta existe).

O campo de entrada aceita e-mail ou usuário (o admin entra com `oscar`): o código
vai para o `email_contato` da conta, quando existe. Se o que foi digitado é a caixa
de contato de mais de uma conta, não nasce código: a caixa recebe um e-mail com os
usuários ligados a ela.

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


def _usuarios_do_contato(db: Session, email: str) -> list[Usuario]:
    """As contas ativas cuja caixa de contato é este e-mail (pode ser mais de uma)."""
    return list(
        db.scalars(
            select(Usuario)
            .where(Usuario.email_contato == email, Usuario.ativo.is_(True))
            .order_by(Usuario.usuario)
        ).all()
    )


def _descricao_da_conta(db: Session, usuario: Usuario) -> str:
    """Como a conta aparece no e-mail de orientação: a padaria dela, ou o papel de plataforma."""
    if usuario.admin_plataforma:
        return "admin da plataforma"
    nomes = [org.nome for _membro, org in acessos(db, usuario.id)]
    return ", ".join(nomes)


def _lista_de_usuarios(db: Session, usuarios: list[Usuario]) -> str:
    partes = []
    for usuario in usuarios:
        descricao = _descricao_da_conta(db, usuario)
        partes.append(f"{usuario.usuario} ({descricao})" if descricao else usuario.usuario)
    if len(partes) <= 2:
        return " ou ".join(partes)
    return ", ".join(partes[:-1]) + " ou " + partes[-1]


def _enviar_orientacao(db: Session, usuarios: list[Usuario], destino: str) -> str:
    """Caixa compartilhada: em vez de código, os usuários ligados a ela (GESTAO-031)."""
    if (os.environ.get("GESTAO_SES_SIMULADO") or "").strip() == "1":
        return "simulado"
    from app.domain.demo import _enviar_email_ses, _remetente

    corpo = (
        "Esta caixa de e-mail é o contato de mais de uma conta do Gestão, "
        "por isso não enviamos um código para ela.\n\n"
        f"Para entrar, use: {_lista_de_usuarios(db, usuarios)}.\n\n"
        "Informe um desses usuários na tela de entrada e peça o código de novo: "
        "ele chega nesta caixa.\n"
    )
    return _enviar_email_ses(
        de=_remetente(), para=destino, assunto="Como entrar no Gestão", corpo=corpo
    )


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
        "Ele vale por 30 minutos. Se você não pediu este código, ignore esta mensagem.\n"
    )
    return _enviar_email_ses(
        de=_remetente(), para=para, assunto="Seu código de entrada — Gestão", corpo=corpo
    )


def _registrar_pedido(db: Session, settings: Settings, email: str, ip: str) -> None:
    """Um pedido que não vira código (caixa compartilhada): conta no limite, nunca entra."""
    db.add(
        CodigoAcesso(
            email=email,
            codigo_hash=_hash_codigo(settings, email, f"orientacao:{secrets.token_hex(8)}"),
            ip=(ip or "")[:80] or None,
            expira_em=agora(),
            usado_em=agora(),
        )
    )
    db.flush()


def solicitar_codigo(db: Session, settings: Settings, *, email: str, ip: str) -> str:
    """Pede o código de entrada. Devolve `"enviado"`, `"silencioso"` ou `"limite"`.

    O identificador pode ser o e-mail ou o usuário (o admin entra com `oscar`).
    Nunca levanta: identificador sem conta nem caixa, sessão não configurada ou
    falha de envio terminam em `"silencioso"`/log — a rota responde 204. Só o
    limite de pedidos vira `"limite"` (a rota responde 429).
    """
    entrada = normalizar_usuario(email)
    if not settings.session_ready:
        return "silencioso"
    conta = db.scalar(select(Usuario).where(Usuario.usuario == entrada))
    compartilhada: list[Usuario] = []
    if conta is None and email_valido(entrada):
        compartilhada = _usuarios_do_contato(db, entrada)
        if len(compartilhada) == 1:
            conta = compartilhada[0]
    if conta is None and not compartilhada and not email_valido(entrada):
        return "silencioso"  # nem usuário conhecido, nem e-mail: nada a fazer
    if not _dentro_do_limite(db, settings, entrada, ip):
        log.info("código não enviado para %s: limite de pedidos", entrada)
        return "limite"
    if len(compartilhada) >= 2:
        # Caixa de contato de mais de uma conta: sem código; a caixa recebe os usuários.
        _registrar_pedido(db, settings, entrada, ip)
        try:
            _enviar_orientacao(db, compartilhada, entrada)
        except Exception:
            log.exception("falha ao enviar a orientação para %s", entrada)
        return "silencioso"
    if conta is not None:
        destino = (conta.email_contato or "").strip().lower() or entrada
    else:
        destino = entrada
    if "@" not in destino:
        return "silencioso"  # usuário sem caixa de contato: não há para onde mandar
    # Um código ativo por identificador: o novo substitui o anterior.
    for anterior in db.scalars(
        select(CodigoAcesso).where(
            CodigoAcesso.email == entrada, CodigoAcesso.usado_em.is_(None)
        )
    ).all():
        anterior.usado_em = agora()
    codigo = f"{secrets.randbelow(1_000_000):06d}"
    db.add(
        CodigoAcesso(
            email=entrada,
            codigo_hash=_hash_codigo(settings, entrada, codigo),
            ip=(ip or "")[:80] or None,
            expira_em=agora() + timedelta(minutes=settings.codigo_validade_minutos),
        )
    )
    db.flush()
    try:
        _enviar_codigo_email(destino, codigo)
    except Exception:
        log.exception("falha ao enviar o código para %s", destino)
    return "enviado"


def entrar_com_codigo(
    db: Session, settings: Settings, *, email: str, codigo: str, cliente: str
) -> tuple[str, str, Usuario, object, bool]:
    """Confere o código e abre a sessão. Devolve (token, csrf, usuário, sessão, precisa_padaria).

    Sem conta para o e-mail, a pessoa nasce sem organização (`precisa_padaria`).
    Sem código ativo a resposta é `codigo_invalido`, para não revelar se a conta existe.
    Código vencido e tentativas esgotadas têm código próprio, para a tela oferecer outro.
    """
    if not settings.session_ready:
        raise AuthError("Código inválido.", "codigo_invalido")
    email = normalizar_usuario(email)
    codigo = (codigo or "").strip()
    registro = db.scalar(
        select(CodigoAcesso)
        .where(CodigoAcesso.email == email, CodigoAcesso.usado_em.is_(None))
        .order_by(CodigoAcesso.criado_em.desc())
        .limit(1)
    )
    if registro is None:
        raise AuthError("Código inválido.", "codigo_invalido")
    if registro.expira_em <= agora():
        raise AuthError("Este código venceu. Peça um código novo.", "codigo_vencido")
    if registro.tentativas >= settings.codigo_max_tentativas:
        raise AuthError("Foram muitas tentativas. Peça um código novo.", "tentativas_esgotadas")
    if not hmac.compare_digest(
        registro.codigo_hash, _hash_codigo(settings, email, codigo)
    ):
        registro.tentativas += 1
        db.flush()
        raise AuthError("Código inválido.", "codigo_invalido")
    registro.usado_em = agora()
    db.flush()

    usuario = _usuario_do_email(db, email)
    if usuario is not None and not usuario.ativo:
        raise AuthError("Código inválido.", "codigo_invalido")
    if usuario is None:
        nome = email.split("@")[0].replace(".", " ").replace("_", " ").strip() or email
        usuario = Usuario(usuario=email, nome=nome[:120], senha_hash=None)
        db.add(usuario)
        db.flush()
    token, csrf, sessao = _emitir_sessao(db, settings, usuario, cliente)
    precisa_padaria = len(acessos(db, usuario.id)) == 0
    return token, csrf, usuario, sessao, precisa_padaria
