"""Contratação só do administrador, e o texto do gestor sem sigla."""

from __future__ import annotations

import unittest
import uuid

from app import create_app
from app.core.rbac.constants import ROLE_LED, ROLE_SYSADMIN
from app.database.models import Tenant, TenantUser, User, db
from app.services.genesis_findings import build_genesis_findings
from app.services.manager_language import apply_swaps, plain_pair, squad_wait_hint


class ActivateProjectTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = create_app()
        cls.suffix = uuid.uuid4().hex[:8]
        cls.tenant_id = uuid.uuid4()
        cls.lead_id = uuid.uuid4()
        cls.admin_id = uuid.uuid4()
        with cls.app.app_context():
            db.session.add_all(
                [
                    Tenant(id=cls.tenant_id, name=f"P70 {cls.suffix}", has_active_project=False),
                    User(id=cls.lead_id, name="Gestor P70", email=f"p70-gestor-{cls.suffix}@example.com"),
                    User(id=cls.admin_id, name="Admin P70", email=f"p70-admin-{cls.suffix}@example.com"),
                ]
            )
            db.session.flush()
            db.session.add_all(
                [
                    TenantUser(tenant_id=cls.tenant_id, user_id=cls.lead_id, role=ROLE_LED),
                    TenantUser(tenant_id=cls.tenant_id, user_id=cls.admin_id, role=ROLE_SYSADMIN),
                ]
            )
            db.session.commit()

    @classmethod
    def tearDownClass(cls):
        with cls.app.app_context():
            TenantUser.query.filter_by(tenant_id=cls.tenant_id).delete()
            User.query.filter(User.id.in_([cls.lead_id, cls.admin_id])).delete(synchronize_session=False)
            Tenant.query.filter_by(id=cls.tenant_id).delete()
            db.session.commit()

    def test_lead_is_refused_and_sysadmin_activates(self):
        client = self.app.test_client()
        headers = {"X-Tenant-ID": str(self.tenant_id)}
        refused = client.post(
            "/api/client/activate-project",
            headers={**headers, "X-User-ID": str(self.lead_id)},
        )
        self.assertEqual(refused.status_code, 403)
        with self.app.app_context():
            self.assertFalse(db.session.get(Tenant, self.tenant_id).has_active_project)
        accepted = client.post(
            "/api/client/activate-project",
            headers={**headers, "X-User-ID": str(self.admin_id)},
        )
        self.assertEqual(accepted.status_code, 200)
        with self.app.app_context():
            self.assertTrue(db.session.get(Tenant, self.tenant_id).has_active_project)


class ManagerLanguageTests(unittest.TestCase):
    def test_pair_and_wait_and_findings_have_no_code(self):
        pair = plain_pair("CORAÇÃO E CONEXÃO (HC)", "PLATAFORMAS DIGITAIS (DP)")
        self.assertEqual(pair, "Coração e Conexão · Plataformas Digitais")
        self.assertNotIn("(HC)", pair)
        self.assertNotIn("(DP)", pair)
        self.assertEqual(squad_wait_hint(8, 0), "8 sem quem conduza, criado hoje")
        self.assertEqual(squad_wait_hint(8, 9), "8 sem quem conduza, há 9 dias")
        swapped = apply_swaps(
            "Onboarding do Aprendiz",
            {"preferred_swaps": [{"from": "onboarding", "to": "acolhimento"}]},
        )
        self.assertEqual(swapped, "acolhimento do Aprendiz")
        plural = apply_swaps("MVPs ilustrativos", {"preferred_swaps": [{"from": "MVP", "to": "protótipo"}]})
        self.assertEqual(plural, "protótipos ilustrativos")
        findings = build_genesis_findings(
            {
                "escala_futuro": "urgencia",
                "block_candidates": [
                    {
                        "quadrante": "agir_agora",
                        "dimension_name": "Governança (DG)",
                        "domain_name": "Estrutura Fluida",
                        "score_futuro": 4.5,
                        "score_presente": 1.2,
                    }
                ],
                "pontos_a_sustentar": [{"domain_name": "Dados"}],
                "gemba_nota": "Sem ocorrências do gemba nos últimos 30 dias",
            }
        )
        text = " ".join(item["text"] for item in findings)
        self.assertIn("Tema mais urgente:", text)
        self.assertIn("urgência alta", text)
        self.assertIn("prática inicial", text)
        self.assertIn("1 pontos a sustentar", text)
        self.assertIn("Sem ocorrências do gemba nos últimos 30 dias", text)
        self.assertNotIn("(DG)", text)
        self.assertNotIn("Clima organizacional considerado", text)
        self.assertEqual(text.count("A DeXter está montando o roadmap"), 0)
