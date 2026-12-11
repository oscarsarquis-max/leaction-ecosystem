"""Convite para o colaborador definir a própria senha.

O token vai no e-mail e no fragmento do link. Aqui só fica o hash.
Nada deste módulo escreve senha, token ou código em log.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
import uuid
from datetime import datetime, timedelta, timezone

from werkzeug.security import generate_password_hash

from app.database.models import PasswordInvite, User, db
from app.infrastructure.email_service import deliver_email, public_url

INVITE_HOURS = 72
_MIN_PASSWORD = 8


def issue_password_invite(user: User, *, revoke_password: bool = False) -> str:
    """Gera um convite novo e invalida os anteriores deste usuário.

    Devolve o token em claro só para o e-mail. O chamador não pode registrá-lo.
    """
    now = datetime.now(timezone.utc)
    PasswordInvite.query.filter(
        PasswordInvite.user_id == user.id,
        PasswordInvite.used_at.is_(None),
        PasswordInvite.invalidated_at.is_(None),
    ).update({PasswordInvite.invalidated_at: now}, synchronize_session=False)
    if revoke_password:
        user.password_hash = None
    token = secrets.token_urlsafe(32)
    db.session.add(
        PasswordInvite(
            user_id=user.id,
            token_hash=_hash_token(token),
            expires_at=now + timedelta(hours=INVITE_HOURS),
        )
    )
    db.session.commit()
    return token


def send_password_invite(user: User, token: str) -> bool:
    """E-mail com o link. O log do envio não inclui o endereço completo."""
    link = f"{public_url()}/definir-senha#{token}"
    name = (user.name or "").strip() or "Olá"
    subject = "Defina sua senha no Chamelleon"
    text = (
        f"{name},\n\n"
        "Você foi convidado para o time no Chamelleon.\n\n"
        "Abra o link abaixo e defina a sua senha. Ele vale por 72 horas "
        "e só pode ser usado uma vez. Nenhuma senha é enviada neste e-mail.\n\n"
        f"{link}\n\n"
        "Se você não esperava este convite, ignore esta mensagem.\n\n"
        "Equipe LeAction / Chamelleon\n"
    )
    html = (
        f"<p>{name},</p>"
        "<p>Você foi convidado para o time no Chamelleon.</p>"
        "<p>Abra o link e defina a sua senha. Ele vale por 72 horas "
        "e só pode ser usado uma vez. Nenhuma senha é enviada neste e-mail.</p>"
        f'<p><a href="{link}">Definir minha senha</a></p>'
        "<p>Se você não esperava este convite, ignore esta mensagem.</p>"
        "<p>Equipe LeAction / Chamelleon</p>"
    )
    return deliver_email(user.email, subject, text, html)


def resend_team_invite(tenant_id, professional_id: str) -> bool:
    """Novo convite para um colaborador. O link anterior deixa de valer."""
    from app.core.rbac.constants import ROLE_LED
    from app.database.models import TenantUser
    from app.models.capacity_models import Professional

    try:
        person_id = professional_id if isinstance(professional_id, uuid.UUID) else uuid.UUID(str(professional_id))
    except (TypeError, ValueError) as exc:
        raise ValueError("Pessoa não encontrada neste time.") from exc
    person = Professional.query.filter_by(id=person_id, tenant_id=tenant_id, is_active=True).first()
    if person is None or person.user_id is None:
        raise ValueError("Esta pessoa ainda não tem acesso ao Chamelleon.")
    membership = TenantUser.query.filter_by(tenant_id=tenant_id, user_id=person.user_id).first()
    if membership is not None and membership.role == ROLE_LED:
        raise ValueError("A gestora entra com o código de acesso, não com este convite.")
    user = db.session.get(User, person.user_id)
    if user is None:
        raise ValueError("Esta pessoa ainda não tem acesso ao Chamelleon.")
    token = issue_password_invite(user)
    return send_password_invite(user, token)


def redeem_password_invite(token: str, password: str) -> None:
    raw = str(token or "").strip()
    chosen = str(password or "")
    if len(chosen) < _MIN_PASSWORD or chosen.strip() != chosen or not chosen.strip():
        raise ValueError("A senha precisa ter pelo menos 8 caracteres.")
    if not raw:
        raise ValueError("Este convite não vale mais. Peça outro ao time.")
    now = datetime.now(timezone.utc)
    digest = _hash_token(raw)
    invite = PasswordInvite.query.filter_by(token_hash=digest).first()
    if invite is None or not hmac.compare_digest(invite.token_hash, digest):
        raise ValueError("Este convite não vale mais. Peça outro ao time.")
    if invite.used_at is not None or invite.invalidated_at is not None:
        raise ValueError("Este convite não vale mais. Peça outro ao time.")
    expires = invite.expires_at
    if expires.tzinfo is None:
        expires = expires.replace(tzinfo=timezone.utc)
    if expires <= now:
        raise ValueError("Este convite expirou. Peça outro ao time.")
    user = db.session.get(User, invite.user_id)
    if user is None or not user.is_active:
        raise ValueError("Este convite não vale mais. Peça outro ao time.")
    user.password_hash = generate_password_hash(chosen)
    invite.used_at = now
    db.session.commit()


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()
