"""Sessão do sysadmin sem empresa fixa (Prompt 40)."""

from __future__ import annotations

import unittest
import uuid

from app import create_app
from app.core.rbac.constants import ROLE_LED, ROLE_SYSADMIN
from app.database.models import LeadAccess, Tenant, TenantUser, User


class SysadminSessionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = create_app()
        cls.client = cls.app.test_client()
        with cls.app.app_context():
            membership = (
                TenantUser.query.filter_by(role=ROLE_SYSADMIN)
                .join(User, TenantUser.user_id == User.id)
                .filter(User.email == "sysadmin@leaction.com.br")
                .first()
            )
            cls.sysadmin_id = str(membership.user_id)
            linked = {
                row.tenant_id
                for row in TenantUser.query.filter_by(user_id=membership.user_id).all()
            }
            outsider = Tenant.query.filter(~Tenant.id.in_(linked)).order_by(Tenant.name.asc()).first()
            if outsider is None:
                outsider = Tenant.query.filter(Tenant.name.ilike("%LEACTION%")).first()
            cls.outsider_id = str(outsider.id)
            cls.outsider_name = outsider.name
            lead_access = None
            for membership in TenantUser.query.filter_by(role=ROLE_LED).all():
                lead_access = (
                    LeadAccess.query.filter_by(
                        user_id=membership.user_id, tenant_id=membership.tenant_id
                    )
                    .order_by(LeadAccess.created_at.desc())
                    .first()
                )
                if lead_access:
                    break
            if lead_access is None:
                raise RuntimeError("Nenhum lead com código de acesso no banco local.")
            cls.lead_email = lead_access.user.email
            cls.lead_code = lead_access.access_code
            cls.lead_tenant_id = str(lead_access.tenant_id)
            leaction = Tenant.query.filter(Tenant.name == "LEACTION").first()
            cls.leaction_id = str(leaction.id) if leaction else cls.outsider_id

    def _login_sysadmin(self):
        response = self.client.post(
            "/api/auth/login",
            json={"email": "sysadmin@leaction.com.br", "credential": "LeAction1!"},
        )
        self.assertEqual(response.status_code, 200, response.get_json())
        body = response.get_json()
        self.assertIsNone(body["tenant_id"])
        self.assertIsNone(body["tenant_name"])
        self.assertEqual(body["redirect"], "/empresas")
        self.assertEqual(body["system_role"], ROLE_SYSADMIN)
        return body

    def _me(self, user_id, tenant_id=None):
        headers = {"X-User-ID": user_id}
        if tenant_id:
            headers["X-Tenant-ID"] = tenant_id
        return self.client.get("/api/auth/me", headers=headers)

    def test_sysadmin_login_has_no_company(self):
        self._login_sysadmin()

    def test_me_without_header(self):
        self._login_sysadmin()
        response = self._me(self.sysadmin_id)
        self.assertEqual(response.status_code, 200, response.get_json())
        body = response.get_json()
        self.assertIsNone(body["tenant_name"])
        self.assertIsNone(body["tenant_id"])
        self.assertIsNone(body["active_tenant"])
        self.assertEqual(body["system_role"], ROLE_SYSADMIN)

    def test_me_with_company_without_membership(self):
        response = self._me(self.sysadmin_id, self.outsider_id)
        self.assertEqual(response.status_code, 200, response.get_json())
        body = response.get_json()
        self.assertEqual(body["system_role"], ROLE_SYSADMIN)
        self.assertEqual(body["active_tenant"]["tenant_id"], self.outsider_id)
        self.assertEqual(body["active_tenant"]["name"], self.outsider_name)
        self.assertIsNone(body["tenant_name"])

    def test_unknown_tenant_header_is_ignored(self):
        missing = str(uuid.uuid4())
        response = self._me(self.sysadmin_id, missing)
        self.assertEqual(response.status_code, 200, response.get_json())
        body = response.get_json()
        self.assertIsNone(body["active_tenant"])
        self.assertIsNone(body["tenant_id"])
        kaizen = self.client.get(
            "/api/kaizen/tickets",
            headers={"X-User-ID": self.sysadmin_id, "X-Tenant-ID": missing},
        )
        self.assertEqual(kaizen.status_code, 403)

    def test_lead_login_and_me_keep_company(self):
        response = self.client.post(
            "/api/auth/login",
            json={"email": self.lead_email, "credential": self.lead_code},
        )
        self.assertEqual(response.status_code, 200, response.get_json())
        body = response.get_json()
        self.assertEqual(body["tenant_id"], self.lead_tenant_id)
        self.assertTrue(body["tenant_name"])
        self.assertNotIn("active_tenant", body)
        me = self._me(body["user_id"], body["tenant_id"])
        self.assertEqual(me.status_code, 200, me.get_json())
        profile = me.get_json()
        self.assertEqual(profile["system_role"], ROLE_LED)
        self.assertEqual(profile["tenant_id"], self.lead_tenant_id)
        self.assertEqual(profile["tenant_name"], body["tenant_name"])
        self.assertNotIn("active_tenant", profile)
        self.assertIn("journey", profile)

    def test_kaizen_follows_selected_company(self):
        response = self.client.get(
            "/api/kaizen/tickets",
            headers={"X-User-ID": self.sysadmin_id, "X-Tenant-ID": self.leaction_id},
        )
        self.assertEqual(response.status_code, 200, response.get_json())
        tickets = response.get_json().get("tickets") or []
        self.assertTrue(all(ticket["tenant_id"] == self.leaction_id for ticket in tickets))


if __name__ == "__main__":
    unittest.main()
