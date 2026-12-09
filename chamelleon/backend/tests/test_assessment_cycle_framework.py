"""O ciclo em andamento termina no framework em que começou (Prompt 42c)."""

from __future__ import annotations

import unittest
import uuid
from datetime import datetime, timezone
from types import SimpleNamespace

from flask import g

from app import create_app
from app.core.rbac.constants import ROLE_LED
from app.database.models import (
    AssessmentItem,
    AssessmentResponse,
    AssessmentSubmission,
    Framework,
    MaturityLevel,
    Tenant,
    TenantFramework,
    TenantUser,
    User,
    db,
)
from app.services.assessment_service import AssessmentService
from app.services.sysadmin_overview_service import _progress


class AssessmentCycleFrameworkTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = create_app()
        cls.framework_ids = ["p42c-cycle-a", "p42c-cycle-a2", "p42c-cycle-open"]
        cls.tenant_ids: list[uuid.UUID] = []
        cls.user_ids: list[uuid.UUID] = []
        with cls.app.app_context():
            db.session.add_all(
                [
                    Framework(
                        id="p42c-cycle-a",
                        name="Framework Ciclo A",
                        industry="prompt42c-ciclo",
                        is_active=False,
                    ),
                    Framework(
                        id="p42c-cycle-a2",
                        name="Framework Ciclo A linha",
                        industry="prompt42c-ciclo",
                        is_active=True,
                    ),
                    Framework(
                        id="p42c-cycle-open",
                        name="Framework Ciclo Aberto",
                        industry="prompt42c-ciclo",
                        is_active=False,
                    ),
                ]
            )
            for level, name in (
                (1, "Inicial"),
                (2, "Definido"),
                (3, "Gerido"),
                (4, "Otimizado"),
            ):
                db.session.add(
                    MaturityLevel(
                        framework_id="p42c-cycle-a",
                        level=level,
                        name=name,
                        description=name,
                    )
                )
            db.session.commit()

    @classmethod
    def tearDownClass(cls):
        with cls.app.app_context():
            if cls.tenant_ids:
                AssessmentResponse.query.filter(
                    AssessmentResponse.tenant_id.in_(cls.tenant_ids)
                ).delete(synchronize_session=False)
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
            AssessmentItem.query.filter(
                AssessmentItem.framework_id.in_(cls.framework_ids)
            ).delete(synchronize_session=False)
            MaturityLevel.query.filter(
                MaturityLevel.framework_id.in_(cls.framework_ids)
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

    def _user(self, tenant: Tenant, email: str) -> User:
        user = User(name=email, email=email)
        db.session.add(user)
        db.session.flush()
        self.user_ids.append(user.id)
        db.session.add(TenantUser(tenant_id=tenant.id, user_id=user.id, role=ROLE_LED))
        return user

    def _item(self, framework_id: str, text: str) -> AssessmentItem:
        item = AssessmentItem(
            framework_id=framework_id,
            axis="Eixo",
            question_text=text,
            question_type="likert_4",
            options=[],
        )
        db.session.add(item)
        db.session.flush()
        return item

    def _draft(self, tenant, user, framework_id: str, when: datetime) -> AssessmentSubmission:
        submission = AssessmentSubmission(
            tenant_id=tenant.id,
            user_id=user.id,
            framework_id=framework_id,
            status="in_progress",
            created_at=when,
        )
        db.session.add(submission)
        db.session.flush()
        return submission

    def _bind(self, tenant, user, framework_id: str):
        g.tenant_id = tenant.id
        g.user_id = user.id
        g.framework_id = framework_id
        g.system_role = ROLE_LED

    def test_save_draft_keeps_the_cycle_framework(self):
        with self.app.test_request_context():
            tenant = self._tenant("Prompt 42c ciclo")
            user = self._user(tenant, "prompt42c-ciclo@example.invalid")
            db.session.add(
                TenantFramework(
                    tenant_id=tenant.id,
                    framework_id="p42c-cycle-a2",
                    status="active",
                )
            )
            item = self._item("p42c-cycle-a", "Pergunta do ciclo A")
            draft = self._draft(
                tenant,
                user,
                "p42c-cycle-a",
                datetime(2026, 1, 1, tzinfo=timezone.utc),
            )
            db.session.commit()
            self._bind(tenant, user, "p42c-cycle-a2")

            result = AssessmentService().save_draft(
                user.id,
                [{"assessment_item_id": str(item.id), "selected_value": 2}],
            )

            drafts = AssessmentSubmission.query.filter_by(
                tenant_id=tenant.id,
                user_id=user.id,
                status="in_progress",
            ).all()
            self.assertEqual(result["submission_id"], str(draft.id))
            self.assertEqual(len(drafts), 1)
            self.assertEqual(drafts[0].framework_id, "p42c-cycle-a")
            saved = AssessmentResponse.query.filter_by(submission_id=draft.id).one()
            self.assertEqual(saved.selected_value, 2)

    def test_process_submission_scores_the_cycle_catalog(self):
        with self.app.test_request_context():
            tenant = self._tenant("Prompt 42c cálculo")
            user = self._user(tenant, "prompt42c-calc@example.invalid")
            item = self._item("p42c-cycle-a", "Pergunta calculada")
            other = self._item("p42c-cycle-a2", "Pergunta do framework novo")
            draft = self._draft(
                tenant,
                user,
                "p42c-cycle-a",
                datetime(2026, 2, 1, tzinfo=timezone.utc),
            )
            db.session.commit()
            self._bind(tenant, user, "p42c-cycle-a2")
            seen: dict[str, set[str]] = {}

            def fake_score(responses, items_by_id, catalog_items=None):
                seen["catalog"] = {item.framework_id for item in (catalog_items or [])}
                return {
                    "scores_por_eixo": {"Eixo": 2.0},
                    "score_global": 2.0,
                    "maturity_scores": None,
                }

            def fake_report(submission, generate_ai_plan=False):
                seen["report_framework"] = submission.framework_id
                return {"score_geral_gap": 1, "top_actions": [], "action_plan_md": "plano"}

            def fake_persist(submission, report):
                submission.report_data = {"score_geral_gap": 1, "top_actions": []}
                return None

            import app.services.assessment_service as assessment_module
            import app.services.diagnostic_scoring_service as scoring

            original_score = scoring.build_scoring_payload
            original_report = assessment_module.build_diagnostic_report
            original_persist = assessment_module.persist_diagnostic_report
            scoring.build_scoring_payload = fake_score
            assessment_module.build_diagnostic_report = fake_report
            assessment_module.persist_diagnostic_report = fake_persist
            try:
                AssessmentService().process_submission(
                    user.id,
                    [{"assessment_item_id": str(item.id), "selected_value": 3}],
                )
            finally:
                scoring.build_scoring_payload = original_score
                assessment_module.build_diagnostic_report = original_report
                assessment_module.persist_diagnostic_report = original_persist

            db.session.refresh(draft)
            self.assertEqual(seen["catalog"], {"p42c-cycle-a"})
            self.assertEqual(seen["report_framework"], "p42c-cycle-a")
            self.assertEqual(draft.framework_id, "p42c-cycle-a")
            self.assertEqual(draft.status, "completed")
            self.assertEqual(draft.score_global, 2.0)
            self.assertNotEqual(other.framework_id, draft.framework_id)
            on_new = AssessmentSubmission.query.filter_by(
                tenant_id=tenant.id,
                user_id=user.id,
                framework_id="p42c-cycle-a2",
            ).all()
            self.assertEqual(on_new, [])

    def test_next_cycle_starts_on_the_current_framework(self):
        with self.app.test_request_context():
            tenant = self._tenant("Prompt 42c próximo")
            user = self._user(tenant, "prompt42c-proximo@example.invalid")
            db.session.add(
                AssessmentSubmission(
                    tenant_id=tenant.id,
                    user_id=user.id,
                    framework_id="p42c-cycle-a",
                    status="completed",
                    score_global=2.0,
                    created_at=datetime(2026, 3, 1, tzinfo=timezone.utc),
                )
            )
            db.session.commit()
            self._bind(tenant, user, "p42c-cycle-a2")

            started = AssessmentService().ensure_assessment_started(user.id)

            self.assertTrue(started["started"])
            created = db.session.get(AssessmentSubmission, uuid.UUID(started["submission_id"]))
            self.assertEqual(created.framework_id, "p42c-cycle-a2")
            self.assertEqual(created.status, "in_progress")

    def test_duplicate_drafts_keep_the_oldest(self):
        with self.app.test_request_context():
            tenant = self._tenant("Prompt 42c duplicados")
            user = self._user(tenant, "prompt42c-dup@example.invalid")
            item = self._item("p42c-cycle-a", "Pergunta do mais antigo")
            older = self._draft(
                tenant,
                user,
                "p42c-cycle-a",
                datetime(2026, 1, 2, tzinfo=timezone.utc),
            )
            newer = self._draft(
                tenant,
                user,
                "p42c-cycle-a2",
                datetime(2026, 6, 2, tzinfo=timezone.utc),
            )
            db.session.commit()
            older_id = older.id
            newer_id = newer.id
            self._bind(tenant, user, "p42c-cycle-a2")

            with self.assertLogs("app.services.assessment_service", level="WARNING") as logs:
                result = AssessmentService().save_draft(
                    user.id,
                    [{"assessment_item_id": str(item.id), "selected_value": 1}],
                )

            still = (
                AssessmentSubmission.query.filter_by(
                    tenant_id=tenant.id,
                    user_id=user.id,
                    status="in_progress",
                )
                .order_by(AssessmentSubmission.created_at.asc())
                .all()
            )
            self.assertEqual(result["submission_id"], str(older_id))
            self.assertEqual([row.id for row in still], [older_id, newer_id])
            self.assertTrue(any(str(older_id) in line and str(newer_id) in line for line in logs.output))

    def test_sysadmin_progress_uses_the_open_cycle(self):
        with self.app.app_context():
            tenant = self._tenant("Prompt 42c painel")
            user = self._user(tenant, "prompt42c-painel@example.invalid")
            first = self._item("p42c-cycle-open", "Questão 1")
            self._item("p42c-cycle-open", "Questão 2")
            draft = self._draft(
                tenant,
                user,
                "p42c-cycle-open",
                datetime(2026, 4, 1, tzinfo=timezone.utc),
            )
            db.session.add(
                AssessmentResponse(
                    tenant_id=tenant.id,
                    submission_id=draft.id,
                    assessment_item_id=first.id,
                    user_id=user.id,
                    selected_value=2,
                )
            )
            db.session.commit()
            link = SimpleNamespace(framework_id="p42c-cycle-a2", status="active")
            frameworks = {
                row.id: row
                for row in Framework.query.filter(Framework.id.in_(self.framework_ids)).all()
            }

            progress = _progress(link, [draft], {}, frameworks)

            self.assertEqual(progress["status"], "in_progress")
            self.assertEqual(progress["answered"], 1)
            self.assertEqual(progress["total"], 2)
            self.assertEqual(progress["cycle_framework_name"], "Framework Ciclo Aberto")
