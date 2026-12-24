"""Trajetória: prioridade, título pelo valor e sugestão no Kaizen."""

from __future__ import annotations

import unittest
import uuid

from flask import g

from app import create_app
from app.core.rbac.constants import ROLE_LED
from app.database.models import Framework, Tenant, TenantFramework, TenantUser, User, db
from app.models.td_models import TdKanbanStage, TdOriginType, TdPlan, TdSprint
from app.models.okr_models import OkrDriver, OkrKeyResult, OkrObjective
from app.database.models import FrameworkBlock, FrameworkDomain
from app.services.desafios_service import (
    analyze_kaizen,
    board_for_tenant,
    challenge_detail,
    create_challenge,
    place_on_board,
)
from app.services.dexter_service import create_suggestion
from app.services.sector_glossary import contains_forbidden, glossary_for_framework
from app.services.td_framework_gap_service import annotate_priority, sort_urgency_pairs


class PriorityReasonTest(unittest.TestCase):
    def test_ordem_e_texto_saem_da_mesma_chamada(self):
        rows = [
            {"quadrante": "agir_agora", "urgencia": 3, "presente": 1, "score_futuro": 3, "score_presente": 1, "dimension_num": 2, "domain_name": "B"},
            {"quadrante": "agir_agora", "urgencia": 4.5, "presente": 2.5, "score_futuro": 4.5, "score_presente": 2.5, "dimension_num": 1, "domain_name": "A"},
            {"quadrante": "agir_agora", "urgencia": 3, "presente": 1, "score_futuro": 3, "score_presente": 1, "dimension_num": 1, "domain_name": "A"},
            {"quadrante": "fortalecer", "urgencia": 3.5, "presente": 3.2, "score_futuro": 3.5, "score_presente": 3.2, "dimension_num": 1, "domain_name": "C"},
        ]
        ordered = sort_urgency_pairs(rows)
        annotated = annotate_priority(rows, threshold=3)
        self.assertEqual([row["domain_name"] for row in annotated], [row["domain_name"] for row in ordered])
        self.assertEqual(annotated[0]["priority_rank"], 1)
        self.assertIn("a mais alta", annotated[0]["priority_reason"])
        self.assertIn("prática abaixo de 3", annotated[0]["priority_reason"])
        tied = next(row for row in annotated if row["priority_rank"] == 3)
        self.assertIn("Empata", tied["priority_reason"])
        self.assertIn("outra dimensão", tied["priority_reason"])
        self.assertEqual(annotated[0]["priority_reason"], annotate_priority(rows, threshold=3)[0]["priority_reason"])


class ValueTitleTest(unittest.TestCase):
    def test_titulo_com_tecnologia_e_recusado(self):
        framework = Framework(id="edu-title", name="Educação", industry="Educacao", is_active=True)
        terms = glossary_for_framework(framework)["forbidden_title_terms"]
        self.assertTrue(contains_forbidden("Portal de acolhimento", terms))
        self.assertFalse(contains_forbidden("Famílias acompanham a vida escolar sem ligar para a escola", terms))


class SuggestionKaizenTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = create_app()
        cls.suffix = uuid.uuid4().hex[:8]
        cls.tenant_id = uuid.uuid4()
        cls.user_id = uuid.uuid4()
        with cls.app.app_context():
            db.session.add_all(
                [
                    Tenant(id=cls.tenant_id, name=f"Escola {cls.suffix}"),
                    User(id=cls.user_id, name="Helena", email=f"p71-{cls.suffix}@example.com"),
                    Framework(id=f"p71-{cls.suffix}", name="P71", industry="Educacao", is_active=True),
                ]
            )
            db.session.flush()
            db.session.add_all(
                [
                    TenantUser(tenant_id=cls.tenant_id, user_id=cls.user_id, role=ROLE_LED),
                    TenantFramework(tenant_id=cls.tenant_id, framework_id=f"p71-{cls.suffix}", status="active"),
                    TdPlan(tenant_id=cls.tenant_id, survey_snapshot={}, is_active=True),
                ]
            )
            db.session.commit()

    def test_sugestao_da_conversa_vira_cartao_de_kaizen(self):
        with self.app.app_context():
            g.tenant_id = self.tenant_id
            g.user_id = self.user_id
            row = create_suggestion(self.tenant_id, self.user_id, "As famílias não acompanham a vida escolar")
            board = board_for_tenant()
            card = next(item for item in board["cards"] if item["id"] == str(row.id))
            self.assertEqual(card["column"], "kaizen")
            self.assertEqual(card["origin"], "Sugestão")
            self.assertIn("Helena", card["priority_reason"])

    def test_pagina_so_abre_execucao_em_fazendo(self):
        with self.app.app_context():
            g.tenant_id = self.tenant_id
            g.user_id = self.user_id
            plan = TdPlan.query.filter_by(tenant_id=self.tenant_id, is_active=True).one()
            planned = TdSprint(
                tenant_id=self.tenant_id,
                plan_id=plan.id,
                title="Famílias acompanham a vida escolar sem ligar",
                paneldx_domain="cap",
                origin_type=TdOriginType.GESTAO.value,
                kanban_stage=TdKanbanStage.PLANEJADA.value,
            )
            running = TdSprint(
                tenant_id=self.tenant_id,
                plan_id=plan.id,
                title="Professores preparam aulas na metade do tempo",
                paneldx_domain="cap",
                origin_type=TdOriginType.GESTAO.value,
                kanban_stage=TdKanbanStage.EXECUCAO.value,
            )
            db.session.add_all([planned, running])
            db.session.commit()
            self.assertFalse(challenge_detail(str(planned.id))["execution_open"])
            self.assertTrue(challenge_detail(str(running.id))["execution_open"])

    def test_nova_iniciativa_exige_bloco_e_recusa_tecnologia(self):
        with self.app.app_context():
            g.tenant_id = self.tenant_id
            g.user_id = self.user_id
            with self.assertRaises(ValueError):
                create_challenge({"title": "Portal de acolhimento"})
            with self.assertRaises(ValueError):
                create_challenge({"title": "Famílias acompanham a vida escolar sem ligar"})


class AnalysisAndSelectorTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = create_app()
        cls.suffix = uuid.uuid4().hex[:8]
        cls.tenant_id = uuid.uuid4()
        cls.user_id = uuid.uuid4()
        cls.framework_id = f"p71b-{cls.suffix}"
        with cls.app.app_context():
            db.session.add_all(
                [
                    Tenant(id=cls.tenant_id, name=f"Escola {cls.suffix}"),
                    User(id=cls.user_id, name="Helena", email=f"p71b-{cls.suffix}@example.com"),
                    Framework(id=cls.framework_id, name="P71b", industry="Educacao", is_active=True),
                ]
            )
            db.session.flush()
            db.session.add_all(
                [
                    TenantUser(tenant_id=cls.tenant_id, user_id=cls.user_id, role=ROLE_LED),
                    TenantFramework(tenant_id=cls.tenant_id, framework_id=cls.framework_id, status="active"),
                ]
            )
            domain = FrameworkDomain(framework_id=cls.framework_id, domain_key="cap", name_doma="Capacidade")
            db.session.add(domain)
            db.session.flush()
            block = FrameworkBlock(framework_id=cls.framework_id, domain_id=domain.id, name_bloc="Acolhida")
            db.session.add(block)
            db.session.flush()
            cls.block_id = block.id
            driver = OkrDriver(tenant_id=cls.tenant_id, name="Vida escolar")
            db.session.add(driver)
            db.session.flush()
            objective = OkrObjective(tenant_id=cls.tenant_id, driver_id=driver.id, description="Acompanhar")
            db.session.add(objective)
            db.session.flush()
            kr = OkrKeyResult(
                tenant_id=cls.tenant_id,
                objective_id=objective.id,
                description="Famílias acompanham",
                metric_key="familias",
                domain_key="cap",
                framework_block_id=block.id,
            )
            db.session.add(kr)
            db.session.flush()
            cls.kr_id = kr.id
            plan = TdPlan(tenant_id=cls.tenant_id, survey_snapshot={"limiar_urgencia": 3}, is_active=True)
            db.session.add(plan)
            db.session.flush()
            backlog = TdSprint(
                tenant_id=cls.tenant_id,
                plan_id=plan.id,
                title="A escola escolhe o que vem depois",
                paneldx_domain="cap",
                origin_type=TdOriginType.BASELINE.value,
                kanban_stage=TdKanbanStage.BACKLOG.value,
                framework_block_id=block.id,
                goals_payload={"priority_rank": 8, "priority_reason": "Nº 8 · Fortalecer: urgência 3 com prática 3.", "quadrante": "fortalecer"},
            )
            kaizen = TdSprint(
                tenant_id=cls.tenant_id,
                plan_id=plan.id,
                title="Entender por que as aulas param",
                paneldx_domain="gemba",
                origin_type=TdOriginType.KAIZEN_EMERGENT.value,
                kanban_stage=TdKanbanStage.KAIZEN_ENTRADA.value,
                linked_kr_id=kr.id,
            )
            db.session.add_all([backlog, kaizen])
            db.session.commit()
            cls.backlog_id = backlog.id
            cls.kaizen_id = kaizen.id

    def _open(self):
        g.tenant_id = self.tenant_id
        g.user_id = self.user_id

    def test_seletor_nao_muda_a_posicao(self):
        with self.app.app_context():
            self._open()
            place_on_board(str(self.backlog_id), True)
            sprint = db.session.get(TdSprint, self.backlog_id)
            self.assertEqual(sprint.kanban_stage, TdKanbanStage.PLANEJADA.value)
            self.assertEqual((sprint.goals_payload or {}).get("priority_rank"), 8)
            place_on_board(str(self.backlog_id), False)
            sprint = db.session.get(TdSprint, self.backlog_id)
            self.assertEqual(sprint.kanban_stage, TdKanbanStage.BACKLOG.value)
            self.assertEqual((sprint.goals_payload or {}).get("priority_rank"), 8)

    def test_analise_tem_tres_saidas(self):
        with self.app.app_context():
            self._open()
            analyze_kaizen(
                str(self.kaizen_id),
                {
                    "exit": "iniciativa",
                    "title": "As aulas seguem mesmo quando falta um professor",
                    "kr_id": str(self.kr_id),
                    "block_id": str(self.block_id),
                    "owner_name": "Helena",
                    "question": "Como poderíamos manter a aula quando falta alguém?",
                    "metric": "Aulas sem interrupção",
                },
            )
            sprint = db.session.get(TdSprint, self.kaizen_id)
            self.assertEqual(sprint.kanban_stage, TdKanbanStage.PLANEJADA.value)
            self.assertEqual(sprint.framework_block_id, self.block_id)

            padrao = TdSprint(
                tenant_id=self.tenant_id,
                plan_id=sprint.plan_id,
                title="Padronizar o aviso",
                paneldx_domain="gemba",
                origin_type=TdOriginType.KAIZEN_EMERGENT.value,
                kanban_stage=TdKanbanStage.KAIZEN_ENTRADA.value,
            )
            descarte = TdSprint(
                tenant_id=self.tenant_id,
                plan_id=sprint.plan_id,
                title="Caso pontual",
                paneldx_domain="gemba",
                origin_type=TdOriginType.KAIZEN_EMERGENT.value,
                kanban_stage=TdKanbanStage.KAIZEN_ENTRADA.value,
            )
            db.session.add_all([padrao, descarte])
            db.session.commit()
            analyze_kaizen(str(padrao.id), {"exit": "padrao", "pattern": "Aviso até as 7h"})
            analyze_kaizen(str(descarte.id), {"exit": "descartar", "reason": "Já resolvido"})
            self.assertEqual(db.session.get(TdSprint, padrao.id).kanban_stage, TdKanbanStage.CONCLUIDA.value)
            self.assertEqual((db.session.get(TdSprint, descarte.id).goals_payload or {}).get("discard_reason"), "Já resolvido")

