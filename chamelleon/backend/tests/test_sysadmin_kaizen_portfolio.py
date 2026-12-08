"""Portfólio Kaizen do sysadmin (Prompt 41)."""

from __future__ import annotations

import unittest

from app import create_app
from app.core.rbac.constants import ROLE_LED, ROLE_SYSADMIN
from app.database.models import LeadAccess, Tenant, TenantUser, User, db
from app.models.kaizen_models import (
    KAIZEN_WORKFLOW_STAGES,
    SEVERITY_ALTA,
    SEVERITY_CRITICA,
    STAGE_ALERTA,
    STAGE_CINCO_PORQUES,
    STAGE_CONCLUIDO,
    STAGE_CONTENCAO,
    KaizenTicket,
)

UNKNOWN_STAGE = "Legado"


class SysadminKaizenPortfolioTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = create_app()
        cls.client = cls.app.test_client()
        cls.tenant_ids: list = []
        with cls.app.app_context():
            membership = (
                TenantUser.query.filter_by(role=ROLE_SYSADMIN)
                .join(User, TenantUser.user_id == User.id)
                .filter(User.email == "sysadmin@leaction.com.br")
                .first()
            )
            cls.sysadmin_id = str(membership.user_id)
            lead_access = None
            for row in TenantUser.query.filter_by(role=ROLE_LED).all():
                lead_access = (
                    LeadAccess.query.filter_by(user_id=row.user_id, tenant_id=row.tenant_id)
                    .order_by(LeadAccess.created_at.desc())
                    .first()
                )
                if lead_access:
                    break
            if lead_access is None:
                raise RuntimeError("Nenhum lead com código de acesso no banco local.")
            cls.lead_email = lead_access.user.email
            cls.lead_code = lead_access.access_code
            cls.lead_user_id = str(lead_access.user_id)
            cls.lead_tenant_id = str(lead_access.tenant_id)

            alfa = Tenant(name="Prompt 41 Alfa")
            beta = Tenant(name="Prompt 41 Beta")
            empty = Tenant(name="Prompt 41 Sem ticket")
            db.session.add_all([alfa, beta, empty])
            db.session.flush()
            cls.alfa_id = alfa.id
            cls.beta_id = beta.id
            cls.empty_id = empty.id
            cls.tenant_ids = [alfa.id, beta.id, empty.id]
            db.session.add_all(
                [
                    KaizenTicket(
                        tenant_id=alfa.id,
                        title="P41 alerta critica",
                        workflow_stage=STAGE_ALERTA,
                        severity=SEVERITY_CRITICA,
                        root_cause_analysis={},
                    ),
                    KaizenTicket(
                        tenant_id=alfa.id,
                        title="P41 alerta alta",
                        workflow_stage=STAGE_ALERTA,
                        severity=SEVERITY_ALTA,
                        root_cause_analysis={},
                    ),
                    KaizenTicket(
                        tenant_id=alfa.id,
                        title="P41 contencao",
                        workflow_stage=STAGE_CONTENCAO,
                        root_cause_analysis={},
                    ),
                    KaizenTicket(
                        tenant_id=alfa.id,
                        title="P41 legado",
                        workflow_stage=UNKNOWN_STAGE,
                        root_cause_analysis={},
                    ),
                    KaizenTicket(
                        tenant_id=beta.id,
                        title="P41 cinco",
                        workflow_stage=STAGE_CINCO_PORQUES,
                        root_cause_analysis={},
                    ),
                    KaizenTicket(
                        tenant_id=beta.id,
                        title="P41 concluido",
                        workflow_stage=STAGE_CONCLUIDO,
                        root_cause_analysis={},
                    ),
                ]
            )
            db.session.commit()

    @classmethod
    def tearDownClass(cls):
        if not getattr(cls, "tenant_ids", None):
            return
        with cls.app.app_context():
            KaizenTicket.query.filter(KaizenTicket.tenant_id.in_(cls.tenant_ids)).delete(
                synchronize_session=False
            )
            Tenant.query.filter(Tenant.id.in_(cls.tenant_ids)).delete(synchronize_session=False)
            db.session.commit()

    def _portfolio(self, user_id, tenant_id=None):
        headers = {"X-User-ID": user_id}
        if tenant_id:
            headers["X-Tenant-ID"] = tenant_id
        return self.client.get("/api/sysadmin/kaizen-portfolio", headers=headers)

    def test_counts_open_total_and_empty_company(self):
        response = self._portfolio(self.sysadmin_id)
        self.assertEqual(response.status_code, 200, response.get_json())
        body = response.get_json()
        by_name = {company["name"]: company for company in body["companies"]}

        alfa = by_name["Prompt 41 Alfa"]
        self.assertEqual(alfa["stages"][STAGE_ALERTA], 2)
        self.assertEqual(alfa["stages"][STAGE_CONTENCAO], 1)
        self.assertEqual(alfa["stages"][STAGE_CINCO_PORQUES], 0)
        self.assertEqual(alfa["stages"][STAGE_CONCLUIDO], 0)
        self.assertEqual(alfa["stages"][UNKNOWN_STAGE], 1)
        self.assertEqual(alfa["open_total"], 3)
        self.assertIsNotNone(alfa["last_ticket_at"])

        beta = by_name["Prompt 41 Beta"]
        self.assertEqual(beta["stages"][STAGE_CINCO_PORQUES], 1)
        self.assertEqual(beta["stages"][STAGE_CONCLUIDO], 1)
        self.assertEqual(beta["open_total"], 1)

        empty = by_name["Prompt 41 Sem ticket"]
        self.assertEqual(empty["open_total"], 0)
        self.assertEqual(empty["critical_alerts"], 0)
        self.assertIsNone(empty["last_ticket_at"])
        for stage in KAIZEN_WORKFLOW_STAGES:
            self.assertEqual(empty["stages"][stage], 0)

        self.assertEqual(
            body["totals"]["open_total"],
            sum(company["open_total"] for company in body["companies"]),
        )
        self.assertEqual(
            body["totals"][STAGE_ALERTA],
            sum(company["stages"].get(STAGE_ALERTA, 0) for company in body["companies"]),
        )
        self.assertEqual(
            body["totals"]["companies_with_alerts"],
            sum(1 for company in body["companies"] if company["stages"].get(STAGE_ALERTA, 0) > 0),
        )

    def test_only_critical_alerts_count(self):
        response = self._portfolio(self.sysadmin_id)
        self.assertEqual(response.status_code, 200, response.get_json())
        by_name = {company["name"]: company for company in response.get_json()["companies"]}
        self.assertEqual(by_name["Prompt 41 Alfa"]["critical_alerts"], 1)
        self.assertEqual(by_name["Prompt 41 Beta"]["critical_alerts"], 0)

    def test_lead_forbidden_and_sysadmin_without_tenant_header(self):
        login = self.client.post(
            "/api/auth/login",
            json={"email": self.lead_email, "credential": self.lead_code},
        )
        self.assertEqual(login.status_code, 200, login.get_json())
        denied = self._portfolio(self.lead_user_id, self.lead_tenant_id)
        self.assertEqual(denied.status_code, 403)

        allowed = self._portfolio(self.sysadmin_id)
        self.assertEqual(allowed.status_code, 200, allowed.get_json())
        self.assertEqual(allowed.get_json()["status"], "ok")
