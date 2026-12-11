"""Convite de senha: hash, uso único, validade e silêncio no log."""

from __future__ import annotations

import io
import logging
import unittest
import uuid
from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from app import create_app
from app.database.models import PasswordInvite, Tenant, TenantUser, User, db
from app.core.rbac.constants import ROLE_SQUAD_MEMBER
from app.services.password_invite_service import (
    issue_password_invite,
    redeem_password_invite,
    resend_team_invite,
    send_password_invite,
)
from app.models.capacity_models import Professional


class PasswordInviteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = create_app()
        cls.suffix = uuid.uuid4().hex[:8]
        cls.tenant_id = uuid.uuid4()
        cls.user_id = uuid.uuid4()
        cls.person_id = uuid.uuid4()
        cls.email = f"p63-invite-{cls.suffix}@example.com"
        with cls.app.app_context():
            db.session.add(Tenant(id=cls.tenant_id, name=f"Time {cls.suffix}"))
            db.session.add(User(id=cls.user_id, name="Colaborador", email=cls.email, password_hash=None))
            db.session.flush()
            db.session.add(TenantUser(tenant_id=cls.tenant_id, user_id=cls.user_id, role=ROLE_SQUAD_MEMBER))
            db.session.add(
                Professional(
                    id=cls.person_id,
                    tenant_id=cls.tenant_id,
                    user_id=cls.user_id,
                    name="Colaborador",
                    email=cls.email,
                    role="Dev",
                    is_active=True,
                )
            )
            db.session.commit()

    @classmethod
    def tearDownClass(cls):
        with cls.app.app_context():
            PasswordInvite.query.filter_by(user_id=cls.user_id).delete(synchronize_session=False)
            Professional.query.filter_by(id=cls.person_id).delete(synchronize_session=False)
            TenantUser.query.filter_by(user_id=cls.user_id).delete(synchronize_session=False)
            User.query.filter_by(id=cls.user_id).delete(synchronize_session=False)
            Tenant.query.filter_by(id=cls.tenant_id).delete(synchronize_session=False)
            db.session.commit()

    def _capture(self):
        stream = io.StringIO()
        handler = logging.StreamHandler(stream)
        handler.setLevel(logging.DEBUG)
        root = logging.getLogger()
        previous = root.level
        root.setLevel(logging.DEBUG)
        root.addHandler(handler)
        stdout = io.StringIO()
        return stream, stdout, handler, root, previous

    def _release(self, handler, root, previous):
        root.removeHandler(handler)
        root.setLevel(previous)

    def test_invite_stores_hash_and_email_hides_it_from_the_log(self):
        password = "senha-escolhida-63"
        stream, stdout, handler, root, previous = self._capture()
        try:
            with redirect_stdout(stdout):
                with self.app.app_context():
                    user = db.session.get(User, self.user_id)
                    with patch("app.services.password_invite_service.deliver_email", return_value=True) as mail:
                        token = issue_password_invite(user)
                        sent = send_password_invite(user, token)
                    self.assertTrue(sent)
                    body = mail.call_args.args[2]
                    self.assertIn("/definir-senha#", body)
                    self.assertNotIn("Senha tempor", body)
                    invite = PasswordInvite.query.filter_by(user_id=self.user_id, invalidated_at=None).one()
                    self.assertNotEqual(invite.token_hash, token)
                    self.assertNotIn(token, invite.token_hash)
                    redeem_password_invite(token, password)
                    again = redeem_password_invite
                    with self.assertRaises(ValueError):
                        again(token, "outra-senha-63")
        finally:
            text = stream.getvalue() + stdout.getvalue()
            self._release(handler, root, previous)
        self.assertNotIn(token, text)
        self.assertNotIn(password, text)
        self.assertNotIn("LA-", text)

    def test_expired_token_is_refused(self):
        with self.app.app_context():
            user = db.session.get(User, self.user_id)
            with patch("app.services.password_invite_service.deliver_email", return_value=True):
                token = issue_password_invite(user)
            invite = PasswordInvite.query.filter_by(user_id=self.user_id, used_at=None, invalidated_at=None).one()
            invite.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
            db.session.commit()
            with self.assertRaises(ValueError):
                redeem_password_invite(token, "senha-expirada-63")

    def test_resend_invalidates_the_previous_token(self):
        with self.app.app_context():
            user = db.session.get(User, self.user_id)
            with patch("app.services.password_invite_service.deliver_email", return_value=True):
                first = issue_password_invite(user)
                sent = resend_team_invite(self.tenant_id, str(self.person_id))
            self.assertTrue(sent)
            with self.assertRaises(ValueError):
                redeem_password_invite(first, "senha-antiga-63")
            current = PasswordInvite.query.filter_by(
                user_id=self.user_id, used_at=None, invalidated_at=None
            ).one()
            self.assertNotEqual(current.token_hash, first)
