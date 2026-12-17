"""Âncoras da correção de escalas de 2026-12."""

from __future__ import annotations

import unittest
import uuid
from datetime import datetime, timezone

from flask import g

from app import create_app
from app.core.rbac.constants import ROLE_LED
from app.data.catalog_fixes.rubrics_2026_12 import (
    CatalogFixError,
    apply_catalog_fixes,
    assert_catalog_matches,
    load_proposal,
)
from app.database.models import (
    AssessmentItem,
    AssessmentResponse,
    AssessmentSubmission,
    Framework,
    Tenant,
    TenantUser,
    User,
    db,
)
from app.services.assessment_service import AssessmentService


FRAMEWORK_ID = "p68-rubricas"


def _wrong_scale() -> list[dict]:
    return [
        {"grade": grade, "label": f"Errada {grade}", "description": f"Descrição errada {grade}."}
        for grade in range(6)
    ]


def _options(grades: list[dict]) -> list[dict]:
    return [
        {
            "text": grade["label"],
            "label_rubr": grade["label"],
            "description": grade["description"],
            "desc_rubr": grade["description"],
            "weight": grade["grade"],
            "grad_rubr": grade["grade"],
            "display_order": grade["grade"] + 1,
        }
        for grade in grades
    ]


class RubricCatalogFixTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = create_app()
        cls.tenant_ids: list[uuid.UUID] = []
        cls.user_ids: list[uuid.UUID] = []
        with cls.app.app_context():
            if db.session.get(Framework, FRAMEWORK_ID) is None:
                db.session.add(Framework(id=FRAMEWORK_ID, name="Prompt 68", industry="teste", is_active=False))
                db.session.commit()

    @classmethod
    def tearDownClass(cls):
        with cls.app.app_context():
            if cls.tenant_ids:
                AssessmentResponse.query.filter(AssessmentResponse.tenant_id.in_(cls.tenant_ids)).delete(
                    synchronize_session=False
                )
                AssessmentSubmission.query.filter(AssessmentSubmission.tenant_id.in_(cls.tenant_ids)).delete(
                    synchronize_session=False
                )
                TenantUser.query.filter(TenantUser.tenant_id.in_(cls.tenant_ids)).delete(synchronize_session=False)
                Tenant.query.filter(Tenant.id.in_(cls.tenant_ids)).delete(synchronize_session=False)
            AssessmentItem.query.filter_by(framework_id=FRAMEWORK_ID).delete(synchronize_session=False)
            if cls.user_ids:
                User.query.filter(User.id.in_(cls.user_ids)).delete(synchronize_session=False)
            Framework.query.filter_by(id=FRAMEWORK_ID).delete(synchronize_session=False)
            db.session.commit()

    def test_proposal_anchors(self):
        proposal = load_proposal()
        self.assertEqual(len(proposal), 43)
        self.assertEqual([grade.label for grade in proposal[44].grades], [
            "Nenhuma", "Básica", "Operacional", "Evolutiva", "Especialista", "Visionária",
        ])
        self.assertEqual(proposal[12].grades[0].label, "Aversa")
        self.assertEqual(proposal[12].grades[5].label, "Ousada")
        self.assertEqual(proposal[91].grades[0].label, "Inexistente")
        self.assertEqual(proposal[91].grades[5].label, "Referencial")
        self.assertEqual(proposal[99].grades[0].label, "Subjetiva")
        self.assertEqual(proposal[99].grades[5].label, "Otimizada")
        self.assertEqual(proposal[85].prefu, "F")
        self.assertEqual(proposal[85].grades[0].label, "Sem Previsão")
        self.assertEqual(proposal[85].grades[5].label, "Curto Prazo (T)")

    def test_apply_is_idempotent_and_keeps_the_score(self):
        with self.app.app_context():
            wrong = _wrong_scale()
            item_44 = AssessmentItem(
                framework_id=FRAMEWORK_ID,
                axis="DA — Digital Architecture / Capacidades (Presente)",
                question_text="Profissionais de tecnologia",
                question_type="multiple_choice",
                options=_options(wrong),
                rubric_grades=wrong,
                legacy_id_ques=44,
                item_metadata={"prefu_ques": "P", "temporal_key": "present", "legacy_id_ques": 44},
            )
            item_12 = AssessmentItem(
                framework_id=FRAMEWORK_ID,
                axis="HC — Heart Connection / Inovação (Presente)",
                question_text="Experimentação",
                question_type="multiple_choice",
                options=_options(wrong),
                rubric_grades=wrong,
                legacy_id_ques=12,
                item_metadata={"prefu_ques": "P", "temporal_key": "present"},
            )
            item_85 = AssessmentItem(
                framework_id=FRAMEWORK_ID,
                axis="DA — Digital Architecture / Cultura de Dados (Presente)",
                question_text="Infraestrutura de dados",
                question_type="multiple_choice",
                options=_options(wrong),
                rubric_grades=wrong,
                item_metadata={"prefu_ques": "P", "temporal_key": "present", "legacy_id_ques": 85},
            )
            db.session.add_all([item_44, item_12, item_85])
            db.session.flush()
            tenant = Tenant(name="Escola Prompt 68")
            user = User(name="Gestor 68", email=f"p68-{uuid.uuid4().hex}@example.invalid")
            db.session.add_all([tenant, user])
            db.session.flush()
            self.tenant_ids.append(tenant.id)
            self.user_ids.append(user.id)
            db.session.add(TenantUser(tenant_id=tenant.id, user_id=user.id, role=ROLE_LED))
            submission = AssessmentSubmission(
                tenant_id=tenant.id,
                user_id=user.id,
                framework_id=FRAMEWORK_ID,
                status="completed",
                created_at=datetime(2026, 12, 1, tzinfo=timezone.utc),
                score_global=2.5,
            )
            db.session.add(submission)
            db.session.flush()
            response = AssessmentResponse(
                tenant_id=tenant.id,
                submission_id=submission.id,
                assessment_item_id=item_44.id,
                user_id=user.id,
                selected_value=3,
                raw_response={"option_index": 3, "justification": "Já estava assim."},
            )
            response_85 = AssessmentResponse(
                tenant_id=tenant.id,
                submission_id=submission.id,
                assessment_item_id=item_85.id,
                user_id=user.id,
                selected_value=1,
                raw_response={"option_index": 1, "justification": "Prazo antigo."},
            )
            db.session.add_all([response, response_85])
            db.session.commit()
            item_44_id = item_44.id
            item_85_id = item_85.id
            response_id = response.id

            with self.assertRaises(CatalogFixError):
                assert_catalog_matches(framework_ids=[FRAMEWORK_ID])

            first = apply_catalog_fixes(framework_ids=[FRAMEWORK_ID], commit=True)
            assert_catalog_matches(framework_ids=[FRAMEWORK_ID])
            self.assertEqual(len(first["changed"]), 3)
            self.assertEqual(first["responses_by_tenant"], [{"tenant": "Escola Prompt 68", "respostas": 2}])
            self.assertEqual(len(first["questao_85"]), 1)
            self.assertEqual(first["questao_85"][0]["selected_value"], 1)
            self.assertEqual(first["questao_85"][0]["prefu_antes"], "P")

            stored = db.session.get(AssessmentItem, item_44_id)
            labels = [grade["label"] for grade in stored.rubric_grades]
            self.assertEqual(labels[0], "Nenhuma")
            self.assertEqual(labels[5], "Visionária")
            self.assertEqual(stored.options[0]["label_rubr"], "Nenhuma")
            self.assertEqual(stored.options[5]["desc_rubr"], stored.rubric_grades[5]["description"])
            self.assertEqual(len(stored.item_metadata["rubric_history"]), 1)
            self.assertEqual(stored.item_metadata["rubric_history"][0]["motivo"], "correção 2026-12")

            stored_12 = AssessmentItem.query.filter_by(framework_id=FRAMEWORK_ID, legacy_id_ques=12).one()
            self.assertEqual(stored_12.rubric_grades[0]["label"], "Aversa")
            self.assertEqual(stored_12.rubric_grades[5]["label"], "Ousada")

            stored_85 = db.session.get(AssessmentItem, item_85_id)
            self.assertEqual(stored_85.item_metadata["prefu_ques"], "F")
            self.assertTrue(stored_85.axis.endswith("(Futuro)"))
            self.assertEqual(stored_85.rubric_grades[0]["label"], "Sem Previsão")
            self.assertEqual(stored_85.rubric_grades[5]["label"], "Curto Prazo (T)")

            kept = db.session.get(AssessmentResponse, response_id)
            self.assertEqual(kept.selected_value, 3)
            self.assertEqual(kept.raw_response["justification"], "Já estava assim.")
            self.assertEqual(kept.raw_response["escala_revisada"], "2026-12")

            second = apply_catalog_fixes(framework_ids=[FRAMEWORK_ID], commit=True)
            self.assertEqual(second["changed"], [])
            stored = db.session.get(AssessmentItem, item_44_id)
            self.assertEqual(len(stored.item_metadata["rubric_history"]), 1)
            kept = db.session.get(AssessmentResponse, response_id)
            self.assertEqual(kept.raw_response["escala_revisada"], "2026-12")
            self.assertEqual(kept.selected_value, 3)

            with self.app.test_request_context():
                g.tenant_id = tenant.id
                g.user_id = user.id
                g.framework_id = FRAMEWORK_ID
                g.system_role = ROLE_LED
                result = AssessmentService().update_present_responses(
                    user.id,
                    [
                        {
                            "assessment_item_id": str(item_44_id),
                            "selected_value": 3,
                            "option_index": 3,
                            "confirmar_escala": True,
                        }
                    ],
                )
            self.assertEqual(result["score_global"], 2.5)
            kept = db.session.get(AssessmentResponse, response_id)
            self.assertEqual(kept.selected_value, 3)
            self.assertNotIn("escala_revisada", kept.raw_response)
            self.assertEqual(kept.raw_response["justification"], "Já estava assim.")

if __name__ == "__main__":
    unittest.main()
