"""Sugestões ao DeXter: criação, isolamento por tenant e o dia da escola."""

from __future__ import annotations

import unittest
import uuid

from app import create_app
from app.core.rbac.constants import ROLE_LED, ROLE_SYSADMIN
from app.database.models import Tenant, TenantUser, User, db
from app.models.dexter_models import DexterSuggestion
from app.services.cockpit_service import build_cockpit


class DexterSuggestionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = create_app()
        cls.client = cls.app.test_client()
        suffix = uuid.uuid4().hex[:8]
        cls.tenant_a = uuid.uuid4()
        cls.tenant_b = uuid.uuid4()
        cls.user_a = uuid.uuid4()
        cls.user_b = uuid.uuid4()
        cls.sysadmin = uuid.uuid4()
        with cls.app.app_context():
            db.session.add_all(
                [
                    Tenant(id=cls.tenant_a, name=f"Escola A {suffix}"),
                    Tenant(id=cls.tenant_b, name=f"Escola B {suffix}"),
                    User(id=cls.user_a, name="Ana", email=f"dex-a-{suffix}@example.com"),
                    User(id=cls.user_b, name="Bruno", email=f"dex-b-{suffix}@example.com"),
                    User(id=cls.sysadmin, name="Admin", email=f"dex-admin-{suffix}@example.com"),
                ]
            )
            db.session.flush()
            db.session.add_all(
                [
                    TenantUser(tenant_id=cls.tenant_a, user_id=cls.user_a, role=ROLE_LED),
                    TenantUser(tenant_id=cls.tenant_b, user_id=cls.user_b, role=ROLE_LED),
                    TenantUser(tenant_id=cls.tenant_a, user_id=cls.sysadmin, role=ROLE_SYSADMIN),
                ]
            )
            db.session.commit()

    @classmethod
    def tearDownClass(cls):
        with cls.app.app_context():
            db.session.rollback()
            DexterSuggestion.query.filter(
                DexterSuggestion.tenant_id.in_([cls.tenant_a, cls.tenant_b])
            ).delete(synchronize_session=False)
            TenantUser.query.filter(
                TenantUser.tenant_id.in_([cls.tenant_a, cls.tenant_b])
            ).delete(synchronize_session=False)
            User.query.filter(User.id.in_([cls.user_a, cls.user_b, cls.sysadmin])).delete(
                synchronize_session=False
            )
            Tenant.query.filter(Tenant.id.in_([cls.tenant_a, cls.tenant_b])).delete(
                synchronize_session=False
            )
            db.session.commit()

    def headers(self, user_id, tenant_id):
        return {"X-User-ID": str(user_id), "X-Tenant-ID": str(tenant_id)}

    def test_create_list_and_reject_empty_or_too_long(self):
        created = self.client.post(
            "/api/client/dexter/suggestions",
            json={"text": "As famílias não leem os comunicados"},
            headers=self.headers(self.user_a, self.tenant_a),
        )
        self.assertEqual(created.status_code, 201)
        body = created.get_json()
        self.assertEqual(body["message"], "Recebido. O DeXter vai analisar sua sugestão.")
        self.assertEqual(body["suggestion"]["status"], "nova")
        self.assertEqual(body["suggestion"]["text"], "As famílias não leem os comunicados")

        own = self.client.get(
            "/api/client/dexter/suggestions",
            headers=self.headers(self.user_a, self.tenant_a),
        )
        other = self.client.get(
            "/api/client/dexter/suggestions",
            headers=self.headers(self.user_b, self.tenant_b),
        )
        self.assertEqual(own.status_code, 200)
        self.assertEqual(other.status_code, 200)
        self.assertEqual(own.get_json()["suggestions"][0]["text"], "As famílias não leem os comunicados")
        self.assertEqual(other.get_json()["suggestions"], [])

        leaked = self.client.get(
            "/api/client/dexter/suggestions",
            headers=self.headers(self.user_b, self.tenant_a),
        )
        self.assertEqual(leaked.status_code, 403)

        empty = self.client.post(
            "/api/client/dexter/suggestions",
            json={"text": "   "},
            headers=self.headers(self.user_a, self.tenant_a),
        )
        self.assertEqual(empty.status_code, 400)

        too_long = self.client.post(
            "/api/client/dexter/suggestions",
            json={"text": "a" * 1001},
            headers=self.headers(self.user_a, self.tenant_a),
        )
        self.assertEqual(too_long.status_code, 400)

        limite = self.client.post(
            "/api/client/dexter/suggestions",
            json={"text": "b" * 1000},
            headers=self.headers(self.user_a, self.tenant_a),
        )
        self.assertEqual(limite.status_code, 201)
        self.assertEqual(len(limite.get_json()["suggestion"]["text"]), 1000)

        admin = self.client.get(
            "/api/sysadmin/dexter-suggestions",
            headers={"X-User-ID": str(self.sysadmin)},
        )
        self.assertEqual(admin.status_code, 200)
        empresas = {item["name"]: item for item in admin.get_json()["companies"]}
        nomes = [nome for nome in empresas if nome.startswith("Escola A ")]
        self.assertEqual(len(nomes), 1)
        textos = [item["text"] for item in empresas[nomes[0]]["suggestions"]]
        self.assertIn("As famílias não leem os comunicados", textos)
        self.assertTrue(all(not nome.startswith("Escola B ") or empresas[nome]["suggestions"] for nome in empresas))

    def test_today_endpoint_and_cockpit_without_briefing(self):
        today = self.client.get(
            "/api/client/dexter/today",
            headers=self.headers(self.user_a, self.tenant_a),
        )
        self.assertEqual(today.status_code, 200)
        payload = today.get_json()
        self.assertEqual(payload["items"], [])
        self.assertIsNone(payload["plan"])
        with self.app.app_context():
            cockpit = build_cockpit(self.tenant_a)
        self.assertNotIn("briefing", cockpit)
        self.assertIn("dexter_today", cockpit)
        self.assertEqual(cockpit["dexter_today"], [])
