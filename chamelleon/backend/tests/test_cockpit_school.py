"""Cockpit novo: matriz, célula, briefing, equipe e funções por setor."""

from __future__ import annotations

import unittest
import uuid

from app import create_app
from app.core.professional_role_catalog import (
    education_role_catalog,
    education_valid_roles,
    get_role_catalog,
)
from app.core.rbac.constants import ROLE_LED
from app.database.models import (
    AssessmentItem,
    AssessmentResponse,
    AssessmentSubmission,
    Framework,
    FrameworkBlock,
    FrameworkDeliverable,
    FrameworkDimension,
    FrameworkDomain,
    Tenant,
    TenantFramework,
    TenantUser,
    User,
    db,
)
from app.models.capacity_models import Professional, SprintSquad
from app.models.okr_models import OkrDriver, OkrKeyResult, OkrObjective
from app.models.td_models import TdKanbanStage, TdPlan, TdSprint
from app.services.cockpit_school import (
    allocation_status,
    build_school_blocks,
    cell_detail,
    cell_priority,
    collect_dexter_today,
    dexter_briefing,
    display_role,
    strategic_briefing,
    tactical_briefing,
)
from app.services.cockpit_service import build_cockpit


class CockpitSchoolRulesTests(unittest.TestCase):
    def test_priority(self):
        self.assertEqual(cell_priority(2, 4), 4.0)
        self.assertIsNone(cell_priority(None, 4))

    def test_briefing_each_layer_with_and_without_signal(self):
        quiet = strategic_briefing([], [])
        self.assertFalse(quiet["signal"])
        self.assertEqual(quiet["text"], "Nada urgente agora.")
        gap = strategic_briefing(
            [{"name": "Visão · Estratégia", "priority": 7.5, "href": "/strategic-planning?dimension=SV&domain=ds"}],
            [],
        )
        self.assertEqual(gap["tag"], "Lacuna descoberta")
        self.assertIn("Visão", gap["text"])
        lowest = strategic_briefing(
            [],
            [
                {"name": "Visão Compartilhada", "present": 2.28},
                {"name": "Arquitetura Digital", "present": 2.11},
            ],
        )
        self.assertEqual(lowest["tag"], "Menor presente")
        self.assertIn("Arquitetura Digital", lowest["text"])
        self.assertFalse(strategic_briefing([], [{"name": "Sem nota"}])["signal"])

        self.assertFalse(tactical_briefing([], [], [])["signal"])
        risk = tactical_briefing([], [], [{"code": "HC-2", "progress": 10}, {"code": "SV-2", "progress": 40}])
        self.assertEqual(risk["tag"], "KR em risco")
        self.assertIn("HC-2", risk["text"])
        stalled = tactical_briefing([], [{"id": "s1", "title": "Rotina parada", "days": 20}], [])
        self.assertEqual(stalled["tag"], "Sprint parada")
        empty = tactical_briefing([{"id": "s2", "title": "Sem equipe"}], [], [])
        self.assertEqual(empty["tag"], "Sprint sem equipe")

        self.assertFalse(dexter_briefing(None, None)["signal"])
        hot = dexter_briefing({"name": "Turma 7A", "count": 4}, {"id": "t", "title": "Ticket"})
        self.assertEqual(hot["tag"], "Do Gemba")
        self.assertIn("Turma 7A", hot["text"])
        ticket = dexter_briefing(None, {"id": "abc", "title": "Causa sem decisão"})
        self.assertIn("/kaizen?ticket=abc", ticket["href"])

    def test_dexter_today_with_and_without_signals(self):
        quiet = collect_dexter_today(None, None, [], [], [], [])
        self.assertEqual(quiet, [])
        cheio = collect_dexter_today(
            {"name": "Turma 7A", "count": 4},
            {"id": "abc", "title": "Chamada sem registro"},
            [{"id": "s2", "title": "Sem equipe"}],
            [{"id": "s1", "title": "Rotina parada", "days": 20}],
            [{"code": "HC-2", "progress": 10}],
            [{"name": "Visão · Estratégia", "priority": 7.5, "href": "/strategic-planning?dimension=SV&domain=ds"}],
        )
        self.assertEqual([item["kind"] for item in cheio], ["gemba", "kaizen", "sprint"])
        self.assertEqual(
            [item["action_label"] for item in cheio],
            ["Levar ao Kaizen", "Decidir agora", "Formar squad"],
        )
        self.assertTrue(all("Agente" not in item["text"] for item in cheio))
        self.assertNotIn("layer", cheio[0])
        so_lacuna = collect_dexter_today(
            None,
            None,
            [],
            [],
            [],
            [{"name": "Visão · Estratégia", "priority": 7.5, "href": "/strategic-planning?dimension=SV&domain=ds"}],
        )
        self.assertEqual(so_lacuna[0]["action_label"], "Criar KR")
        self.assertIn("lacuna de maior prioridade", so_lacuna[0]["text"])

    def test_allocation_and_role_labels(self):
        self.assertEqual(allocation_status(0), "Livre")
        self.assertEqual(allocation_status(1), "Alocada")
        self.assertEqual(allocation_status(3), "Sobrecarregada")
        self.assertEqual(display_role("Dev", education=True), "Executor")
        self.assertEqual(display_role("PO", education=True), "Quem conduz a iniciativa")
        self.assertEqual(display_role("Gerente_Projeto", education=True), "Coordenação do projeto")
        self.assertEqual(display_role("Analista_Negocio", education=True), "Especialista pedagógico")
        self.assertEqual(display_role("Dev", education=False), "Dev")
        education = education_role_catalog()
        self.assertEqual(
            next(item["label"] for item in education if item["value"] == "Dev"),
            "Executor",
        )
        self.assertNotIn("Professor", [item["value"] for item in education])
        self.assertIn("Dev", education_valid_roles())
        self.assertNotIn("Professor", education_valid_roles())
        others = get_role_catalog(set())
        self.assertIn("Dev", [item["value"] for item in others])
        self.assertNotIn("Professor", [item["value"] for item in others])


class CockpitSchoolDataTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = create_app()
        suffix = uuid.uuid4().hex[:8]
        cls.fw = f"p51-{suffix}"
        cls.tenant = uuid.uuid4()
        cls.user = uuid.uuid4()
        with cls.app.app_context():
            framework = Framework(
                id=cls.fw,
                name=f"Escola {suffix}",
                industry="educação",
                rules_metadata={"sector": "educação"},
                is_active=True,
            )
            db.session.add(framework)
            db.session.flush()
            dimension = FrameworkDimension(
                framework_id=cls.fw,
                legacy_id_dime=1,
                dimension_key="SV",
                name_dime="Visão Compartilhada (SV)",
                perspective_dime="Estratégia",
                display_order=1,
            )
            domain = FrameworkDomain(
                framework_id=cls.fw,
                legacy_id_doma=1,
                domain_key="ds",
                name_doma="Estratégia Digital (ds)",
                display_order=1,
            )
            db.session.add_all([dimension, domain])
            db.session.flush()
            block = FrameworkBlock(
                framework_id=cls.fw,
                dimension_id=dimension.id,
                domain_id=domain.id,
                name_bloc="Missão Digital",
                desc_bloc="A missão que a escola conta.",
                legacy_id_bloc=1,
            )
            db.session.add(block)
            db.session.flush()
            db.session.add(
                FrameworkDeliverable(
                    framework_id=cls.fw,
                    block_id=block.id,
                    name_derv="Texto da missão em uma página",
                    legacy_id_derv=1,
                )
            )
            presente = AssessmentItem(
                framework_id=cls.fw,
                axis="SV",
                question_text="A missão digital é conhecida?",
                question_type="scale",
                rubric_grades=[
                    {"grade": 1, "label": "Inicial", "description": "Quase ninguém conta."},
                    {"grade": 2, "label": "Em prática", "description": "Parte da equipe conta."},
                    {"grade": 3, "label": "Estabelecido", "description": "A escola inteira conta."},
                ],
                item_metadata={"dimension_key": "SV", "domain_key": "ds", "prefu_ques": "P", "legacy_id_dime": 1},
            )
            futuro = AssessmentItem(
                framework_id=cls.fw,
                axis="SV",
                question_text="Quando isso precisa andar?",
                question_type="scale",
                rubric_grades=[{"grade": 4, "label": "Curto prazo", "description": "Nos próximos meses."}],
                item_metadata={"dimension_key": "SV", "domain_key": "ds", "prefu_ques": "F", "legacy_id_dime": 1},
            )
            db.session.add_all(
                [
                    presente,
                    futuro,
                    Tenant(id=cls.tenant, name=f"Escola {suffix}"),
                    User(id=cls.user, name="Líder", email=f"p51-{suffix}@example.com"),
                ]
            )
            db.session.flush()
            submission = AssessmentSubmission(
                tenant_id=cls.tenant,
                user_id=cls.user,
                framework_id=cls.fw,
                status="completed",
                score_global=2.28,
                maturity_level_name="Definido",
                pdim_pres={"1": 2.28},
                pdim_sect_pres={"1": 2.33},
            )
            db.session.add(submission)
            db.session.flush()
            db.session.add_all(
                [
                    AssessmentResponse(
                        tenant_id=cls.tenant,
                        submission_id=submission.id,
                        assessment_item_id=presente.id,
                        user_id=cls.user,
                        selected_value=2,
                    ),
                    AssessmentResponse(
                        tenant_id=cls.tenant,
                        submission_id=submission.id,
                        assessment_item_id=futuro.id,
                        user_id=cls.user,
                        selected_value=4,
                    ),
                    TenantUser(tenant_id=cls.tenant, user_id=cls.user, role=ROLE_LED),
                    TenantFramework(tenant_id=cls.tenant, framework_id=cls.fw, status="active"),
                ]
            )
            driver = OkrDriver(tenant_id=cls.tenant, name="Visão", dimension_key="SV", sort_order=1)
            db.session.add(driver)
            db.session.flush()
            objective = OkrObjective(tenant_id=cls.tenant, driver_id=driver.id, description="Clarear a visão")
            db.session.add(objective)
            db.session.flush()
            db.session.add(
                OkrKeyResult(
                    tenant_id=cls.tenant,
                    objective_id=objective.id,
                    description="Maturidade de visão",
                    kr_type="maturidade",
                    domain_key="ds",
                    target_value=3.0,
                    current_value=2.28,
                    start_value=2.28,
                    metric_unit="nível",
                )
            )
            ana = Professional(tenant_id=cls.tenant, name="Ana", role="Professor", email=f"ana-{suffix}@example.com")
            bruno = Professional(tenant_id=cls.tenant, name="Bruno", role="Dev", email=f"bruno-{suffix}@example.com")
            dora = Professional(tenant_id=cls.tenant, name="Dora", role="Coordenacao", email=f"dora-{suffix}@example.com")
            carla = Professional(tenant_id=cls.tenant, name="Carla", role="Secretaria", email=f"carla-{suffix}@example.com")
            plan = TdPlan(tenant_id=cls.tenant, is_active=True)
            db.session.add_all([ana, bruno, dora, carla, plan])
            db.session.flush()
            sprints = []
            for index, po in enumerate((ana, bruno, bruno, bruno), start=1):
                sprint = TdSprint(
                    tenant_id=cls.tenant,
                    plan_id=plan.id,
                    title=f"Sprint {index}",
                    paneldx_domain="ds",
                    kanban_stage=TdKanbanStage.PLANEJADA.value,
                )
                db.session.add(sprint)
                db.session.flush()
                db.session.add(
                    SprintSquad(tenant_id=cls.tenant, sprint_id=sprint.id, po_id=po.id, sm_id=dora.id)
                )
                sprints.append(sprint)
            db.session.commit()
            from app.core.professional_role_catalog import migrate_education_school_functions

            migrate_education_school_functions()

    @classmethod
    def tearDownClass(cls):
        with cls.app.app_context():
            db.session.rollback()
            SprintSquad.query.filter_by(tenant_id=cls.tenant).delete(synchronize_session=False)
            TdSprint.query.filter_by(tenant_id=cls.tenant).delete(synchronize_session=False)
            TdPlan.query.filter_by(tenant_id=cls.tenant).delete(synchronize_session=False)
            Professional.query.filter_by(tenant_id=cls.tenant).delete(synchronize_session=False)
            OkrKeyResult.query.filter_by(tenant_id=cls.tenant).delete(synchronize_session=False)
            OkrObjective.query.filter_by(tenant_id=cls.tenant).delete(synchronize_session=False)
            OkrDriver.query.filter_by(tenant_id=cls.tenant).delete(synchronize_session=False)
            AssessmentResponse.query.filter_by(tenant_id=cls.tenant).delete(synchronize_session=False)
            AssessmentSubmission.query.filter_by(tenant_id=cls.tenant).delete(synchronize_session=False)
            TenantFramework.query.filter_by(tenant_id=cls.tenant).delete(synchronize_session=False)
            TenantUser.query.filter_by(tenant_id=cls.tenant).delete(synchronize_session=False)
            Tenant.query.filter_by(id=cls.tenant).delete(synchronize_session=False)
            User.query.filter_by(id=cls.user).delete(synchronize_session=False)
            FrameworkDeliverable.query.filter_by(framework_id=cls.fw).delete(synchronize_session=False)
            FrameworkBlock.query.filter_by(framework_id=cls.fw).delete(synchronize_session=False)
            AssessmentItem.query.filter_by(framework_id=cls.fw).delete(synchronize_session=False)
            FrameworkDomain.query.filter_by(framework_id=cls.fw).delete(synchronize_session=False)
            FrameworkDimension.query.filter_by(framework_id=cls.fw).delete(synchronize_session=False)
            Framework.query.filter_by(id=cls.fw).delete(synchronize_session=False)
            db.session.commit()

    def test_dimensions_matrix_and_cell(self):
        with self.app.app_context():
            cockpit = build_cockpit(self.tenant)
            detail = cell_detail(self.tenant, "SV", "ds")
        sv = next(item for item in cockpit["dimensions"] if item["key"] == "SV")
        self.assertEqual(sv["present"], 2.28)
        self.assertEqual(sv["target"], 3.0)
        self.assertEqual(sv["distance"], -0.72)
        self.assertNotIn("reference", sv)
        self.assertNotIn("below_reference", sv)
        self.assertEqual(sv["name"], "Visão Compartilhada")
        cell = cockpit["matrix"]["cells"][0]
        self.assertEqual(cell["pres"], 2.0)
        self.assertEqual(cell["urgency"], 4.0)
        self.assertEqual(cell["priority"], 4.0)
        self.assertNotIn("below_reference", cell)
        self.assertEqual(cell["kr_codes"], ["SV-1"])
        self.assertEqual(cockpit["matrix"]["domains"][0]["name"], "Estratégia Digital")
        self.assertEqual(cockpit["maturity"]["next_round_target"], 3.0)
        pergunta = detail["present_questions"][0]
        marcada = next(opcao for opcao in pergunta["scale"] if opcao["selected"])
        self.assertEqual(marcada["label"], "Em prática")
        self.assertEqual(marcada["description"], "Parte da equipe conta.")
        self.assertEqual(len(pergunta["scale"]), 3)
        self.assertEqual(detail["future_questions"][0]["selected"]["label"], "Curto prazo")
        self.assertEqual(detail["blocks"][0]["first_deliverable"], "Texto da missão em uma página")
        self.assertEqual(detail["dimension_target"], 3.0)
        self.assertNotIn("reference", detail)
        self.assertNotIn("briefing", cockpit)
        self.assertIsInstance(cockpit["dexter_today"], list)
        self.assertTrue(all("layer" not in item and "sigil" not in item for item in cockpit["dexter_today"]))

    def test_team_allocation(self):
        with self.app.app_context():
            blocks = build_school_blocks(self.tenant)
        team = blocks["team"]
        self.assertEqual(team["title"], "Time da transformação")
        by_role = {item["role"]: item for item in team["roles"]}
        self.assertNotIn("Professor", by_role)
        self.assertNotIn("Secretaria", by_role)
        ana = next(person for person in by_role["Executor"]["people"] if person["name"] == "Ana")
        bruno = next(person for person in by_role["Executor"]["people"] if person["name"] == "Bruno")
        carla = next(person for person in by_role["Executor"]["people"] if person["name"] == "Carla")
        self.assertEqual(ana["status"], "Alocada")
        self.assertEqual(bruno["status"], "Sobrecarregada")
        self.assertEqual(carla["status"], "Livre")
        self.assertEqual(team["legacy_it_shown_as_other"], 0)
        self.assertGreaterEqual(team["overloaded"], 1)
        self.assertGreaterEqual(team["free"], 1)
