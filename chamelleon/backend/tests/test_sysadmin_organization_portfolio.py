"""Cadastro consolidado do sysadmin (Prompt 42)."""

from __future__ import annotations

import unittest
import uuid

from app import create_app
from app.core.rbac.constants import ROLE_LED, ROLE_SYSADMIN
from app.database.models import LeadAccess, Tenant, TenantUser, User, db
from app.models.operational_models import OperationalSite
from app.models.organization_models import OrganizationalUnit


class SysadminOrganizationPortfolioTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = create_app()
        cls.client = cls.app.test_client()
        cls.tenant_ids: list = []
        cls.user_ids: list = []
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

            with_count = Tenant(
                name="Prompt 42 Com colaboradores",
                document="P42-DOC-COM",
                has_active_project=True,
                context_data={
                    "organization_profile": {
                        "employee_count": 12,
                        "address": "Rua do Teste 42",
                    }
                },
            )
            without_count = Tenant(
                name="Prompt 42 Sem colaboradores",
                document="P42-DOC-SEM",
                has_active_project=False,
            )
            leader = User(name="Olivia Prompt", email="prompt42-leader@example.invalid")
            db.session.add_all([with_count, without_count, leader])
            db.session.flush()
            cls.with_id = with_count.id
            cls.without_id = without_count.id
            cls.leader_id = leader.id
            cls.tenant_ids = [with_count.id, without_count.id]
            cls.user_ids = [leader.id]
            db.session.add(TenantUser(tenant_id=with_count.id, user_id=leader.id, role=ROLE_LED))

            matriz = OrganizationalUnit(
                tenant_id=with_count.id,
                name="Zeta",
                unit_type="Matriz",
                address="Av. Matriz",
                responsible_name="Marina S.",
                responsible_email="marina@example.invalid",
                is_active=True,
            )
            filial = OrganizationalUnit(
                tenant_id=with_count.id,
                name="Alfa",
                unit_type="Filial",
                is_active=True,
            )
            inactive_unit = OrganizationalUnit(
                tenant_id=with_count.id,
                name="Unidade inativa",
                unit_type="Deposito",
                is_active=False,
            )
            other = OrganizationalUnit(
                tenant_id=without_count.id,
                name="Escritório único",
                unit_type="Escritorio",
                is_active=True,
            )
            db.session.add_all([matriz, filial, inactive_unit, other])
            db.session.flush()
            cls.matriz_id = matriz.id
            db.session.add_all(
                [
                    OperationalSite(
                        tenant_id=with_count.id,
                        name="Site ativo 1",
                        organizational_unit_id=matriz.id,
                        is_active=True,
                    ),
                    OperationalSite(
                        tenant_id=with_count.id,
                        name="Site ativo 2",
                        organizational_unit_id=matriz.id,
                        is_active=True,
                    ),
                    OperationalSite(
                        tenant_id=with_count.id,
                        name="Site inativo",
                        organizational_unit_id=matriz.id,
                        is_active=False,
                    ),
                ]
            )
            db.session.commit()

    @classmethod
    def tearDownClass(cls):
        if not getattr(cls, "tenant_ids", None):
            return
        with cls.app.app_context():
            OperationalSite.query.filter(OperationalSite.tenant_id.in_(cls.tenant_ids)).delete(
                synchronize_session=False
            )
            OrganizationalUnit.query.filter(
                OrganizationalUnit.tenant_id.in_(cls.tenant_ids)
            ).delete(synchronize_session=False)
            TenantUser.query.filter(TenantUser.tenant_id.in_(cls.tenant_ids)).delete(
                synchronize_session=False
            )
            Tenant.query.filter(Tenant.id.in_(cls.tenant_ids)).delete(synchronize_session=False)
            if cls.user_ids:
                User.query.filter(User.id.in_(cls.user_ids)).delete(synchronize_session=False)
            db.session.commit()

    def _get(self, path, user_id, tenant_id=None):
        headers = {"X-User-ID": user_id}
        if tenant_id:
            headers["X-Tenant-ID"] = tenant_id
        return self.client.get(path, headers=headers)

    def test_counts_ignore_inactive_and_missing_employees(self):
        response = self._get("/api/sysadmin/organization-portfolio", self.sysadmin_id)
        self.assertEqual(response.status_code, 200, response.get_json())
        body = response.get_json()
        by_name = {company["name"]: company for company in body["companies"]}

        with_count = by_name["Prompt 42 Com colaboradores"]
        self.assertEqual(with_count["org_units_total"], 2)
        self.assertEqual(with_count["operational_sites_total"], 2)
        self.assertEqual(with_count["employee_count"], 12)
        self.assertEqual(with_count["document"], "P42-DOC-COM")
        self.assertTrue(with_count["has_active_project"])
        self.assertEqual(with_count["leaders"], ["Olivia Prompt"])

        without = by_name["Prompt 42 Sem colaboradores"]
        self.assertEqual(without["org_units_total"], 1)
        self.assertEqual(without["operational_sites_total"], 0)
        self.assertIsNone(without["employee_count"])
        self.assertFalse(without["has_active_project"])
        self.assertEqual(without["leaders"], [])

        companies = body["companies"]
        self.assertEqual(body["totals"]["companies"], len(companies))
        self.assertEqual(
            body["totals"]["org_units"],
            sum(company["org_units_total"] for company in companies),
        )
        self.assertEqual(
            body["totals"]["employee_count_declared"],
            sum(company["employee_count"] or 0 for company in companies if company["employee_count"] is not None),
        )
        self.assertEqual(
            body["totals"]["companies_without_employee_count"],
            sum(1 for company in companies if company["employee_count"] is None),
        )
        self.assertGreaterEqual(body["totals"]["companies_without_employee_count"], 1)

        detail = self._get(
            f"/api/sysadmin/organization-portfolio/{self.with_id}",
            self.sysadmin_id,
        )
        self.assertEqual(detail.status_code, 200, detail.get_json())
        payload = detail.get_json()
        self.assertEqual(payload["address"], "Rua do Teste 42")
        self.assertEqual([unit["name"] for unit in payload["units"]], ["Zeta", "Alfa"])
        self.assertEqual(payload["units"][0]["unit_type"], "Matriz")
        self.assertEqual(payload["units"][0]["operational_sites_total"], 2)
        self.assertEqual(payload["units"][1]["operational_sites_total"], 0)
        self.assertNotIn("Unidade inativa", [unit["name"] for unit in payload["units"]])

    def test_missing_tenant_and_access(self):
        missing = self._get(
            f"/api/sysadmin/organization-portfolio/{uuid.uuid4()}",
            self.sysadmin_id,
        )
        self.assertEqual(missing.status_code, 404)

        login = self.client.post(
            "/api/auth/login",
            json={"email": self.lead_email, "credential": self.lead_code},
        )
        self.assertEqual(login.status_code, 200, login.get_json())
        denied_list = self._get(
            "/api/sysadmin/organization-portfolio",
            self.lead_user_id,
            self.lead_tenant_id,
        )
        denied_detail = self._get(
            f"/api/sysadmin/organization-portfolio/{self.with_id}",
            self.lead_user_id,
            self.lead_tenant_id,
        )
        self.assertEqual(denied_list.status_code, 403)
        self.assertEqual(denied_detail.status_code, 403)

        allowed = self._get("/api/sysadmin/organization-portfolio", self.sysadmin_id)
        self.assertEqual(allowed.status_code, 200, allowed.get_json())
        self.assertEqual(allowed.get_json()["status"], "ok")
