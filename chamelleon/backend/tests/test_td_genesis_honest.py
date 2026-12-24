"""Gênese honesta: gemba real, urgência do framework, KR e preservação."""

from __future__ import annotations

import json
import unittest
import uuid
from datetime import date, timedelta
from unittest.mock import patch

from flask import g

from app import create_app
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
from app.models.inove_sync_models import GembaLesson
from app.models.kaizen_models import GembaEvent, GembaPoint
from app.models.okr_models import OkrDriver, OkrKeyResult, OkrObjective
from app.models.operational_models import OperationalSite
from app.models.td_models import TdKanbanStage, TdPlan, TdSprint
from app.services.operational_service import OperationalService
from app.services.assessment_service import AssessmentService
from app.services.td_framework_gap_service import (
    build_urgency_catalog,
    classify_quadrant,
    pick_recommended,
    sort_urgency_pairs,
)
from app.services.td_genesis_language import accept_school_title, polish_justifications, scrub_manager_text
from app.services.td_genesis_service import TdGenesisService
from app.services.td_gemba_facts import EMPTY_GEMBA_NOTE

HORIZON = [
    {"grade": 0, "label": "Sem previsão", "description": "Sem prazo."},
    {"grade": 5, "label": "Curto prazo", "description": "Precisa acontecer logo."},
]
AMBITION = [
    {"grade": 1, "label": "Inicial", "description": "Quase nada no lugar."},
    {"grade": 5, "label": "Referência", "description": "Prática desejada e estável."},
]
CONTEXT = {
    "dados_mercado": "A escola atende famílias do bairro e compete com duas redes vizinhas por matrícula.",
    "dados_clientes": "As famílias pedem rotina estável, professor presente e aviso quando a aula muda.",
    "clima_organizacional": "A coordenação quer menos improviso e mais combinado entre os professores.",
}


class HonestGenesisTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = create_app()
        suffix = uuid.uuid4().hex[:8]
        cls.suffix = suffix
        cls.edu_fw = f"p65-edu-{suffix}"
        cls.const_fw = f"p65-const-{suffix}"
        cls.school = uuid.uuid4()
        cls.school_user = uuid.uuid4()
        cls.linked = uuid.uuid4()
        cls.linked_user = uuid.uuid4()
        cls.work = uuid.uuid4()
        cls.work_user = uuid.uuid4()
        with cls.app.app_context():
            cls._build_education()
            cls._build_construction()
            db.session.commit()

    @classmethod
    def _build_education(cls):
        db.session.add(
            Framework(
                id=cls.edu_fw,
                name=f"Educação {cls.suffix}",
                industry="educação",
                rules_metadata={"sector": "educação"},
                is_active=True,
            )
        )
        db.session.flush()
        dimension = FrameworkDimension(
            framework_id=cls.edu_fw,
            legacy_id_dime=3,
            dimension_key="FS",
            name_dime="Rotina pedagógica",
            desc_dime="Como a escola organiza o dia.",
            perspective_dime="Processos",
            display_order=3,
        )
        db.session.add(dimension)
        db.session.flush()
        domains = [
            (2, "bm", "Rotina de aula", 1, 5),
            (3, "ic", "Cultura da escola", 1, 4),
            (4, "dc", "Dados da escola", 1, 3),
            (7, "cap", "Pessoas da escola", 1, 3),
            (1, "ds", "Estratégia da escola", 4, 2),
        ]
        cls.blocks = {}
        for legacy, key, name, present, future in domains:
            domain = FrameworkDomain(
                framework_id=cls.edu_fw,
                legacy_id_doma=legacy,
                domain_key=key,
                name_doma=name,
                display_order=legacy,
            )
            db.session.add(domain)
            db.session.flush()
            block = FrameworkBlock(
                framework_id=cls.edu_fw,
                dimension_id=dimension.id,
                domain_id=domain.id,
                name_bloc=f"Bloco {name}",
                desc_bloc=f"Prática de {name}.",
                legacy_id_bloc=legacy,
            )
            db.session.add(block)
            db.session.flush()
            db.session.add(
                FrameworkDeliverable(
                    framework_id=cls.edu_fw,
                    block_id=block.id,
                    name_derv=f"Entrega {name}",
                    legacy_id_derv=legacy,
                )
            )
            cls._items(legacy, key, present, future, HORIZON)
            cls.blocks[key] = {"id": block.id, "name": name, "present": present, "future": future}
        cls._tenant(cls.school, cls.school_user, "Escola aberta", cls.edu_fw)
        cls._tenant(cls.linked, cls.linked_user, "Escola com objetivos", cls.edu_fw)
        cls._submission(cls.school, cls.school_user)
        cls._submission(cls.linked, cls.linked_user)
        cls._okrs()

    @classmethod
    def _items(cls, legacy_domain, domain_key, present, future, rubric):
        for prefu, value in (("P", present), ("F", future)):
            item = AssessmentItem(
                framework_id=cls.edu_fw,
                axis="FS",
                question_text=f"Pergunta {prefu} {domain_key}",
                question_type="scale",
                rubric_grades=rubric,
                item_metadata={
                    "prefu_ques": prefu,
                    "legacy_id_dime": 3,
                    "legacy_id_doma": legacy_domain,
                    "dimension_key": "FS",
                    "domain_key": domain_key,
                },
            )
            db.session.add(item)
            db.session.flush()
            if not hasattr(cls, "answers"):
                cls.answers = []
            cls.answers.append((item.id, value))

    @classmethod
    def _submission(cls, tenant_id, user_id):
        submission = AssessmentSubmission(
            tenant_id=tenant_id,
            user_id=user_id,
            framework_id=cls.edu_fw,
            status="completed",
        )
        db.session.add(submission)
        db.session.flush()
        for item_id, value in cls.answers:
            db.session.add(
                AssessmentResponse(
                    tenant_id=tenant_id,
                    user_id=user_id,
                    submission_id=submission.id,
                    assessment_item_id=item_id,
                    selected_value=value,
                )
            )

    @classmethod
    def _tenant(cls, tenant_id, user_id, name, framework_id):
        db.session.add_all(
            [
                Tenant(id=tenant_id, name=f"{name} {cls.suffix}", context_data=CONTEXT),
                User(id=user_id, name=name, email=f"p65-{user_id.hex[:10]}@example.com"),
                TenantUser(tenant_id=tenant_id, user_id=user_id, role=ROLE_LED),
                TenantFramework(tenant_id=tenant_id, framework_id=framework_id, status="active"),
            ]
        )

    @classmethod
    def _okrs(cls):
        driver = OkrDriver(
            tenant_id=cls.linked,
            name="Rotina pedagógica",
            dimension_key="FS",
        )
        db.session.add(driver)
        db.session.flush()
        objective = OkrObjective(
            tenant_id=cls.linked,
            driver_id=driver.id,
            description="Organizar a rotina das turmas.",
        )
        db.session.add(objective)
        db.session.flush()
        cls.objective_id = objective.id
        cls.kr_block = OkrKeyResult(
            tenant_id=cls.linked,
            objective_id=objective.id,
            description="KR do bloco de cultura",
            kr_type="entrega",
            framework_block_id=cls.blocks["ic"]["id"],
            domain_key="ic",
        )
        cls.kr_domain = OkrKeyResult(
            tenant_id=cls.linked,
            objective_id=objective.id,
            description="KR do domínio de dados",
            kr_type="entrega",
            domain_key="dc",
        )
        cls.kr_maturity = OkrKeyResult(
            tenant_id=cls.linked,
            objective_id=objective.id,
            description="KR de maturidade da dimensão",
            kr_type="maturidade",
        )
        db.session.add_all([cls.kr_block, cls.kr_domain, cls.kr_maturity])
        db.session.flush()
        cls.kr_block_id = cls.kr_block.id
        cls.kr_domain_id = cls.kr_domain.id
        cls.kr_maturity_id = cls.kr_maturity.id

    @classmethod
    def _build_construction(cls):
        db.session.add(
            Framework(
                id=cls.const_fw,
                name=f"Construção {cls.suffix}",
                industry="construção",
                rules_metadata={"sector": "construção"},
                is_active=True,
            )
        )
        db.session.flush()
        dimension = FrameworkDimension(
            framework_id=cls.const_fw,
            legacy_id_dime=1,
            dimension_key="SV",
            name_dime="Frente de obra",
            desc_dime="Como a obra organiza a semana.",
            perspective_dime="Processos",
            display_order=1,
        )
        domain = FrameworkDomain(
            framework_id=cls.const_fw,
            legacy_id_doma=2,
            domain_key="bm",
            name_doma="Processo de campo",
            display_order=2,
        )
        db.session.add_all([dimension, domain])
        db.session.flush()
        block = FrameworkBlock(
            framework_id=cls.const_fw,
            dimension_id=dimension.id,
            domain_id=domain.id,
            name_bloc="Planejar a frente",
            legacy_id_bloc=1,
        )
        db.session.add(block)
        db.session.flush()
        for prefu, value in (("P", 1), ("F", 4)):
            item = AssessmentItem(
                framework_id=cls.const_fw,
                axis="SV",
                question_text=f"Obra {prefu}",
                question_type="scale",
                rubric_grades=AMBITION,
                item_metadata={
                    "prefu_ques": prefu,
                    "legacy_id_dime": 1,
                    "legacy_id_doma": 2,
                    "dimension_key": "SV",
                    "domain_key": "bm",
                },
            )
            db.session.add(item)
            db.session.flush()
            if prefu == "P":
                cls.const_item_p = item.id
            else:
                cls.const_item_f = item.id
        cls._tenant(cls.work, cls.work_user, "Obra teste", cls.const_fw)
        submission = AssessmentSubmission(
            tenant_id=cls.work,
            user_id=cls.work_user,
            framework_id=cls.const_fw,
            status="completed",
        )
        db.session.add(submission)
        db.session.flush()
        db.session.add_all(
            [
                AssessmentResponse(
                    tenant_id=cls.work,
                    user_id=cls.work_user,
                    submission_id=submission.id,
                    assessment_item_id=cls.const_item_p,
                    selected_value=1,
                ),
                AssessmentResponse(
                    tenant_id=cls.work,
                    user_id=cls.work_user,
                    submission_id=submission.id,
                    assessment_item_id=cls.const_item_f,
                    selected_value=4,
                ),
            ]
        )

    @classmethod
    def tearDownClass(cls):
        with cls.app.app_context():
            ids = [cls.school, cls.linked, cls.work]
            TdSprint.query.filter(TdSprint.tenant_id.in_(ids)).delete(synchronize_session=False)
            TdPlan.query.filter(TdPlan.tenant_id.in_(ids)).delete(synchronize_session=False)
            OkrKeyResult.query.filter(OkrKeyResult.tenant_id.in_(ids)).delete(synchronize_session=False)
            OkrObjective.query.filter(OkrObjective.tenant_id.in_(ids)).delete(synchronize_session=False)
            OkrDriver.query.filter(OkrDriver.tenant_id.in_(ids)).delete(synchronize_session=False)
            GembaLesson.query.filter(GembaLesson.tenant_id.in_(ids)).delete(synchronize_session=False)
            GembaEvent.query.filter(GembaEvent.tenant_id.in_(ids)).delete(synchronize_session=False)
            GembaPoint.query.filter(GembaPoint.tenant_id.in_(ids)).delete(synchronize_session=False)
            OperationalSite.query.filter(OperationalSite.tenant_id.in_(ids)).delete(synchronize_session=False)
            AssessmentResponse.query.filter(AssessmentResponse.tenant_id.in_(ids)).delete(
                synchronize_session=False
            )
            AssessmentSubmission.query.filter(AssessmentSubmission.tenant_id.in_(ids)).delete(
                synchronize_session=False
            )
            TenantFramework.query.filter(TenantFramework.tenant_id.in_(ids)).delete(synchronize_session=False)
            TenantUser.query.filter(TenantUser.tenant_id.in_(ids)).delete(synchronize_session=False)
            Tenant.query.filter(Tenant.id.in_(ids)).delete(synchronize_session=False)
            User.query.filter(User.id.in_([cls.school_user, cls.linked_user, cls.work_user])).delete(
                synchronize_session=False
            )
            for framework_id in (cls.edu_fw, cls.const_fw):
                FrameworkDeliverable.query.filter_by(framework_id=framework_id).delete(synchronize_session=False)
                FrameworkBlock.query.filter_by(framework_id=framework_id).delete(synchronize_session=False)
                AssessmentItem.query.filter_by(framework_id=framework_id).delete(synchronize_session=False)
                FrameworkDomain.query.filter_by(framework_id=framework_id).delete(synchronize_session=False)
                FrameworkDimension.query.filter_by(framework_id=framework_id).delete(synchronize_session=False)
                Framework.query.filter_by(id=framework_id).delete(synchronize_session=False)
            db.session.commit()

    def _generate(self, tenant_id, prompts, body=None):
        payload = {"sprints": []} if body is None else body

        def _run(*_args, **kwargs):
            prompts.append(kwargs.get("prompt") or "")
            return json.dumps(payload)

        service = TdGenesisService()
        with self.app.test_request_context():
            g.tenant_id = tenant_id
            with patch("app.services.td_genesis_service.run_agent", side_effect=_run):
                return service.generate_plan(force=True)

    def _sprints(self, tenant_id):
        plan = TdPlan.query.filter_by(tenant_id=tenant_id, is_active=True).one()
        return plan, TdSprint.query.filter_by(plan_id=plan.id).all()

    def test_education_without_occurrences_or_okrs(self):
        prompts = []
        with self.app.app_context():
            self._generate(self.school, prompts)
            plan, sprints = self._sprints(self.school)
            self.assertEqual(plan.survey_snapshot.get("gemba_nota"), EMPTY_GEMBA_NOTE)
            self.assertFalse(any(row.goals_payload.get("gemba_driven") for row in sprints))
            self.assertNotIn("Reduzir aulas interrompidas", " ".join(row.title for row in sprints))
            sustain = plan.survey_snapshot.get("pontos_a_sustentar") or []
            self.assertTrue(any(row["domain_name"] == "Estratégia da escola" for row in sustain))
            self.assertFalse(any((row.goals_payload or {}).get("domain_name") == "Estratégia da escola" for row in sprints))
            self.assertEqual(plan.survey_snapshot.get("objetivos"), "Objetivos ainda não definidos")
            self.assertTrue(all(row.linked_kr_id is None for row in sprints))
            self.assertFalse(any(row.kanban_stage == TdKanbanStage.EXECUCAO.value for row in sprints))
            self.assertEqual(
                sum(1 for row in sprints if (row.goals_payload or {}).get("recomendada_onda1")),
                3,
            )
            diagnostic = [row for row in sprints if not (row.goals_payload or {}).get("gemba_driven")]
            on_board = [row for row in diagnostic if row.kanban_stage == TdKanbanStage.PLANEJADA.value]
            in_backlog = [row for row in diagnostic if row.kanban_stage == TdKanbanStage.BACKLOG.value]
            self.assertLessEqual(len(on_board), 5)
            self.assertEqual(len(on_board) + len(in_backlog), len(diagnostic))
            self.assertTrue(all((row.goals_payload or {}).get("priority_reason") for row in diagnostic))
            self.assertTrue(all("[DIM" not in row.title and "[TÁTICO" not in row.title for row in sprints))
            prompt = prompts[-1]
            self.assertNotIn("DEVES", prompt)
            self.assertNotIn("Utiliza", prompt)
            self.assertIn("urgência", prompt)
            self.assertIn("vocabulário da escola", prompt)
            self.assertIn("PONTOS A SUSTENTAR", prompt)
            self.assertIn("Não invente acontecimentos, números ou falas da escola", prompt)
            self.assertIn("tende a", prompt)
            self.assertIn("framework → estrutura ou método", prompt)
            self.assertIn("onboarding → acolhimento", prompt)
            self.assertIn("cliente → estudantes e famílias", prompt)
            self.assertNotIn("pelo menos 1 sprint gemba", prompt.lower())

    def test_education_links_occurrences_and_preserves_work(self):
        prompts = []
        with self.app.app_context():
            site = OperationalSite(tenant_id=self.linked, name="Unidade centro", industry_type="Educacao")
            db.session.add(site)
            db.session.flush()
            point = GembaPoint(
                tenant_id=self.linked,
                operational_site_id=site.id,
                kind="turma",
                name="Turma 7A",
                external_key=f"7a-{self.suffix}",
            )
            db.session.add(point)
            db.session.flush()
            today = date.today()
            for index in range(3):
                db.session.add(
                    GembaLesson(
                        tenant_id=self.linked,
                        gemba_point_id=point.id,
                        external_lesson_id=f"{self.suffix}-{index}",
                        lesson_date=today - timedelta(days=index + 1),
                        occurrence_type="interrompida",
                        status="registrado",
                    )
                )
            db.session.commit()
            self._generate(self.linked, prompts)
            plan, sprints = self._sprints(self.linked)
            gemba = next(row for row in sprints if (row.goals_payload or {}).get("gemba_driven"))
            self.assertEqual(gemba.title, "Entender por que as aulas estão sendo interrompidas")
            self.assertIn("3 aulas interrompidas", gemba.description)
            self.assertEqual(gemba.kanban_stage, TdKanbanStage.KAIZEN_ENTRADA.value)
            self.assertIsNone(gemba.framework_block_id)
            self.assertIsNone(gemba.linked_kr_id)
            by_domain = {(row.goals_payload or {}).get("domain_key"): row for row in sprints}
            self.assertEqual(by_domain["ic"].linked_kr_id, self.kr_block_id)
            self.assertEqual(by_domain["dc"].linked_kr_id, self.kr_domain_id)
            self.assertEqual(by_domain["cap"].linked_kr_id, self.kr_maturity_id)
            kept = by_domain["ic"]
            kept.kanban_stage = TdKanbanStage.EXECUCAO.value
            kept.title = "[DIM 1] Validação de Problemas"
            kept.linked_kr_id = None
            db.session.commit()
            kept_id = kept.id
            replaced_id = by_domain["cap"].id
            self._generate(self.linked, prompts)
            plan, sprints = self._sprints(self.linked)
            migrated = db.session.get(TdSprint, kept_id)
            self.assertIsNotNone(migrated)
            self.assertEqual(migrated.plan_id, plan.id)
            self.assertEqual(migrated.kanban_stage, TdKanbanStage.EXECUCAO.value)
            self.assertFalse(migrated.title.startswith("[DIM"))
            self.assertEqual(migrated.linked_kr_id, self.kr_block_id)
            self.assertIsNone(db.session.get(TdSprint, replaced_id))
            self.assertEqual(sum(1 for row in sprints if row.framework_block_id == self.blocks["ic"]["id"]), 1)

    def test_construction_keeps_gap_wording_and_does_not_invent_gemba(self):
        prompts = []
        with self.app.app_context():
            self._generate(self.work, prompts)
            plan, sprints = self._sprints(self.work)
            self.assertEqual(plan.survey_snapshot.get("gemba_nota"), EMPTY_GEMBA_NOTE)
            self.assertEqual(plan.survey_snapshot.get("escala_futuro"), "ambicao")
            self.assertFalse(any((row.goals_payload or {}).get("gemba_driven") for row in sprints))
            self.assertIn("gap F−P", prompts[-1])
            self.assertNotIn("urgência", prompts[-1])
            self.assertNotIn("vocabulário da escola", prompts[-1])
            with patch.object(
                OperationalService,
                "reports_summary",
                return_value={
                    "consolidated_impediments": [
                        {"impediment_details": "chuva na laje", "site_name": "Obra Norte"},
                    ]
                },
            ):
                self._generate(self.work, prompts)
            _plan, isolated = self._sprints(self.work)
            self.assertFalse(any((row.goals_payload or {}).get("gemba_driven") for row in isolated))
            with patch.object(
                OperationalService,
                "reports_summary",
                return_value={
                    "consolidated_impediments": [
                        {"impediment_details": "chuva na laje", "site_name": "Obra Norte"},
                        {"impediment_details": "chuva na laje", "site_name": "Obra Norte"},
                        {"impediment_details": "chuva na laje", "site_name": "Obra Norte"},
                    ]
                },
            ):
                self._generate(self.work, prompts)
            _plan, sprints = self._sprints(self.work)
            gemba = next(row for row in sprints if (row.goals_payload or {}).get("gemba_driven"))
            self.assertIn("chuva na laje", gemba.title)
            self.assertIn("3 metas não cumpridas", gemba.description)

    def test_force_false_keeps_the_active_plan(self):
        with self.app.app_context():
            plan, _sprints = self._sprints(self.school)
            service = TdGenesisService()
            with self.app.test_request_context():
                g.tenant_id = self.school
                with patch("app.services.td_genesis_service.run_agent") as agent:
                    result = service.generate_plan(force=False)
            agent.assert_not_called()
            self.assertTrue(result["reused"])
            self.assertEqual(result["plan"]["id"], str(plan.id))

    def test_safe_swaps_leave_the_method_name_and_count_the_rest(self):
        sprints = [
            {
                "title": "Criar um framework de onboarding",
                "description": "Este bloco vira uma sprint.",
                "goals_payload": {
                    "objetivo": "Este bloco vira uma sprint.",
                    "desc_sprn": "Este bloco vira uma sprint.",
                    "justificativa_baseada_no_relatorio": "Lançar um MVP para o cliente com big data.",
                    "criteria_dod": {"required": ["Fechar o onboarding"], "context_education": []},
                    "atividades_taticas": ["Rodar a sprint piloto"],
                    "metodo": "MVPs Ilustrativos e Funcionais",
                },
            }
        ]
        report = scrub_manager_text(
            sprints,
            {
                "safe_swaps": [
                    {"from": "este bloco", "to": "este desafio"},
                    {"from": "framework", "to": "estrutura"},
                    {"from": "onboarding", "to": "acolhimento"},
                    {"from": "sprint", "to": "desafio"},
                ],
                "manager_text_terms": [
                    "framework",
                    "onboarding",
                    "bloco",
                    "sprint",
                    "mvp",
                    "big data",
                    "produto",
                    "cliente",
                    "mercado",
                    "lead",
                    "modelo de negócio",
                ],
            },
        )
        self.assertEqual(sprints[0]["title"], "Criar um estrutura de acolhimento")
        self.assertEqual(sprints[0]["description"], "Este desafio vira uma desafio.")
        self.assertEqual(sprints[0]["goals_payload"]["name_sprn"], sprints[0]["title"])
        self.assertEqual(sprints[0]["goals_payload"]["metodo"], "MVPs Ilustrativos e Funcionais")
        self.assertNotIn("framework", sprints[0]["goals_payload"]["justificativa_baseada_no_relatorio"].lower())
        self.assertEqual(report["trocas"], 6)
        self.assertEqual(report["sem_troca"].get("mvp"), 1)
        self.assertEqual(report["sem_troca"].get("cliente"), 1)
        self.assertEqual(report["sem_troca"].get("big data"), 1)
        self.assertNotIn("framework", report["sem_troca"])
        self.assertNotIn("onboarding", report["sem_troca"])
        self.assertNotIn("sprint", report["sem_troca"])

    def test_form_keeps_the_school_justification_for_genesis(self):
        phrase = "As aulas ainda dependem de um único professor da turma."
        with self.app.app_context():
            submission = AssessmentSubmission.query.filter_by(
                tenant_id=self.school, status="completed"
            ).one()
            item = AssessmentItem.query.filter_by(framework_id=self.edu_fw).first()
            original = AssessmentResponse.query.filter_by(
                submission_id=submission.id, assessment_item_id=item.id
            ).one()
            original_value = original.selected_value
            original_raw = dict(original.raw_response) if isinstance(original.raw_response, dict) else None
            service = AssessmentService()
            service._upsert_responses(
                submission,
                self.school_user,
                self.school,
                [
                    {
                        "assessment_item_id": str(item.id),
                        "selected_value": 2,
                        "option_index": 2,
                        "justification": phrase,
                    }
                ],
            )
            saved = AssessmentResponse.query.filter_by(
                submission_id=submission.id, assessment_item_id=item.id
            ).one()
            saved.raw_response = {**saved.raw_response, "fonte": "conversa"}
            db.session.commit()
            service._upsert_responses(
                submission,
                self.school_user,
                self.school,
                [
                    {
                        "assessment_item_id": str(item.id),
                        "selected_value": 3,
                        "option_index": 3,
                        "justification": "   ",
                    }
                ],
            )
            db.session.commit()
            kept = AssessmentResponse.query.filter_by(
                submission_id=submission.id, assessment_item_id=item.id
            ).one()
            self.assertEqual(kept.selected_value, 3.0)
            self.assertEqual(kept.raw_response["justification"], phrase)
            self.assertEqual(kept.raw_response["option_index"], 3)
            self.assertEqual(kept.raw_response["fonte"], "conversa")
            catalog = build_urgency_catalog(submission)
            voices = [voice for pair in catalog["pares"] for voice in pair.get("falas") or []]
            self.assertIn(phrase, voices)
            kept.selected_value = original_value
            kept.raw_response = original_raw
            db.session.commit()

    def test_quadrant_order_recommended_dimensions_and_low_pair(self):
        self.assertEqual(classify_quadrant(2.5, 4.5)[0], "agir_agora")
        self.assertEqual(classify_quadrant(2, 4)[0], "agir_agora")
        self.assertEqual(classify_quadrant(1, 3)[0], "agir_agora")
        self.assertEqual(classify_quadrant(3, 5)[0], "fortalecer")
        self.assertEqual(classify_quadrant(3, 4.5)[0], "fortalecer")
        self.assertEqual(classify_quadrant(4, 2)[0], "sustentar")
        self.assertEqual(classify_quadrant(1, 1)[0], "acompanhar")
        ordered = sort_urgency_pairs(
            [
                {
                    "quadrante": "agir_agora",
                    "score_futuro": 3,
                    "score_presente": 1,
                    "dimension_num": 2,
                    "domain_name": "Cultura e Clima",
                },
                {
                    "quadrante": "agir_agora",
                    "score_futuro": 3,
                    "score_presente": 1,
                    "dimension_num": 1,
                    "domain_name": "MVPs Ilustrativos e Funcionais",
                },
            ]
        )
        self.assertEqual(ordered[0]["domain_name"], "MVPs Ilustrativos e Funcionais")
        recommended = pick_recommended(
            [
                {"quadrante": "agir_agora", "dimension_key": "sv", "domain_name": "Governança"},
                {"quadrante": "agir_agora", "dimension_key": "sv", "domain_name": "Portal"},
                {"quadrante": "agir_agora", "dimension_key": "hc", "domain_name": "MVPs"},
                {"quadrante": "fortalecer", "dimension_key": "da", "domain_name": "Seleção"},
            ]
        )
        self.assertEqual([row["domain_name"] for row in recommended], ["Governança", "MVPs", "Portal"])
        self.assertEqual(pick_recommended([{"quadrante": "acompanhar", "dimension_key": "sv"}]), [])
        self.assertEqual(
            [row["domain_name"] for row in pick_recommended([
                {"quadrante": "fortalecer", "dimension_key": "sv", "domain_name": "Seleção"},
                {"quadrante": "fortalecer", "dimension_key": "hc", "domain_name": "Caminhos"},
            ])],
            ["Seleção", "Caminhos"],
        )
        self.assertEqual(accept_school_title("Lançar um MVP com o cliente", "Bloco Rotina de aula", ["mvp"]), "Bloco Rotina de aula")
        rows = [
            {"goals_payload": {"justificativa_baseada_no_relatorio": "A prática ainda é inicial neste tema agora 1,50."}},
            {"goals_payload": {"justificativa_baseada_no_relatorio": "A prática ainda é inicial neste tema agora também."}},
        ]
        polish_justifications(rows)
        first = rows[0]["goals_payload"]["justificativa_baseada_no_relatorio"]
        second = rows[1]["goals_payload"]["justificativa_baseada_no_relatorio"]
        self.assertNotIn("1,50", first)
        self.assertNotEqual(tuple(first.split()[:6]), tuple(second.split()[:6]))

    def test_one_interruption_stays_off_the_roadmap(self):
        with self.app.app_context():
            self._add_lessons(self.school, 1)
            self._generate(self.school, [])
            plan, sprints = self._sprints(self.school)
            self.assertFalse(any((row.goals_payload or {}).get("gemba_driven") for row in sprints))
            self.assertIn("abaixo do limiar", plan.survey_snapshot.get("gemba_nota") or "")

    def test_recurrent_interruption_links_the_operational_kr(self):
        with self.app.app_context():
            dimension = FrameworkDimension.query.filter_by(framework_id=self.edu_fw).one()
            domain = FrameworkDomain.query.filter_by(framework_id=self.edu_fw, domain_key="ds").one()
            block = FrameworkBlock(
                framework_id=self.edu_fw,
                dimension_id=dimension.id,
                domain_id=domain.id,
                name_bloc="Conectividade e Nuvem",
                legacy_id_bloc=90,
            )
            db.session.add(block)
            db.session.flush()
            metric = OkrKeyResult(
                tenant_id=self.linked,
                objective_id=self.objective_id,
                description="Aulas sem interrupção",
                kr_type="entrega",
                metric_key="aulas_sem_interrupcao_pct",
                framework_block_id=block.id,
            )
            db.session.add(metric)
            db.session.flush()
            metric_id = metric.id
            block_id = block.id
            self._add_lessons(self.linked, 3)
            self._generate(self.linked, [])
            _plan, sprints = self._sprints(self.linked)
            gemba = next(row for row in sprints if (row.goals_payload or {}).get("gemba_driven"))
            self.assertEqual(gemba.title, "Entender por que as aulas estão sendo interrompidas")
            self.assertEqual(gemba.linked_kr_id, metric_id)
            self.assertEqual(gemba.framework_block_id, block_id)

    def test_forbidden_title_and_decimal_justification_are_normalized(self):
        with self.app.app_context():
            mold = "A prática ainda é inicial neste tema agora com nota 1,00."
            body = {
                "sprints": [
                    {
                        "framework_block_id": str(self.blocks["bm"]["id"]),
                        "nome_sprint": "Lançar um MVP com o cliente",
                        "justificativa_baseada_no_relatorio": mold,
                    },
                    {
                        "framework_block_id": str(self.blocks["ic"]["id"]),
                        "nome_sprint": "Organizar a rotina das turmas",
                        "justificativa_baseada_no_relatorio": mold,
                    },
                ]
            }
            self._generate(self.school, [], body)
            _plan, sprints = self._sprints(self.school)
            by_block = {row.framework_block_id: row for row in sprints}
            mvp = by_block[self.blocks["bm"]["id"]]
            self.assertEqual(mvp.title, "Bloco Rotina de aula")
            self.assertEqual((mvp.goals_payload or {}).get("metodo"), "Bloco Rotina de aula")
            texts = [
                (row.goals_payload or {}).get("justificativa_baseada_no_relatorio") or ""
                for row in sprints
                if (row.goals_payload or {}).get("justificativa_baseada_no_relatorio")
            ]
            self.assertTrue(texts)
            self.assertFalse(any("1,00" in text or "1.00" in text for text in texts))
            openings = [tuple(text.split()[:6]) for text in texts if len(text.split()) >= 6]
            self.assertEqual(len(openings), len(set(openings)))

    def test_no_framework_sprint_when_urgency_is_low(self):
        with self.app.app_context():
            future_ids = [
                item.id
                for item in AssessmentItem.query.filter_by(framework_id=self.edu_fw).all()
                if (item.item_metadata or {}).get("prefu_ques") == "F"
            ]
            AssessmentResponse.query.filter(
                AssessmentResponse.tenant_id == self.school,
                AssessmentResponse.assessment_item_id.in_(future_ids),
            ).update({AssessmentResponse.selected_value: 1}, synchronize_session=False)
            db.session.commit()
            self._generate(self.school, [])
            plan, sprints = self._sprints(self.school)
            self.assertIn("não indicou urgência alta", plan.survey_snapshot.get("sem_sprint_de_framework") or "")
            self.assertEqual(sprints, [])
            watch = plan.survey_snapshot.get("sem_urgencia_agora") or []
            sustain = plan.survey_snapshot.get("pontos_a_sustentar") or []
            self.assertTrue(any(row["domain_name"] == "Rotina de aula" for row in watch))
            self.assertFalse(any(row["domain_name"] == "Rotina de aula" for row in sustain))

    def _add_lessons(self, tenant_id, count):
        site = OperationalSite(tenant_id=tenant_id, name=f"Escola {count}", industry_type="Educacao")
        db.session.add(site)
        db.session.flush()
        point = GembaPoint(
            tenant_id=tenant_id,
            operational_site_id=site.id,
            kind="turma",
            name="Turma",
            external_key=f"turma-{self.suffix}-{count}",
        )
        db.session.add(point)
        db.session.flush()
        today = date.today()
        for index in range(count):
            db.session.add(
                GembaLesson(
                    tenant_id=tenant_id,
                    gemba_point_id=point.id,
                    external_lesson_id=f"{self.suffix}-extra-{tenant_id.hex[:6]}-{index}",
                    lesson_date=today - timedelta(days=index + 1),
                    occurrence_type="interrompida",
                    status="registrado",
                )
            )
        db.session.commit()
