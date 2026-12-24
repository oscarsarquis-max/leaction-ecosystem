"""Quadro de Desafios: origem, coluna, transição e a causa da semana."""

from __future__ import annotations

import unittest
import uuid
from datetime import datetime, timedelta, timezone

from flask import g

from app import create_app
from app.core.rbac.constants import ROLE_LED
from app.database.models import Framework, FrameworkBlock, FrameworkDomain, Tenant, TenantFramework, TenantUser, User, db
from app.models.capacity_models import Professional, SprintSquad
from app.models.dexter_models import DexterSuggestion
from app.models.okr_models import OkrDriver, OkrKeyResult, OkrObjective
from app.models.operational_models import OperationalSite, WeeklyCommitment
from app.models.td_models import TdKanbanStage, TdOriginType, TdPlan, TdSprint
from app.services.desafios_service import assert_drag, board_for_tenant, discard_suggestion, move_challenge, start_challenge, transform_suggestion
from app.services.dexter_service import list_my_suggestions
from app.services.school_week_service import challenge_from_cause


class DesafiosBoardTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = create_app()
        cls.suffix = uuid.uuid4().hex[:8]
        cls.tenant_id = uuid.uuid4()
        cls.other_id = uuid.uuid4()
        cls.user_id = uuid.uuid4()
        cls.author_id = uuid.uuid4()
        cls.framework_id = f"p66-{cls.suffix}"
        cls.created: list[tuple[type, uuid.UUID]] = []
        with cls.app.app_context():
            db.session.add_all(
                [
                    Tenant(id=cls.tenant_id, name=f"Escola {cls.suffix}"),
                    Tenant(id=cls.other_id, name=f"Outra {cls.suffix}"),
                    User(id=cls.user_id, name="Helena Costa", email=f"p66-gestor-{cls.suffix}@example.com"),
                    User(id=cls.author_id, name="Marina Dias", email=f"p66-autora-{cls.suffix}@example.com"),
                    Framework(id=cls.framework_id, name="P66", industry="Educacao", is_active=True),
                ]
            )
            db.session.flush()
            db.session.add_all(
                [
                    TenantUser(tenant_id=cls.tenant_id, user_id=cls.user_id, role=ROLE_LED),
                    TenantFramework(tenant_id=cls.tenant_id, framework_id=cls.framework_id, status="active"),
                    OperationalSite(
                        id=uuid.uuid4(),
                        tenant_id=cls.tenant_id,
                        name="Colégio Horizonte",
                        industry_type="Educacao",
                    ),
                ]
            )
            domain = FrameworkDomain(framework_id=cls.framework_id, domain_key="cap", name_doma="Capacidade")
            db.session.add(domain)
            db.session.flush()
            block = FrameworkBlock(
                framework_id=cls.framework_id,
                domain_id=domain.id,
                name_bloc="AAA Primeiro",
            )
            db.session.add(block)
            db.session.flush()
            cls.block_id = block.id
            driver = OkrDriver(tenant_id=cls.tenant_id, name="Aula inteira")
            db.session.add(driver)
            db.session.flush()
            objective = OkrObjective(tenant_id=cls.tenant_id, driver_id=driver.id, description="Aula sem corte")
            db.session.add(objective)
            db.session.flush()
            kr = OkrKeyResult(
                tenant_id=cls.tenant_id,
                objective_id=objective.id,
                description="Aulas sem interrupção",
                metric_key="aulas_sem_interrupcao_pct",
                domain_key="cap",
            )
            db.session.add(kr)
            db.session.flush()
            cls.kr_id = kr.id
            cls.site_id = OperationalSite.query.filter_by(tenant_id=cls.tenant_id).one().id
            plan = TdPlan(tenant_id=cls.tenant_id, survey_snapshot={}, is_active=True)
            other_plan = TdPlan(tenant_id=cls.other_id, survey_snapshot={}, is_active=True)
            db.session.add_all([plan, other_plan])
            db.session.flush()
            now = datetime.now(timezone.utc)
            rows = [
                TdSprint(
                    tenant_id=cls.tenant_id,
                    plan_id=plan.id,
                    title="Ainda no roadmap",
                    paneldx_domain="cap",
                    origin_type=TdOriginType.BASELINE.value,
                    kanban_stage=TdKanbanStage.BACKLOG.value,
                ),
                TdSprint(
                    tenant_id=cls.tenant_id,
                    plan_id=plan.id,
                    title="Esperando squad",
                    paneldx_domain="cap",
                    origin_type=TdOriginType.BASELINE.value,
                    kanban_stage=TdKanbanStage.PLANEJADA.value,
                    created_at=now - timedelta(days=9, hours=2),
                ),
                TdSprint(
                    tenant_id=cls.tenant_id,
                    plan_id=plan.id,
                    title="Aula no gemba",
                    paneldx_domain="gemba",
                    origin_type=TdOriginType.KAIZEN_EMERGENT.value,
                    kanban_stage=TdKanbanStage.EXECUCAO.value,
                    linked_kr_id=kr.id,
                ),
                TdSprint(
                    tenant_id=cls.tenant_id,
                    plan_id=plan.id,
                    title="Fechado no mês",
                    paneldx_domain="cap",
                    origin_type=TdOriginType.BASELINE.value,
                    kanban_stage=TdKanbanStage.CONCLUIDA.value,
                    updated_at=now,
                ),
                TdSprint(
                    tenant_id=cls.other_id,
                    plan_id=other_plan.id,
                    title="Desafio da outra escola",
                    paneldx_domain="cap",
                    origin_type=TdOriginType.BASELINE.value,
                    kanban_stage=TdKanbanStage.PLANEJADA.value,
                ),
            ]
            db.session.add_all(rows)
            db.session.flush()
            cls.planned_id = rows[1].id
            cls.running_id = rows[2].id
            suggestion = DexterSuggestion(
                tenant_id=cls.tenant_id,
                user_id=cls.author_id,
                text="Quero um recreio mais calmo",
                status="nova",
            )
            db.session.add(suggestion)
            db.session.flush()
            cls.suggestion_id = suggestion.id
            db.session.add(
                WeeklyCommitment(
                    tenant_id=cls.tenant_id,
                    operational_site_id=cls.site_id,
                    commitment_date=datetime.now(timezone.utc).date(),
                    description="Aula da manhã",
                    sequence=1,
                    is_completed=False,
                    non_completion_cause="Aula interrompida",
                )
            )
            db.session.commit()

    def _open(self):
        context = self.app.app_context()
        context.push()
        g.tenant_id = self.tenant_id
        g.user_id = self.user_id
        return context

    def test_origem_coluna_indicadores_e_isolamento(self):
        context = self._open()
        try:
            board = board_for_tenant()
            by_title = {card["title"]: card for card in board["cards"]}
            self.assertNotIn("Ainda no roadmap", by_title)
            self.assertEqual(by_title["Esperando squad"]["column"], "fazer")
            self.assertEqual(by_title["Esperando squad"]["origin"], "Diagnóstico")
            self.assertEqual(by_title["Aula no gemba"]["column"], "fazendo")
            self.assertEqual(by_title["Aula no gemba"]["origin"], "Gemba")
            self.assertEqual(by_title["Fechado no mês"]["column"], "feito")
            self.assertEqual(by_title["Quero um recreio mais calmo"]["column"], "kaizen")
            self.assertEqual(by_title["Quero um recreio mais calmo"]["origin"], "Sugestão")
            self.assertNotIn("Desafio da outra escola", by_title)
            self.assertGreaterEqual(board["backlog_count"], 1)
            self.assertTrue(any(item["title"] == "Ainda no roadmap" for item in board["backlog"]))
            planned = [card for card in board["cards"] if card["column"] == "fazer"]
            running = [card for card in board["cards"] if card["column"] == "fazendo"]
            self.assertEqual(board["indicators"]["execution"]["value"], len(running))
            self.assertIn("Gemba", board["indicators"]["execution"]["hint"])
            self.assertEqual(board["indicators"]["planned"]["value"], len(planned))
            self.assertIn("sem quem conduza, há 9 dias", board["indicators"]["planned"]["hint"])
            self.assertEqual(by_title["Esperando squad"]["owner"], "Sem dono")
            self.assertGreaterEqual(board["indicators"]["suggestions_week"]["value"], 1)
            self.assertGreaterEqual(board["indicators"]["concluded_month"]["value"], 1)
            self.assertGreaterEqual(board["indicators"]["missing_kr"]["value"], 1)
            other = board_for_tenant(self.other_id)
            self.assertEqual([card["title"] for card in other["cards"]], ["Desafio da outra escola"])
        finally:
            context.pop()

    def test_transicoes_e_comecar_sem_squad(self):
        with self.assertRaises(ValueError) as forbidden:
            assert_drag("suggestion", "kaizen", "fazendo")
        self.assertIn("kaizen", str(forbidden.exception).lower())
        context = self._open()
        try:
            with self.assertRaises(ValueError) as jump:
                move_challenge(str(self.planned_id), "feito", confirm=True)
            self.assertIn("não é permitida", str(jump.exception).lower())
            with self.assertRaises(ValueError) as squad:
                start_challenge(str(self.planned_id))
            self.assertIn("SprintSquad", str(squad.exception))
            running = db.session.get(TdSprint, self.running_id)
            with self.assertRaises(ValueError) as back:
                move_challenge(str(running.id), "fazer", confirm=False)
            self.assertIn("Confirme", str(back.exception))
            po = Professional(tenant_id=self.tenant_id, name="Helena Costa", role="PO", email=f"po-{self.suffix}@example.com")
            sm = Professional(tenant_id=self.tenant_id, name="Caio Lima", role="Scrum_Master", email=f"sm-{self.suffix}@example.com")
            db.session.add_all([po, sm])
            db.session.flush()
            db.session.add(SprintSquad(tenant_id=self.tenant_id, sprint_id=self.planned_id, po_id=po.id, sm_id=sm.id))
            db.session.commit()
            started = start_challenge(str(self.planned_id))
            self.assertEqual(started["sprint"]["kanban_stage"], TdKanbanStage.EXECUCAO.value)
        finally:
            context.pop()

    def test_transformar_e_descartar_sugestao(self):
        context = self._open()
        try:
            with self.assertRaises(ValueError):
                discard_suggestion(str(self.suggestion_id), {"reason": "  "})
            extra = DexterSuggestion(
                tenant_id=self.tenant_id,
                user_id=self.author_id,
                text="Outra ideia da equipe",
                status="nova",
            )
            db.session.add(extra)
            db.session.commit()
            discarded = discard_suggestion(str(extra.id), {"reason": "Já está no plano"})
            self.assertEqual(discarded["suggestion"]["status"], "descartada")
            mine = list_my_suggestions(self.tenant_id, self.author_id)
            seen = next(item for item in mine if item["id"] == str(extra.id))
            self.assertEqual(seen["status"], "descartada")
            self.assertEqual(seen["discard_reason"], "Já está no plano")
            with self.assertRaises(ValueError):
                transform_suggestion(str(self.suggestion_id), {"title": "Recreio mais calmo", "kr_id": str(self.kr_id), "owner_name": "Marina Dias"})
            turned = transform_suggestion(
                str(self.suggestion_id),
                {
                    "title": "O recreio fica mais calmo para quem brinca",
                    "kr_id": str(self.kr_id),
                    "owner_name": "Marina Dias",
                    "block_id": str(self.block_id),
                },
            )
            self.assertEqual(turned["suggestion"]["status"], "transformada")
            sprint = db.session.get(TdSprint, uuid.UUID(turned["sprint"]["id"]))
            self.assertEqual(sprint.kanban_stage, TdKanbanStage.PLANEJADA.value)
            self.assertEqual(sprint.origin_type, TdOriginType.SUGESTAO.value)
            self.assertEqual(sprint.origin_ref_id, self.suggestion_id)
            self.assertEqual(sprint.framework_block_id, self.block_id)
        finally:
            context.pop()

    def test_causa_da_semana_entra_no_quadro(self):
        context = self._open()
        try:
            payload = challenge_from_cause(self.tenant_id, "Aula interrompida")
            sprint = db.session.get(TdSprint, uuid.UUID(payload["sprint"]["id"]))
            self.assertEqual(sprint.origin_type, TdOriginType.KAIZEN_EMERGENT.value)
            self.assertEqual(sprint.kanban_stage, TdKanbanStage.KAIZEN_ENTRADA.value)
            self.assertIsNone(sprint.framework_block_id)
            self.assertEqual(sprint.linked_kr_id, self.kr_id)
            self.assertNotIn("Reduzir:", sprint.title)
            self.assertIn("1 aula interrompida nos últimos", sprint.description)
            self.assertNotIn("registro", sprint.description)
            card = next(item for item in board_for_tenant()["cards"] if item["id"] == str(sprint.id))
            self.assertEqual(card["column"], "kaizen")
            self.assertEqual(card["origin"], "Gemba")
            self.assertEqual(card["flag"], "Subiu do Gemba")
            self.assertEqual(card["kr"], "Aulas sem interrupção")
            self.assertNotIn("cap ·", card["kr"])
        finally:
            context.pop()


if __name__ == "__main__":
    unittest.main()
