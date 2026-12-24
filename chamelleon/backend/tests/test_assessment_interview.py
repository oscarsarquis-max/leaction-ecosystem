"""Roteiro da entrevista conduzida pela DeXter."""

from __future__ import annotations

import json
import unittest
import uuid
from contextlib import contextmanager
from unittest.mock import patch

from flask import g

from app import create_app
from app.core.rbac.constants import ROLE_LED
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
from app.services.assessment_conversation_service import (
    OPENING,
    AssessmentConversationService,
)
from app.services.assessment_language import LabelCatalog, describe_item
from app.services.assessment_service import AssessmentService
from app.services.manager_language import apply_swaps
from app.services.sector_glossary import glossary_for_framework


FRAMEWORK_ID = "p69-entrevista"


def _grades(labels: list[str]) -> list[dict]:
    return [
        {"grade": index, "label": label, "description": f"Descrição de {label}."}
        for index, label in enumerate(labels)
    ]


PRESENT_LABELS = ["Nenhuma", "Inicial", "Parcial", "Estruturada", "Avançada", "Referência"]
FUTURE_LABELS = [
    "Sem Previsão",
    "Longo Prazo",
    "Médio Prazo (P)",
    "Médio Prazo (E)",
    "Curto Prazo (P)",
    "Curto Prazo (T)",
]


def _options(grades: list[dict]) -> list[dict]:
    return [
        {
            "text": grade["label"],
            "label_rubr": grade["label"],
            "description": grade["description"],
            "weight": grade["grade"],
            "grad_rubr": grade["grade"],
        }
        for grade in grades
    ]


class AssessmentInterviewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = create_app()
        cls.tenant_ids: list[uuid.UUID] = []
        cls.user_ids: list[uuid.UUID] = []
        present = _grades(PRESENT_LABELS)
        future = _grades(FUTURE_LABELS)
        with cls.app.app_context():
            if db.session.get(Framework, FRAMEWORK_ID) is None:
                db.session.add(Framework(id=FRAMEWORK_ID, name="Prompt 69", industry="teste", is_active=False))
                db.session.commit()
            AssessmentItem.query.filter_by(framework_id=FRAMEWORK_ID).delete(synchronize_session=False)
            cls.strategy = AssessmentItem(
                framework_id=FRAMEWORK_ID,
                axis="SV — Shared Vision / Estratégia Digital (Presente)",
                question_text="A equipe conhece a estratégia digital da escola?",
                question_type="multiple_choice",
                options=_options(present),
                rubric_grades=present,
                legacy_id_ques=69001,
                item_metadata={
                    "prefu_ques": "P",
                    "dimension_key": "SV",
                    "domain_key": "ds",
                    "domain_name": "Estratégia Digital",
                },
            )
            cls.collaboration = AssessmentItem(
                framework_id=FRAMEWORK_ID,
                axis="HC — Heart Connection / Colaboração (Presente)",
                question_text="Como as pessoas colaboram no dia a dia da escola?",
                question_type="multiple_choice",
                options=_options(present),
                rubric_grades=present,
                legacy_id_ques=69002,
                item_metadata={
                    "prefu_ques": "P",
                    "dimension_key": "HC",
                    "domain_key": "cc",
                    "domain_name": "Colaboração",
                },
            )
            cls.urgency = AssessmentItem(
                framework_id=FRAMEWORK_ID,
                axis="DA — Digital Architecture / Capacidades (Futuro)",
                question_text="Quando a escola pretende reforçar a tecnologia?",
                question_type="multiple_choice",
                options=_options(future),
                rubric_grades=future,
                legacy_id_ques=69003,
                item_metadata={
                    "prefu_ques": "F",
                    "dimension_key": "DA",
                    "domain_key": "cap",
                    "domain_name": "Capacidades",
                },
            )
            db.session.add_all([cls.strategy, cls.collaboration, cls.urgency])
            db.session.commit()
            cls.strategy_id = cls.strategy.id
            cls.collaboration_id = cls.collaboration.id
            cls.urgency_id = cls.urgency.id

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

    def setUp(self):
        with self.app.app_context():
            self.tenant = Tenant(name=f"Escola 69 {uuid.uuid4().hex[:8]}")
            self.user = User(name="Gestor 69", email=f"p69-{uuid.uuid4().hex}@example.invalid")
            db.session.add_all([self.tenant, self.user])
            db.session.flush()
            db.session.add(TenantUser(tenant_id=self.tenant.id, user_id=self.user.id, role=ROLE_LED))
            db.session.commit()
            self.tenant_id = self.tenant.id
            self.user_id = self.user.id
            self.tenant_ids.append(self.tenant_id)
            self.user_ids.append(self.user_id)

    def tearDown(self):
        with self.app.app_context():
            AssessmentResponse.query.filter_by(tenant_id=self.tenant_id).delete(synchronize_session=False)
            AssessmentSubmission.query.filter_by(tenant_id=self.tenant_id).delete(synchronize_session=False)
            TenantUser.query.filter_by(tenant_id=self.tenant_id).delete(synchronize_session=False)
            Tenant.query.filter_by(id=self.tenant_id).delete(synchronize_session=False)
            User.query.filter_by(id=self.user_id).delete(synchronize_session=False)
            db.session.commit()

    @contextmanager
    def _session(self):
        with self.app.test_request_context():
            g.tenant_id = self.tenant_id
            g.user_id = self.user_id
            g.framework_id = FRAMEWORK_ID
            g.system_role = ROLE_LED
            yield

    def _agent(self, reply="Como isso acontece hoje?", proposals=None, focus=None, done=False):
        body = {
            "reply": reply,
            "proposals": proposals or [],
            "focus_item_id": focus,
            "theme_done": done,
        }
        return patch(
            "app.services.assessment_conversation_service.run_agent",
            return_value=json.dumps(body),
        )

    def test_labels_have_no_acronym(self):
        present = describe_item(
            type("Item", (), {
                "axis": "DA — Digital Architecture / Capacidades (Presente)",
                "item_metadata": {
                    "dimension_key": "DA",
                    "domain_key": "cap",
                    "domain_name": "Capacidades",
                    "prefu_ques": "P",
                },
            })(),
            LabelCatalog.empty(),
        )
        future = describe_item(
            type("Item", (), {
                "axis": "DA — Digital Architecture / Capacidades (Futuro)",
                "item_metadata": {
                    "dimension_key": "DA",
                    "domain_key": "cap",
                    "domain_name": "Capacidades",
                    "prefu_ques": "F",
                },
            })(),
            LabelCatalog.empty(),
        )
        self.assertEqual(present["axis_label"], "Arquitetura Digital · Capacidades · Hoje")
        self.assertEqual(future["axis_label"], "Arquitetura Digital · Capacidades · Urgência")
        for label in (present["axis_label"], future["axis_label"], present["theme_label"]):
            self.assertNotRegex(label, r"\b(DA|FS|SV|HC|LA)\b")
            self.assertNotIn("Digital Architecture", label)
            self.assertNotIn("Presente", label)
            self.assertNotIn("Futuro", label)

    def test_script_advances_and_resumes(self):
        speech = "a equipe conhece a estratégia e comenta ela nas reuniões"
        service = AssessmentConversationService()
        prompts = []

        def fake_agent(**kwargs):
            prompts.append(kwargs.get("system") or "")
            said = " ".join(
                turn.get("content") or ""
                for turn in (kwargs.get("messages") or [])
                if turn.get("role") == "user"
            )
            if speech in said:
                proposals = [{
                    "assessment_item_id": str(self.strategy_id),
                    "selected_value": 3,
                    "justification": speech,
                }]
            else:
                proposals = []
            return json.dumps({
                "reply": "Me conta como isso acontece hoje.",
                "proposals": proposals,
                "focus_item_id": str(self.strategy_id),
                "theme_done": True,
            })

        with self._session(), patch(
            "app.services.assessment_conversation_service.run_agent",
            side_effect=lambda *args, **kwargs: fake_agent(**kwargs),
        ) as agent:
            opening = service.handle_message(message="", history=[])
            self.assertTrue(opening["reply"].startswith(OPENING))
            self.assertEqual(opening["coverage"]["theme_index"], 1)
            self.assertEqual(opening["coverage"]["theme_label"], "Visão Compartilhada · Estratégia Digital")
            self.assertEqual(agent.call_count, 1)

            answered = service.handle_message(message=speech, history=[])
            self.assertIn("Confere?", answered["reply"])
            self.assertEqual(answered["updated_items"][0]["origem"], "inferida")
            self.assertTrue(answered["awaiting_confirm"])
            stored = AssessmentResponse.query.filter_by(assessment_item_id=self.strategy_id).one()
            self.assertEqual(stored.selected_value, 3)
            self.assertEqual(stored.raw_response["justification"], speech)
            self.assertEqual(stored.raw_response["origem"], "inferida")

            paused = service.handle_message(message="parar por hoje", history=[])
            self.assertIn("Paramos por hoje", paused["reply"])
            self.assertTrue(paused["paused"])
            self.assertEqual(agent.call_count, 2)

            resumed = service.handle_message(
                message="quando eu voltar quero seguir deste ponto da estratégia",
                history=[],
            )
            self.assertIn("Confere?", resumed["reply"])
            self.assertEqual(resumed["coverage"]["theme_label"], "Visão Compartilhada · Estratégia Digital")
            self.assertEqual(agent.call_count, 2)

            advanced = service.handle_message(message="confere", history=[])
            self.assertEqual(advanced["coverage"]["theme_label"], "Coração e Conexão · Colaboração")
            self.assertIn("colaboram", prompts[-1])
            confirmed = AssessmentResponse.query.filter_by(assessment_item_id=self.strategy_id).one()
            self.assertEqual(confirmed.raw_response["origem"], "confirmada")
            self.assertEqual(confirmed.raw_response["justification"], speech)
            self.assertEqual(confirmed.selected_value, 3)

    def test_skip_and_back(self):
        prompts = []

        def fake_agent(**kwargs):
            prompts.append(kwargs.get("system") or "")
            return json.dumps({"reply": "Pergunta aberta.", "proposals": [], "theme_done": False})

        service = AssessmentConversationService()
        with self._session(), patch(
            "app.services.assessment_conversation_service.run_agent",
            side_effect=lambda *args, **kwargs: fake_agent(**kwargs),
        ):
            service.handle_message(message="", history=[])
            skipped = service.handle_message(message="pular", history=[])
            self.assertEqual(skipped["coverage"]["theme_label"], "Coração e Conexão · Colaboração")
            self.assertIn("colaboram", prompts[-1])
            back = service.handle_message(message="voltar", history=[])
            self.assertEqual(back["coverage"]["theme_label"], "Visão Compartilhada · Estratégia Digital")
            self.assertIn("conhece a estratégia", prompts[-1])

    def test_skips_theme_without_pending(self):
        prompts = []

        def fake_agent(**kwargs):
            prompts.append(kwargs.get("system") or "")
            return json.dumps({"reply": "Seguimos.", "proposals": [], "theme_done": False})

        service = AssessmentConversationService()
        with self._session(), patch(
            "app.services.assessment_conversation_service.run_agent",
            side_effect=lambda *args, **kwargs: fake_agent(**kwargs),
        ):
            submission = service.assessment._get_or_create_draft_submission(
                self.user_id, self.tenant_id, FRAMEWORK_ID
            )
            db.session.add(
                AssessmentResponse(
                    tenant_id=self.tenant_id,
                    submission_id=submission.id,
                    assessment_item_id=self.strategy_id,
                    user_id=self.user_id,
                    selected_value=2,
                    raw_response={"option_index": 2, "justification": "já estava respondida", "origem": "manual"},
                )
            )
            db.session.commit()
            result = service.handle_message(message="", history=[])
            self.assertEqual(result["coverage"]["theme_label"], "Coração e Conexão · Colaboração")
            self.assertNotIn("conhece a estratégia", prompts[-1])
            self.assertIn("colaboram", prompts[-1])

    def test_rejects_proposal_without_excerpt(self):
        speech = "a equipe ainda está se acostumando com a estratégia digital"
        service = AssessmentConversationService()
        body = json.dumps({
            "reply": "Entendi uma parte.",
            "proposals": [{
                "assessment_item_id": str(self.strategy_id),
                "selected_value": 4,
                "justification": "nota alta inventada",
            }],
        })
        with self._session(), patch(
            "app.services.assessment_conversation_service.run_agent",
            return_value=body,
        ):
            service.handle_message(message="", history=[])
            result = service.handle_message(message=speech, history=[])
            self.assertIn("trecho", result["reply"])
            self.assertEqual(result["rejected"][0]["reason"], "sem trecho da fala")
            self.assertIsNone(
                AssessmentResponse.query.filter_by(assessment_item_id=self.strategy_id).one_or_none()
            )

    def test_rejects_excerpt_from_an_earlier_theme(self):
        earlier = "a equipe conhece a estratégia e comenta ela nas reuniões"
        service = AssessmentConversationService()
        body = json.dumps({
            "reply": "Vou anotar.",
            "proposals": [{
                "assessment_item_id": str(self.strategy_id),
                "selected_value": 3,
                "justification": earlier,
            }],
        })
        with self._session(), patch(
            "app.services.assessment_conversation_service.run_agent",
            return_value=body,
        ):
            result = service.handle_message(
                message="agora quero falar de outro assunto da escola",
                history=[{"role": "user", "content": earlier}],
            )
            self.assertEqual(result["rejected"][0]["reason"], "sem trecho da fala")
            self.assertIsNone(
                AssessmentResponse.query.filter_by(assessment_item_id=self.strategy_id).one_or_none()
            )

    def test_future_incoherence_asks_clarification(self):
        speech = "está sem verba para os próximos meses"
        service = AssessmentConversationService()
        body = json.dumps({
            "reply": "Vou anotar a urgência.",
            "proposals": [{
                "assessment_item_id": str(self.urgency_id),
                "selected_value": 4,
                "justification": speech,
            }],
        })
        with self._session(), patch(
            "app.services.assessment_conversation_service.run_agent",
            return_value=body,
        ) as agent:
            opening = service.handle_message(
                message="",
                history=[],
                dimension_key="DA",
                domain_key="cap",
            )
            self.assertIn("urgente", opening["reply"])
            self.assertEqual(agent.call_count, 0)
            result = service.handle_message(message=speech, history=[])
            self.assertEqual(agent.call_count, 1)
            self.assertIn("Não registrei", result["reply"])
            self.assertIsNone(
                AssessmentResponse.query.filter_by(assessment_item_id=self.urgency_id).one_or_none()
            )

    def test_manual_adjustment_keeps_justification(self):
        with self._session():
            submission = AssessmentService()._get_or_create_draft_submission(
                self.user_id, self.tenant_id, FRAMEWORK_ID
            )
            AssessmentService()._upsert_responses(
                submission,
                self.user_id,
                self.tenant_id,
                [{
                    "assessment_item_id": str(self.strategy_id),
                    "selected_value": 2,
                    "option_index": 2,
                    "justification": "a equipe conhece a estratégia e comenta ela nas reuniões",
                    "origem": "inferida",
                }],
            )
            db.session.commit()
            AssessmentService()._upsert_responses(
                submission,
                self.user_id,
                self.tenant_id,
                [{
                    "assessment_item_id": str(self.strategy_id),
                    "selected_value": 4,
                    "option_index": 4,
                    "origem": "manual",
                }],
            )
            db.session.commit()
            stored = AssessmentResponse.query.filter_by(assessment_item_id=self.strategy_id).one()
            self.assertEqual(stored.selected_value, 4)
            self.assertEqual(stored.raw_response["origem"], "manual")
            self.assertEqual(
                stored.raw_response["justification"],
                "a equipe conhece a estratégia e comenta ela nas reuniões",
            )

    def test_covered_theme_does_not_call_the_agent(self):
        service = AssessmentConversationService()
        with self._session(), patch(
            "app.services.assessment_conversation_service.run_agent",
        ) as agent:
            submission = service.assessment._get_or_create_draft_submission(
                self.user_id, self.tenant_id, FRAMEWORK_ID
            )
            submission.conversation_script = {
                "started": True,
                "paused": False,
                "awaiting_confirm": False,
                "current": "SV|ds",
                "skipped": [],
                "confirmed": [],
                "visited": ["SV|ds"],
                "last_question": None,
            }
            db.session.add(
                AssessmentResponse(
                    tenant_id=self.tenant_id,
                    submission_id=submission.id,
                    assessment_item_id=self.strategy_id,
                    user_id=self.user_id,
                    selected_value=3,
                    raw_response={
                        "option_index": 3,
                        "justification": "a equipe conhece a estratégia e comenta ela nas reuniões",
                        "origem": "inferida",
                    },
                )
            )
            db.session.commit()
            result = service.handle_message(message="quero detalhar mais esse ponto", history=[])
            agent.assert_not_called()
            self.assertIn("Confere?", result["reply"])
            self.assertIn("Anotei o que você contou neste tema.", result["reply"])
            self.assertIn("Estratégia digital hoje: **Estruturada (3)**", result["reply"])
            self.assertIn("a equipe conhece a estratégia e comenta ela nas reuniões", result["reply"])
            self.assertNotIn("A equipe conhece a estratégia digital da escola?", result["reply"])
            self.assertEqual(result["coverage"]["theme_label"], "Visão Compartilhada · Estratégia Digital")

    def test_accepts_excerpt_from_an_earlier_message_in_the_same_theme(self):
        earlier = "a coordenação tem uma direção escrita, mas os professores não conhecem o papel de cada um"
        service = AssessmentConversationService()
        silent = json.dumps({"reply": "Pode me contar mais um pouco?", "proposals": []})
        noted = json.dumps({
            "reply": "Vou anotar.",
            "proposals": [{
                "assessment_item_id": str(self.strategy_id),
                "selected_value": 2,
                "justification": earlier,
            }],
        })
        with self._session(), patch(
            "app.services.assessment_conversation_service.run_agent",
            side_effect=[silent, silent, noted],
        ):
            service.handle_message(message="", history=[])
            service.handle_message(message=earlier, history=[])
            result = service.handle_message(message="pode anotar o que eu disse antes", history=[])
            stored = AssessmentResponse.query.filter_by(assessment_item_id=self.strategy_id).one()
            self.assertEqual(stored.raw_response["justification"], earlier)
            self.assertEqual(result["updated_items"][0]["assessment_item_id"], str(self.strategy_id))

    def test_rejects_excerpt_spoken_in_another_theme(self):
        earlier = "a coordenação tem uma direção escrita, mas os professores não conhecem o papel de cada um"
        service = AssessmentConversationService()
        silent = json.dumps({"reply": "Como isso acontece hoje?", "proposals": []})
        borrowed = json.dumps({
            "reply": "Vou anotar.",
            "proposals": [{
                "assessment_item_id": str(self.collaboration_id),
                "selected_value": 1,
                "justification": earlier,
            }],
        })
        with self._session(), patch(
            "app.services.assessment_conversation_service.run_agent",
            side_effect=[silent, silent, silent, borrowed],
        ):
            service.handle_message(message="", history=[])
            service.handle_message(message=earlier, history=[])
            service.handle_message(message="", history=[], dimension_key="HC", domain_key="cc")
            result = service.handle_message(
                message="a colaboração fica por conta de cada professor",
                history=[],
            )
            self.assertEqual(result["rejected"][0]["reason"], "sem trecho da fala")
            self.assertIsNone(
                AssessmentResponse.query.filter_by(assessment_item_id=self.collaboration_id).one_or_none()
            )


