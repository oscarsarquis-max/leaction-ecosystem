"""Cockpit da Transformação — blocos agregados e isolamento entre empresas."""

from __future__ import annotations

import unittest
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import update

from app import create_app
from app.core.rbac.constants import ROLE_LED
from app.database.models import (
    AssessmentSubmission,
    Framework,
    FrameworkDomain,
    Tenant,
    TenantFramework,
    TenantUser,
    User,
    db,
)
from app.models.kaizen_models import (
    STAGE_ALERTA,
    STAGE_CINCO_PORQUES,
    GembaPoint,
    KaizenTicket,
    Restriction,
)
from app.models.okr_models import OkrDriver, OkrKeyResult, OkrObjective
from app.models.operational_models import OperationalSite, WeeklyCommitment
from app.models.td_models import (
    TdAtividade,
    TdAtividadeStatus,
    TdKanbanStage,
    TdOriginType,
    TdPlan,
    TdSprint,
)
from app.services.cockpit_service import build_cockpit


class CockpitTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = create_app()
        cls.client = cls.app.test_client()
        cls.now = datetime.now(timezone.utc)
        suffix = uuid.uuid4().hex[:8]
        cls.fw_a = f"p49-a-{suffix}"
        cls.fw_b = f"p49-b-{suffix}"
        cls.tenant_a = uuid.uuid4()
        cls.tenant_b = uuid.uuid4()
        cls.user_a = uuid.uuid4()
        cls.user_b = uuid.uuid4()
        cls.tenant_ids = [cls.tenant_a, cls.tenant_b]
        cls.user_ids = [cls.user_a, cls.user_b]

        with cls.app.app_context():
            db.session.add_all(
                [
                    Framework(
                        id=cls.fw_a,
                        name="Prompt 49 Educação v1",
                        industry="educação",
                        rules_metadata={"sector": "educação"},
                        is_active=False,
                    ),
                    Framework(
                        id=cls.fw_b,
                        name="Prompt 49 Educação v2",
                        industry="educação",
                        rules_metadata={"sector": "educação"},
                        is_active=True,
                    ),
                    Tenant(id=cls.tenant_a, name=f"Prompt 49 A {suffix}"),
                    Tenant(id=cls.tenant_b, name=f"Prompt 49 B {suffix}"),
                    User(id=cls.user_a, name="Líder A", email=f"p49-a-{suffix}@example.com"),
                    User(id=cls.user_b, name="Líder B", email=f"p49-b-{suffix}@example.com"),
                ]
            )
            db.session.flush()
            db.session.add_all(
                [
                    FrameworkDomain(
                        framework_id=cls.fw_b,
                        legacy_id_doma=1,
                        domain_key="ds",
                        name_doma="Estratégia Digital (ds)",
                    ),
                    FrameworkDomain(
                        framework_id=cls.fw_b,
                        domain_key="dg",
                        name_doma="Governança Digital (dg)",
                    ),
                    FrameworkDomain(
                        framework_id=cls.fw_b,
                        domain_key="bm",
                        name_doma="Modelo de Negócio Digital (bm)",
                    ),
                    FrameworkDomain(
                        framework_id=cls.fw_b,
                        legacy_id_doma=4,
                        domain_key="dc",
                        name_doma="Cultura de Dados (dc)",
                    ),
                    FrameworkDomain(
                        framework_id=cls.fw_b,
                        domain_key="ic",
                        name_doma="Cultura de Inovação (ic)",
                    ),
                    TenantUser(tenant_id=cls.tenant_a, user_id=cls.user_a, role=ROLE_LED),
                    TenantUser(tenant_id=cls.tenant_b, user_id=cls.user_b, role=ROLE_LED),
                    TenantFramework(
                        tenant_id=cls.tenant_a, framework_id=cls.fw_b, status="active"
                    ),
                    TenantFramework(
                        tenant_id=cls.tenant_b, framework_id=cls.fw_b, status="active"
                    ),
                ]
            )
            first = AssessmentSubmission(
                tenant_id=cls.tenant_a,
                user_id=cls.user_a,
                framework_id=cls.fw_a,
                status="completed",
                score_global=1.84,
                maturity_level_name="Inicial",
                pgen_fut=3.0,
                pgen_gap=1.16,
                created_at=cls.now - timedelta(days=200),
            )
            latest = AssessmentSubmission(
                tenant_id=cls.tenant_a,
                user_id=cls.user_a,
                framework_id=cls.fw_b,
                status="completed",
                score_global=2.78,
                maturity_level_name="Definido",
                pgen_fut=4.05,
                pgen_gap=1.27,
                pdom_pres={"1": 2.0, "dg": 4.0, "bm": 1.0, "4": 1.0, "ic": 2.0},
                pdom_fut={"1": 4.0, "dg": 4.0, "bm": 3.0, "4": 3.5, "ic": 2.4},
                created_at=cls.now - timedelta(days=10),
            )
            driver = OkrDriver(tenant_id=cls.tenant_a, name="Operação")
            db.session.add_all([first, latest, driver])
            db.session.flush()
            objective = OkrObjective(
                tenant_id=cls.tenant_a,
                driver_id=driver.id,
                description="Entregar o combinado",
            )
            db.session.add(objective)
            db.session.flush()
            kr_fresh = OkrKeyResult(
                tenant_id=cls.tenant_a,
                objective_id=objective.id,
                description="Aumentar o PPC",
                current_value=20,
                target_value=100,
                metric_unit="%",
            )
            kr_stale = OkrKeyResult(
                tenant_id=cls.tenant_a,
                objective_id=objective.id,
                description="Medir o retrabalho",
                current_value=10,
                target_value=40,
                metric_unit="%",
            )
            kr_over = OkrKeyResult(
                tenant_id=cls.tenant_a,
                objective_id=objective.id,
                description="Reduzir o prazo médio",
                current_value=80,
                target_value=50,
                metric_unit="dias",
            )
            plan = TdPlan(tenant_id=cls.tenant_a, is_active=True)
            site_north = OperationalSite(
                tenant_id=cls.tenant_a, name="Escola Centro", industry_type="Educacao"
            )
            site_south = OperationalSite(
                tenant_id=cls.tenant_a, name="Escola Norte", industry_type="Educacao"
            )
            db.session.add_all([kr_fresh, kr_stale, kr_over, plan, site_north, site_south])
            db.session.flush()
            turma_7a = GembaPoint(
                tenant_id=cls.tenant_a,
                operational_site_id=site_north.id,
                kind="turma",
                name="Turma 7A",
                external_key="7a",
            )
            turma_8b = GembaPoint(
                tenant_id=cls.tenant_a,
                operational_site_id=site_south.id,
                kind="turma",
                name="Turma 8B",
                external_key="8b",
            )
            db.session.add_all([turma_7a, turma_8b])
            db.session.flush()
            planned = TdSprint(
                tenant_id=cls.tenant_a,
                plan_id=plan.id,
                title="Formar o time de processos",
                paneldx_domain="Processos",
                origin_type=TdOriginType.BASELINE.value,
                kanban_stage=TdKanbanStage.PLANEJADA.value,
                linked_kr_id=kr_fresh.id,
            )
            stalled = TdSprint(
                tenant_id=cls.tenant_a,
                plan_id=plan.id,
                title="Cultura parada",
                paneldx_domain="Cultura",
                origin_type=TdOriginType.KAIZEN_EMERGENT.value,
                kanban_stage=TdKanbanStage.EXECUCAO.value,
            )
            done = TdSprint(
                tenant_id=cls.tenant_a,
                plan_id=plan.id,
                title="Dados já entregues",
                paneldx_domain="Dados",
                origin_type=TdOriginType.BASELINE.value,
                kanban_stage=TdKanbanStage.CONCLUIDA.value,
            )
            db.session.add_all([planned, stalled, done])
            db.session.flush()
            db.session.add_all(
                [
                    TdAtividade(
                        tenant_id=cls.tenant_a,
                        sprint_id=planned.id,
                        key_result_id=kr_fresh.id,
                        title="Mapear o fluxo",
                        status=TdAtividadeStatus.CONCLUIDA.value,
                    ),
                    TdAtividade(
                        tenant_id=cls.tenant_a,
                        sprint_id=planned.id,
                        key_result_id=kr_fresh.id,
                        title="Treinar o time",
                        status=TdAtividadeStatus.BACKLOG.value,
                    ),
                    KaizenTicket(
                        tenant_id=cls.tenant_a,
                        title="Causa sem decisão",
                        workflow_stage=STAGE_CINCO_PORQUES,
                        operational_site_id=site_north.id,
                        root_cause_analysis={
                            "why_5": "Não há padrão na turma",
                            "root_cause": "Não há padrão na turma",
                            "within_local_control": None,
                        },
                    ),
                    KaizenTicket(
                        tenant_id=cls.tenant_a,
                        title="Alerta recente",
                        workflow_stage=STAGE_ALERTA,
                        operational_site_id=site_south.id,
                        root_cause_analysis={},
                    ),
                ]
            )
            today = cls.now.date()
            monday = today - timedelta(days=today.weekday())
            db.session.add_all(
                [
                    WeeklyCommitment(
                        tenant_id=cls.tenant_a,
                        operational_site_id=site_north.id,
                        commitment_date=monday,
                        description="Aula de matemática",
                        is_completed=True,
                    ),
                    WeeklyCommitment(
                        tenant_id=cls.tenant_a,
                        operational_site_id=site_north.id,
                        commitment_date=monday + timedelta(days=1),
                        description="Aula de ciências",
                        is_completed=True,
                    ),
                    WeeklyCommitment(
                        tenant_id=cls.tenant_a,
                        operational_site_id=site_north.id,
                        commitment_date=monday - timedelta(days=6),
                        description="Aula de português",
                        is_completed=True,
                    ),
                    WeeklyCommitment(
                        tenant_id=cls.tenant_a,
                        operational_site_id=site_north.id,
                        commitment_date=monday - timedelta(days=5),
                        description="Aula de história",
                        is_completed=False,
                    ),
                    WeeklyCommitment(
                        tenant_id=cls.tenant_a,
                        operational_site_id=site_north.id,
                        commitment_date=monday - timedelta(days=4),
                        description="Aula ainda sem avaliação",
                        is_completed=None,
                    ),
                    WeeklyCommitment(
                        tenant_id=cls.tenant_a,
                        operational_site_id=site_north.id,
                        commitment_date=monday - timedelta(days=12),
                        description="Aula sem avaliação",
                        is_completed=None,
                    ),
                ]
            )
            for _ in range(3):
                db.session.add(
                    Restriction(
                        tenant_id=cls.tenant_a,
                        operational_site_id=site_north.id,
                        gemba_point_id=turma_7a.id,
                        category="interrompida",
                        title="Aula interrompida",
                        occurrence_date=today - timedelta(days=1),
                    )
                )
            db.session.add_all(
                [
                    Restriction(
                        tenant_id=cls.tenant_a,
                        operational_site_id=site_north.id,
                        gemba_point_id=turma_7a.id,
                        category="substituicao",
                        title="Aula em substituição",
                        occurrence_date=today - timedelta(days=2),
                    ),
                    Restriction(
                        tenant_id=cls.tenant_a,
                        operational_site_id=site_south.id,
                        gemba_point_id=turma_8b.id,
                        category="interrompida",
                        title="Aula interrompida na 8B",
                        occurrence_date=today,
                    ),
                ]
            )
            db.session.commit()
            db.session.execute(
                update(TdSprint)
                .where(TdSprint.id == planned.id)
                .values(updated_at=cls.now - timedelta(days=9))
            )
            db.session.execute(
                update(TdSprint)
                .where(TdSprint.id == stalled.id)
                .values(updated_at=cls.now - timedelta(days=20))
            )
            db.session.execute(
                update(OkrKeyResult)
                .where(OkrKeyResult.id == kr_stale.id)
                .values(updated_at=cls.now - timedelta(days=40))
            )
            db.session.commit()
            db.session.expire_all()
            cls.planned_title = planned.title
            cls.stale_title = kr_stale.description

    @classmethod
    def tearDownClass(cls):
        with cls.app.app_context():
            db.session.rollback()
            ids = cls.tenant_ids
            TdAtividade.query.filter(TdAtividade.tenant_id.in_(ids)).delete(
                synchronize_session=False
            )
            TdSprint.query.filter(TdSprint.tenant_id.in_(ids)).delete(synchronize_session=False)
            TdPlan.query.filter(TdPlan.tenant_id.in_(ids)).delete(synchronize_session=False)
            OkrKeyResult.query.filter(OkrKeyResult.tenant_id.in_(ids)).delete(
                synchronize_session=False
            )
            OkrObjective.query.filter(OkrObjective.tenant_id.in_(ids)).delete(
                synchronize_session=False
            )
            OkrDriver.query.filter(OkrDriver.tenant_id.in_(ids)).delete(synchronize_session=False)
            Restriction.query.filter(Restriction.tenant_id.in_(ids)).delete(
                synchronize_session=False
            )
            KaizenTicket.query.filter(KaizenTicket.tenant_id.in_(ids)).delete(
                synchronize_session=False
            )
            WeeklyCommitment.query.filter(WeeklyCommitment.tenant_id.in_(ids)).delete(
                synchronize_session=False
            )
            GembaPoint.query.filter(GembaPoint.tenant_id.in_(ids)).delete(synchronize_session=False)
            OperationalSite.query.filter(OperationalSite.tenant_id.in_(ids)).delete(
                synchronize_session=False
            )
            AssessmentSubmission.query.filter(AssessmentSubmission.tenant_id.in_(ids)).delete(
                synchronize_session=False
            )
            TenantFramework.query.filter(TenantFramework.tenant_id.in_(ids)).delete(
                synchronize_session=False
            )
            TenantUser.query.filter(TenantUser.tenant_id.in_(ids)).delete(synchronize_session=False)
            Tenant.query.filter(Tenant.id.in_(ids)).delete(synchronize_session=False)
            FrameworkDomain.query.filter(FrameworkDomain.framework_id.in_([cls.fw_a, cls.fw_b])).delete(
                synchronize_session=False
            )
            Framework.query.filter(Framework.id.in_([cls.fw_a, cls.fw_b])).delete(
                synchronize_session=False
            )
            User.query.filter(User.id.in_(cls.user_ids)).delete(synchronize_session=False)
            db.session.commit()

    def test_blocks_for_company_with_history(self):
        with self.app.app_context():
            cockpit = build_cockpit(self.tenant_a)

        maturity = cockpit["maturity"]
        self.assertEqual(maturity["score_global"], 2.78)
        self.assertEqual(maturity["maturity_level_name"], "Definido")
        self.assertEqual(maturity["pgen_fut"], 4.05)
        self.assertEqual(maturity["pgen_gap"], 1.27)
        self.assertEqual(maturity["framework_id"], self.fw_b)
        self.assertEqual(maturity["delta_prev"], 0.94)
        self.assertEqual(maturity["delta_first"], 0.94)
        self.assertEqual(len(maturity["history"]), 2)
        self.assertEqual(maturity["history"][0]["framework_id"], self.fw_a)
        self.assertEqual(maturity["history"][1]["framework_name"], "Prompt 49 Educação v2")
        self.assertEqual(maturity["history"][1]["framework_sector"], "educação")
        self.assertNotEqual(
            maturity["history"][0]["framework_id"], maturity["history"][1]["framework_id"]
        )

        types = [item["type"] for item in cockpit["decisions"]]
        self.assertEqual(
            types,
            [
                "kaizen_decidir",
                "sprint_sem_squad",
                "sprint_parada",
                "kr_desatualizado",
                "gap_descoberto",
                "gap_descoberto",
            ],
        )
        self.assertTrue(cockpit["decisions"][0]["href"].startswith("/kaizen?ticket="))
        self.assertEqual(cockpit["decisions"][1]["why"], "sem squad há 9 dias")
        self.assertEqual(cockpit["decisions"][2]["why"], "parada há 20 dias")
        self.assertIn("40", cockpit["decisions"][3]["why"])
        uncovered = [item["title"] for item in cockpit["decisions"] if item["type"] == "gap_descoberto"]
        self.assertEqual(uncovered, ["Dados", "Estratégia"])

        self.assertEqual([row["stage"] for row in cockpit["challenges"]], ["Em execução", "Planejado"])
        self.assertEqual([row["origin"] for row in cockpit["challenges"]], ["Gemba", "Diagnóstico"])
        planned = cockpit["challenges"][1]
        self.assertEqual(planned["activities_done"], 1)
        self.assertEqual(planned["activities_total"], 2)
        self.assertEqual(planned["kr"], "Aumentar o PPC")
        self.assertFalse(planned["has_squad"])
        self.assertEqual(cockpit["challenge_counts"], {"Diagnóstico": 1, "Gemba": 1, "total": 2})

        by_domain = {row["domain"]: row for row in cockpit["gap_coverage"]}
        self.assertEqual(by_domain["Estratégia"]["present"], 3.0)
        self.assertEqual(by_domain["Estratégia"]["ambition"], 4.0)
        self.assertEqual(by_domain["Estratégia"]["gap"], 1.0)
        self.assertTrue(by_domain["Estratégia"]["uncovered"])
        self.assertEqual(by_domain["Processos"]["gap"], 2.0)
        self.assertEqual(by_domain["Processos"]["active_challenges"], 1)
        self.assertFalse(by_domain["Processos"]["uncovered"])
        self.assertEqual(by_domain["Dados"]["gap"], 2.5)
        self.assertTrue(by_domain["Dados"]["uncovered"])
        self.assertEqual(
            by_domain["Estratégia"]["sources"],
            ["Estratégia Digital (ds)", "Governança Digital (dg)"],
        )
        self.assertEqual(by_domain["Dados"]["sources"], ["Cultura de Dados (dc)"])
        self.assertEqual(by_domain["Processos"]["sources"], ["Modelo de Negócio Digital (bm)"])
        self.assertEqual(by_domain["Cultura"]["sources"], ["Cultura de Inovação (ic)"])
        self.assertTrue(by_domain["Estratégia"]["has_diagnostic"])
        self.assertNotIn("Tecnologia", by_domain)
        self.assertNotIn("Clientes", by_domain)

        progresses = [row["progress_pct"] for row in cockpit["key_results"]]
        self.assertEqual(progresses, [20.0, 25.0, 100.0])
        stale = next(row for row in cockpit["key_results"] if row["description"] == "Medir o retrabalho")
        self.assertGreaterEqual(stale["days_since_update"], 40)
        fresh = cockpit["key_results"][0]
        self.assertEqual(fresh["challenges"][0]["title"], "Formar o time de processos")
        over = cockpit["key_results"][2]
        self.assertNotIn("is_reduction", over)
        self.assertEqual(set(over), {
            "description",
            "current_value",
            "target_value",
            "metric_unit",
            "progress_pct",
            "days_since_update",
            "challenges",
        })

        gemba = cockpit["gemba"]
        self.assertEqual(gemba["labels"]["site_label"], "Escola")
        self.assertEqual(gemba["labels"]["point_label"], "Turma")
        self.assertEqual(gemba["labels"]["point_label_plural"], "Turmas")
        self.assertEqual(gemba["labels"]["attention_label"], "Turmas")
        self.assertEqual(len(gemba["ppc_weekly"]), 8)
        self.assertEqual(gemba["ppc_weekly"][-1]["pct"], 100.0)
        self.assertEqual(gemba["ppc_weekly"][-2]["pct"], 50.0)
        self.assertIsNone(gemba["ppc_weekly"][-3]["pct"])
        self.assertGreaterEqual(gemba["kaizen_open_by_stage"]["Cinco_Porques"], 1)
        self.assertGreaterEqual(gemba["kaizen_open_by_stage"]["Alerta"], 1)
        self.assertEqual(gemba["hotspots"][0]["name"], "Turma 7A")
        self.assertEqual(gemba["hotspots"][0]["count"], 4)
        self.assertEqual(gemba["hotspots"][0]["category"], "Aula interrompida")

    def test_company_without_round_has_null_maturity(self):
        with self.app.app_context():
            cockpit = build_cockpit(self.tenant_b)
        self.assertIsNone(cockpit["maturity"])
        self.assertEqual(cockpit["decisions"], [])
        self.assertEqual(cockpit["challenges"], [])
        self.assertIsNone(cockpit["gemba"])

    def test_other_company_lead_does_not_see_the_data(self):
        own = self.client.get(
            "/api/client/cockpit",
            headers={"X-User-ID": str(self.user_a), "X-Tenant-ID": str(self.tenant_a)},
        )
        other = self.client.get(
            "/api/client/cockpit",
            headers={"X-User-ID": str(self.user_b), "X-Tenant-ID": str(self.tenant_b)},
        )
        self.assertEqual(own.status_code, 200)
        self.assertEqual(other.status_code, 200)
        own_body = own.get_json()["cockpit"]
        other_body = other.get_json()["cockpit"]
        self.assertEqual(own_body["decisions"][0]["title"], "Causa sem decisão")
        self.assertIsNone(other_body["maturity"])
        self.assertFalse(any(item["title"] == "Causa sem decisão" for item in other_body["decisions"]))
        leaked = self.client.get(
            "/api/client/cockpit",
            headers={"X-User-ID": str(self.user_b), "X-Tenant-ID": str(self.tenant_a)},
        )
        self.assertEqual(leaked.status_code, 403)


class EducationSeedContextTests(unittest.TestCase):
    def test_education_framework_gets_school_text_and_sector(self):
        from types import SimpleNamespace

        from app.services.dev_client_seed_service import (
            context_data_for_framework,
            sector_label_for_framework,
        )

        school = SimpleNamespace(
            id="educacao-v1",
            industry="educação",
            rules_metadata={"sector": "educação"},
        )
        self.assertEqual(sector_label_for_framework(school, None), "educação")
        context = context_data_for_framework(school)
        self.assertIn("Dado de desenvolvimento", context["dados_clientes"])
        self.assertIn("estudantes", context["dados_clientes"])
        self.assertNotIn("fibra", context["dados_mercado"])

        corporate = SimpleNamespace(
            id="construcao-civil-v1",
            industry="construção",
            rules_metadata={},
        )
        self.assertEqual(sector_label_for_framework(corporate, None), "construção")
        self.assertIn("fibra", context_data_for_framework(corporate)["dados_mercado"])
        self.assertEqual(sector_label_for_framework(school, "telecom"), "telecom")
