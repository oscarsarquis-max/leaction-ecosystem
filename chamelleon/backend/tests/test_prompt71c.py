"""Proposta pelo valor: conferidor e caminho sem boa proposta."""

from __future__ import annotations

import json
import unittest
import uuid
from unittest.mock import patch

from flask import g

from app import create_app
from app.core.rbac.constants import ROLE_LED
from app.database.models import Framework as FrameworkModel
from app.database.models import Tenant, TenantFramework, TenantUser, User, db
from app.models.td_models import TdKanbanStage, TdOriginType, TdPlan, TdSprint
from app.services.desafios_service import propose_value_copy
from app.services.sector_glossary import glossary_for_framework
from app.services.value_proposal import check_value_proposal, write_value_proposal


class Framework:
    industry = "Educacao"
    rules_metadata = {}


GLOSSARY = glossary_for_framework(Framework())

GOOD = {
    "title": "Famílias acompanham a recuperação das turmas sem ligar para a escola",
    "question": "Como poderíamos fazer as famílias da escola acompanharem a recuperação das turmas?",
    "metric": "70% das turmas com a recuperação começando em até 7 dias, até março",
}


class ValueProposalCheckerTests(unittest.TestCase):
    def test_proposta_boa_passa(self):
        self.assertEqual(check_value_proposal(GOOD, GLOSSARY, block_name="Validação de Problemas"), [])

    def test_metrica_de_maturidade_falha(self):
        bad = dict(GOOD, metric="Maturidade de Visão Compartilhada na rodada de diagnóstico")
        reasons = check_value_proposal(bad, GLOSSARY)
        self.assertTrue(any("maturidade" in item for item in reasons))

    def test_pergunta_composta_falha(self):
        bad = dict(
            GOOD,
            question="Como poderíamos fazer as famílias acompanharem a vida escolar e os professores registrarem o combinado?",
        )
        reasons = check_value_proposal(bad, GLOSSARY)
        self.assertTrue(any("dois objetivos" in item for item in reasons))

    def test_termo_de_tecnologia_falha(self):
        bad = dict(GOOD, title="Portal para as famílias acompanharem a escola")
        reasons = check_value_proposal(bad, GLOSSARY)
        self.assertTrue(any("tecnologia" in item for item in reasons))

    def test_pergunta_sem_como_poderiamos_falha(self):
        bad = dict(GOOD, question="As famílias conseguem acompanhar a recuperação das turmas?")
        reasons = check_value_proposal(bad, GLOSSARY)
        self.assertTrue(any("Como poderíamos" in item for item in reasons))

    def test_pergunta_que_ja_propoe_solucao_falha(self):
        bad = dict(GOOD, question="Como poderíamos criar um aplicativo para as famílias da escola?")
        reasons = check_value_proposal(bad, GLOSSARY)
        self.assertTrue(any("solução" in item for item in reasons))

    def test_pergunta_com_dois_verbos_no_subjuntivo_falha(self):
        bad = dict(
            GOOD,
            question="Como poderíamos garantir que a escola identifique e valide os problemas reais de aprendizagem?",
        )
        reasons = check_value_proposal(bad, GLOSSARY)
        self.assertTrue(any("dois objetivos" in item for item in reasons))

    def test_modelo_antigo_falha(self):
        old = {
            "title": "A equipe avança em Validação de Problemas e o resultado aparece no dia a dia",
            "question": "Como poderíamos fazer Validação de Problemas criar valor para quem a organização atende?",
            "metric": "Maturidade de Visão Compartilhada na rodada de diagnóstico",
        }
        self.assertTrue(check_value_proposal(old, GLOSSARY, block_name="Validação de Problemas"))


class NoGoodProposalTests(unittest.TestCase):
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
                    User(id=cls.user_id, name="Helena", email=f"p71c-{cls.suffix}@example.com"),
                    FrameworkModel(id=f"p71c-{cls.suffix}", name="P71c", industry="Educacao", is_active=True),
                ]
            )
            db.session.flush()
            db.session.add_all(
                [
                    TenantUser(tenant_id=cls.tenant_id, user_id=cls.user_id, role=ROLE_LED),
                    TenantFramework(tenant_id=cls.tenant_id, framework_id=f"p71c-{cls.suffix}", status="active"),
                ]
            )
            plan = TdPlan(tenant_id=cls.tenant_id, survey_snapshot={}, is_active=True)
            db.session.add(plan)
            db.session.flush()
            sprint = TdSprint(
                tenant_id=cls.tenant_id,
                plan_id=plan.id,
                title="Validação de Problemas",
                paneldx_domain="bm",
                origin_type=TdOriginType.BASELINE.value,
                kanban_stage=TdKanbanStage.EXECUCAO.value,
                goals_payload={
                    "dimension_name": "Visão Compartilhada",
                    "domain_name": "Métricas Digitais",
                    "name_bloc": "Validação de Problemas",
                    "score_presente": 2.28,
                    "score_futuro": 4.5,
                },
            )
            db.session.add(sprint)
            db.session.commit()
            cls.sprint_id = sprint.id

    def test_duas_falhas_nao_mostram_modelo(self):
        bad = json.dumps(
            {
                "title": "A equipe avança em Validação de Problemas e o resultado aparece no dia a dia",
                "question": "Como poderíamos fazer Validação de Problemas criar valor para quem a organização atende?",
                "metric": "Maturidade de Visão Compartilhada na rodada de diagnóstico",
            },
            ensure_ascii=False,
        )
        calls = {"n": 0}

        def fake_invoke(prompt, max_tokens=500, temperature=0.3):
            calls["n"] += 1
            return bad

        with self.app.app_context():
            g.tenant_id = self.tenant_id
            g.user_id = self.user_id
            result = propose_value_copy(str(self.sprint_id), invoke=fake_invoke)
            self.assertTrue(result["unavailable"])
            self.assertIsNone(result["proposal"])
            self.assertEqual(calls["n"], 2)
            stored = db.session.get(TdSprint, self.sprint_id)
            self.assertEqual((stored.goals_payload or {}).get("proposal_status"), "unavailable")
            self.assertFalse((stored.goals_payload or {}).get("proposed_title"))

    def test_retry_grava_quando_a_segunda_passa(self):
        answers = [
            json.dumps({"title": "Portal da escola", "question": "Como melhorar?", "metric": "nota"}, ensure_ascii=False),
            json.dumps(GOOD, ensure_ascii=False),
        ]

        def fake_invoke(prompt, max_tokens=500, temperature=0.3):
            return answers.pop(0)

        with self.app.app_context():
            g.tenant_id = self.tenant_id
            g.user_id = self.user_id
            sprint = db.session.get(TdSprint, self.sprint_id)
            goals = dict(sprint.goals_payload or {})
            goals.pop("proposal_status", None)
            sprint.goals_payload = goals
            db.session.commit()
            result = propose_value_copy(str(self.sprint_id), again=True, invoke=fake_invoke)
            self.assertFalse(result["unavailable"])
            self.assertEqual(result["proposal"]["title"], GOOD["title"])

    def test_write_tenta_uma_vez_com_o_motivo(self):
        prompts = []

        def fake_invoke(prompt, max_tokens=500, temperature=0.3):
            prompts.append(prompt)
            return json.dumps({"title": "x", "question": "y", "metric": "z"})

        result = write_value_proposal({"glossary": GLOSSARY, "block": "Validação"}, fake_invoke)
        self.assertFalse(result["ok"])
        self.assertEqual(len(prompts), 2)
        self.assertIn("A tentativa anterior falhou", prompts[1])