class GlossaryDisplayTests(unittest.TestCase):
    def test_education_question_is_rewritten_only_on_display(self):
        glossary = glossary_for_framework(type("Framework", (), {"industry": "Educacao", "rules_metadata": {}})())
        source = (
            "Nossa estratégia de TD educacional usa o modelo de negócio digital "
            "e quer ser referência no mercado."
        )
        shown = apply_swaps(source, glossary)
        self.assertIn("TD", source)
        self.assertIn("transformação digital", shown)
        self.assertNotIn(" TD ", f" {shown} ")
        self.assertIn("forma de a escola criar e oferecer seus programas", shown)
        self.assertNotIn("modelo de negócio", shown)
        self.assertNotIn("jeito da escola se organizar", shown)
        self.assertIn("referência entre as escolas", shown)
        self.assertNotIn("mercado", shown)

    def test_education_domain_labels_come_from_the_sector(self):
        glossary = glossary_for_framework(type("Framework", (), {"industry": "Educacao", "rules_metadata": {}})())
        item = type("Item", (), {
            "axis": "",
            "item_metadata": {
                "dimension_key": "SV",
                "domain_key": "bm",
                "domain_name": "Modelo de Negócio Digital",
            },
        })()
        info = describe_item(item, LabelCatalog.empty(), glossary)
        self.assertEqual(info["domain_label"], "Novas ofertas educacionais")
        self.assertEqual(item.item_metadata["domain_name"], "Modelo de Negócio Digital")

    def test_construction_keeps_the_stored_domain_label(self):
        glossary = glossary_for_framework(type("Framework", (), {"industry": "Construcao", "rules_metadata": {}})())
        item = type("Item", (), {
            "axis": "",
            "item_metadata": {
                "dimension_key": "SV",
                "domain_key": "bm",
                "domain_name": "Modelo de Negócio Digital",
            },
        })()
        info = describe_item(item, LabelCatalog.empty(), glossary)
        self.assertEqual(info["domain_label"], "Modelo de Negócio Digital")
        shown = apply_swaps("estratégia de TD", glossary)
        self.assertEqual(shown, "estratégia de TD")
