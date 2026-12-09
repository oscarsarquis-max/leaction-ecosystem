"""O resolver não troca a empresa de setor (Prompt 42b)."""

from __future__ import annotations

import unittest
import uuid
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from app import create_app
from app.core.rbac.constants import ROLE_LED
from app.core.tenant_framework_resolver import (
    _active_framework_link,
    relink_orphan_lead_tenants,
    resolve_framework_for_tenant,
)
from app.database.models import (
    AssessmentSubmission,
    Framework,
    Tenant,
    TenantFramework,
    TenantUser,
    User,
    db,
)
from app.services.sysadmin_overview_service import _history_point, list_companies_overview


class TenantFrameworkResolverTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = create_app()
        cls.framework_ids = [
            "p42b-tel-old",
            "p42b-tel-new",
            "p42b-tel-newer",
            "p42b-eng",
            "p42b-edu",
            "p42b-hist-a",
            "p42b-hist-b",
            "p42b-orphan",
            "p42c-a-old",
            "p42c-a-new",
            "p42c-b-old",
        ]
        cls.tenant_ids: list[uuid.UUID] = []
        cls.user_ids: list[uuid.UUID] = []
        with cls.app.app_context():
            db.session.add_all(
                [
                    Framework(
                        id="p42b-tel-old",
                        name="Prompt 42b Telecom antigo",
                        industry="prompt42b-telecom",
                        is_active=False,
                    ),
                    Framework(
                        id="p42b-tel-new",
                        name="Prompt 42b Telecom novo",
                        industry="prompt42b-telecom",
                        is_active=True,
                        rules_metadata={"published_at": "2026-01-01T00:00:00+00:00"},
                    ),
                    Framework(
                        id="p42b-orphan",
                        name="Prompt 42b setor sem sucessor",
                        industry="prompt42b-setor-orfao",
                        is_active=False,
                    ),
                    Framework(
                        id="p42b-tel-newer",
                        name="Prompt 42b Telecom mais novo",
                        industry="telecomunicações",
                        is_active=False,
                    ),
                    Framework(
                        id="p42b-eng",
                        name="Prompt 42b Engenharia",
                        industry="Construção Civil",
                        is_active=True,
                    ),
                    Framework(
                        id="p42b-edu",
                        name="Prompt 42b Educação",
                        industry="educação",
                        is_active=True,
                    ),
                    Framework(
                        id="p42b-hist-a",
                        name="Prompt 42b Histórico A",
                        industry="telecomunicações",
                        rules_metadata={"sector": "telecomunicações"},
                        is_active=True,
                    ),
                    Framework(
                        id="p42b-hist-b",
                        name="Prompt 42b Histórico B",
                        industry="Construção Civil",
                        is_active=True,
                    ),
                    Framework(
                        id="p42c-a-old",
                        name="Prompt 42c setor A antigo",
                        industry="prompt42c-setor-a",
                        is_active=False,
                    ),
                    Framework(
                        id="p42c-a-new",
                        name="Prompt 42c setor A novo",
                        industry="prompt42c-setor-a",
                        is_active=True,
                    ),
                    Framework(
                        id="p42c-b-old",
                        name="Prompt 42c setor B antigo",
                        industry="prompt42c-setor-b",
                        is_active=False,
                    ),
                ]
            )
            db.session.commit()

    @classmethod
    def tearDownClass(cls):
        with cls.app.app_context():
            if cls.tenant_ids:
                AssessmentSubmission.query.filter(
                    AssessmentSubmission.tenant_id.in_(cls.tenant_ids)
                ).delete(synchronize_session=False)
                TenantFramework.query.filter(
                    TenantFramework.tenant_id.in_(cls.tenant_ids)
                ).delete(synchronize_session=False)
                TenantUser.query.filter(TenantUser.tenant_id.in_(cls.tenant_ids)).delete(
                    synchronize_session=False
                )
                Tenant.query.filter(Tenant.id.in_(cls.tenant_ids)).delete(synchronize_session=False)
            TenantFramework.query.filter(
                TenantFramework.framework_id.in_(cls.framework_ids)
            ).delete(synchronize_session=False)
            if cls.user_ids:
                User.query.filter(User.id.in_(cls.user_ids)).delete(synchronize_session=False)
            Framework.query.filter(Framework.id.in_(cls.framework_ids)).delete(
                synchronize_session=False
            )
            db.session.commit()

    def _tenant(self, name: str) -> Tenant:
        tenant = Tenant(name=name)
        db.session.add(tenant)
        db.session.flush()
        self.tenant_ids.append(tenant.id)
        return tenant

    def _lead(self, tenant: Tenant, email: str) -> User:
        user = User(name=email, email=email)
        db.session.add(user)
        db.session.flush()
        self.user_ids.append(user.id)
        db.session.add(TenantUser(tenant_id=tenant.id, user_id=user.id, role=ROLE_LED))
        return user

    def _link(self, tenant: Tenant, framework_id: str, status: str = "active") -> TenantFramework:
        link = TenantFramework(tenant_id=tenant.id, framework_id=framework_id, status=status)
        db.session.add(link)
        db.session.flush()
        return link

    def _links(self, tenant_id):
        return TenantFramework.query.filter_by(tenant_id=tenant_id).all()

    def test_active_link_is_returned_unchanged(self):
        with self.app.app_context():
            tenant = self._tenant("Prompt 42b válida")
            self._link(tenant, "p42b-tel-new")
            db.session.commit()
            before = [(row.framework_id, row.status) for row in self._links(tenant.id)]

            found = resolve_framework_for_tenant(tenant.id)

            after = [(row.framework_id, row.status) for row in self._links(tenant.id)]
            self.assertEqual(found.id, "p42b-tel-new")
            self.assertEqual(after, before)

    def test_stale_telecom_relinks_only_to_new_telecom(self):
        with self.app.app_context():
            tenant = self._tenant("Prompt 42b republicada")
            old = self._link(tenant, "p42b-tel-old")
            db.session.commit()

            found = resolve_framework_for_tenant(tenant.id)

            db.session.refresh(old)
            links = self._links(tenant.id)
            self.assertEqual(found.id, "p42b-tel-new")
            self.assertEqual(old.status, "inactive")
            self.assertEqual(
                [row.framework_id for row in links if row.status == "active"],
                ["p42b-tel-new"],
            )

    def test_stale_telecom_without_same_sector_stays_untouched(self):
        with self.app.app_context():
            tenant = self._tenant("Prompt 42b sem setor")
            old = self._link(tenant, "p42b-orphan")
            db.session.commit()
            before = [(row.id, row.framework_id, row.status) for row in self._links(tenant.id)]

            found = resolve_framework_for_tenant(tenant.id)

            db.session.refresh(old)
            after = [(row.id, row.framework_id, row.status) for row in self._links(tenant.id)]
            self.assertIsNone(found)
            self.assertEqual(after, before)
            self.assertEqual(old.status, "active")

    def test_company_without_link_is_not_guessed(self):
        with self.app.app_context():
            tenant = self._tenant("Prompt 42b sem vínculo")
            self._lead(tenant, "prompt42b-sem-vinculo@example.invalid")
            db.session.commit()

            found = resolve_framework_for_tenant(tenant.id)

            self.assertIsNone(found)
            self.assertEqual(self._links(tenant.id), [])

    def test_relink_orphans_respects_the_published_sector(self):
        with self.app.app_context():
            same = self._tenant("Prompt 42b órfã do setor")
            other = self._tenant("Prompt 42b outro setor")
            self._lead(same, "prompt42b-same@example.invalid")
            self._lead(other, "prompt42b-other@example.invalid")
            same_link = self._link(same, "p42b-tel-old")
            other_link = self._link(other, "p42b-eng")
            db.session.commit()

            mismatched = relink_orphan_lead_tenants("p42b-eng", "prompt42b-telecom")
            db.session.refresh(same_link)
            db.session.refresh(other_link)
            self.assertEqual(mismatched, 0)
            self.assertEqual(same_link.framework_id, "p42b-tel-old")
            self.assertEqual(same_link.status, "active")
            self.assertEqual(other_link.framework_id, "p42b-eng")

            snapshot = []
            seen = set()
            for membership in TenantUser.query.filter_by(role=ROLE_LED).all():
                if membership.tenant_id in seen or membership.tenant_id == same.id:
                    continue
                seen.add(membership.tenant_id)
                link = _active_framework_link(membership.tenant_id)
                framework = None
                if link:
                    framework = db.session.get(Framework, link.framework_id)
                    if framework and framework.is_active:
                        continue
                snapshot.append(
                    (
                        membership.tenant_id,
                        link.id if link else None,
                        link.status if link else None,
                        link.framework_id if link else None,
                    )
                )
            try:
                linked = relink_orphan_lead_tenants("p42b-tel-new", "prompt42b-telecom")
                db.session.refresh(same_link)
                db.session.refresh(other_link)
                self.assertGreaterEqual(linked, 1)
                active = [
                    row.framework_id
                    for row in self._links(same.id)
                    if row.status == "active"
                ]
                self.assertEqual(active, ["p42b-tel-new"])
                self.assertEqual(same_link.status, "inactive")
                self.assertEqual(other_link.framework_id, "p42b-eng")
                self.assertEqual(other_link.status, "active")
            finally:
                for tenant_id, link_id, status, framework_id in snapshot:
                    TenantFramework.query.filter(
                        TenantFramework.tenant_id == tenant_id,
                        TenantFramework.framework_id == "p42b-tel-new",
                    ).delete(synchronize_session=False)
                    if link_id:
                        link = db.session.get(TenantFramework, link_id)
                        if link:
                            link.status = status
                            link.framework_id = framework_id
                db.session.commit()

    def test_publish_sector_a_relinks_orphan_of_the_same_sector(self):
        with self.app.app_context():
            tenant = self._tenant("Prompt 42c órfã A")
            self._lead(tenant, "prompt42c-a@example.invalid")
            old = self._link(tenant, "p42c-a-old")
            db.session.commit()

            linked = relink_orphan_lead_tenants("p42c-a-new", "prompt42c-setor-a")

            db.session.refresh(old)
            active = [
                row.framework_id for row in self._links(tenant.id) if row.status == "active"
            ]
            self.assertEqual(linked, 1)
            self.assertEqual(old.status, "inactive")
            self.assertEqual(active, ["p42c-a-new"])

    def test_publish_sector_a_does_not_touch_orphan_of_sector_b(self):
        with self.app.app_context():
            tenant = self._tenant("Prompt 42c órfã B")
            self._lead(tenant, "prompt42c-b@example.invalid")
            old = self._link(tenant, "p42c-b-old")
            db.session.commit()
            before = [(row.id, row.framework_id, row.status) for row in self._links(tenant.id)]

            relink_orphan_lead_tenants("p42c-a-new", "prompt42c-setor-a")

            db.session.refresh(old)
            after = [(row.id, row.framework_id, row.status) for row in self._links(tenant.id)]
            self.assertEqual(after, before)
            self.assertEqual(old.status, "active")
            self.assertEqual(old.framework_id, "p42c-b-old")

    def test_publish_sector_a_does_not_touch_company_without_link(self):
        with self.app.app_context():
            tenant = self._tenant("Prompt 42c sem vínculo")
            self._lead(tenant, "prompt42c-none@example.invalid")
            db.session.commit()

            with self.assertLogs("app.core.tenant_framework_resolver", level="WARNING") as logs:
                relink_orphan_lead_tenants("p42c-a-new", "prompt42c-setor-a")

            self.assertEqual(self._links(tenant.id), [])
            self.assertTrue(any(str(tenant.id) in line for line in logs.output))

    def test_history_keeps_every_framework(self):
        with self.app.app_context():
            telecom = db.session.get(Framework, "p42b-hist-a")
            civil = db.session.get(Framework, "p42b-hist-b")
            first = _history_point(
                SimpleNamespace(
                    id=uuid.uuid4(),
                    created_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
                    score_global=1.5,
                    pgen_pres=1.0,
                    pgen_fut=2.0,
                    pgen_gap=1.0,
                    status="completed",
                    framework_id="p42b-hist-a",
                ),
                {"p42b-hist-a": telecom, "p42b-hist-b": civil},
            )
            second = _history_point(
                SimpleNamespace(
                    id=uuid.uuid4(),
                    created_at=datetime(2026, 6, 1, tzinfo=timezone.utc),
                    score_global=3.0,
                    pgen_pres=None,
                    pgen_fut=None,
                    pgen_gap=None,
                    status="completed",
                    framework_id="p42b-hist-b",
                ),
                {"p42b-hist-a": telecom, "p42b-hist-b": civil},
            )
            self.assertEqual(first["framework_id"], "p42b-hist-a")
            self.assertEqual(first["framework_name"], "Prompt 42b Histórico A")
            self.assertEqual(first["framework_sector"], "telecomunicações")
            self.assertEqual(second["framework_sector"], "Construção Civil")

            tenant = self._tenant("Prompt 42b histórico")
            user = self._lead(tenant, "prompt42b-hist@example.invalid")
            moment = datetime.now(timezone.utc)
            db.session.add_all(
                [
                    AssessmentSubmission(
                        tenant_id=tenant.id,
                        user_id=user.id,
                        framework_id="p42b-hist-a",
                        score_global=1.25,
                        status="completed",
                        created_at=moment,
                    ),
                    AssessmentSubmission(
                        tenant_id=tenant.id,
                        user_id=user.id,
                        framework_id="p42b-hist-b",
                        score_global=2.5,
                        status="completed",
                        created_at=moment + timedelta(days=1),
                    ),
                ]
            )
            db.session.commit()

            company = next(
                row
                for row in list_companies_overview()
                if row["tenant_id"] == str(tenant.id)
            )
            history_ids = [point["framework_id"] for point in company["history"]]
            self.assertEqual(history_ids, ["p42b-hist-a", "p42b-hist-b"])
            self.assertEqual(company["history"][0]["framework_name"], "Prompt 42b Histórico A")
            self.assertEqual(company["history"][1]["framework_sector"], "Construção Civil")
