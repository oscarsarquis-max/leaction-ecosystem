"""Registro de uso dos agentes e a visão do sysadmin."""

from __future__ import annotations

import json
import unittest
import uuid
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import patch

from flask import g

from app import create_app
from app.agents.runtime import mark_fallback, record_outcome, run_agent
from app.core.rbac.constants import ROLE_LED, ROLE_SYSADMIN
from app.database.models import Tenant, TenantUser, User, db
from app.infrastructure.ai_client import invoke_claude
from app.models.agent_models import AgentInvocation
from app.models.td_models import TdPlan, TdSprint
from app.services.assessment_conversation_service import AssessmentConversationService
from app.services.diagnostic_report_service import _generate_structured_action_plan
from app.services.td_genesis_service import TdGenesisService
from app.services.td_modulador_service import TdModuladorService


def _body(payload: dict) -> SimpleNamespace:
    return SimpleNamespace(read=lambda: json.dumps(payload).encode())


def _client(text: str, *, error: Exception | None = None, input_tokens: int = 11, output_tokens: int = 7):
    payload = {
        "content": [{"text": text}],
        "usage": {"input_tokens": input_tokens, "output_tokens": output_tokens},
    }

    class Client:
        def invoke_model(self, **kwargs):
            if error:
                raise error
            return {"body": _body(payload)}

    return Client()


class AgentInvocationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = create_app()
        cls.client = cls.app.test_client()
        with cls.app.app_context():
            membership = (
                TenantUser.query.filter_by(role=ROLE_SYSADMIN)
                .join(User, TenantUser.user_id == User.id)
                .filter(User.email == "sysadmin@leaction.com.br")
                .first()
            )
            if membership is None:
                raise RuntimeError("Sysadmin local não encontrado.")
            cls.sysadmin_id = str(membership.user_id)
            lead = TenantUser.query.filter_by(role=ROLE_LED).first()
            if lead is None:
                raise RuntimeError("Nenhum líder no banco local.")
            cls.lead_id = str(lead.user_id)

    def setUp(self):
        self.invocation_ids: list[uuid.UUID] = []
        self.tenant_ids: list[uuid.UUID] = []
        self.user_ids: list[uuid.UUID] = []
        self.plan_ids: list[uuid.UUID] = []

    def tearDown(self):
        with self.app.app_context():
            if self.invocation_ids:
                AgentInvocation.query.filter(AgentInvocation.id.in_(self.invocation_ids)).delete(
                    synchronize_session=False
                )
            if self.plan_ids:
                TdSprint.query.filter(TdSprint.plan_id.in_(self.plan_ids)).delete(synchronize_session=False)
                TdPlan.query.filter(TdPlan.id.in_(self.plan_ids)).delete(synchronize_session=False)
            if self.tenant_ids:
                AgentInvocation.query.filter(AgentInvocation.tenant_id.in_(self.tenant_ids)).delete(
                    synchronize_session=False
                )
                TdSprint.query.filter(TdSprint.tenant_id.in_(self.tenant_ids)).delete(synchronize_session=False)
                TdPlan.query.filter(TdPlan.tenant_id.in_(self.tenant_ids)).delete(synchronize_session=False)
                Tenant.query.filter(Tenant.id.in_(self.tenant_ids)).delete(synchronize_session=False)
            if self.user_ids:
                AgentInvocation.query.filter(AgentInvocation.user_id.in_(self.user_ids)).delete(
                    synchronize_session=False
                )
                User.query.filter(User.id.in_(self.user_ids)).delete(synchronize_session=False)
            db.session.commit()

    def _track(self, capability: str) -> AgentInvocation:
        db.session.rollback()
        row = (
            AgentInvocation.query.filter_by(capability=capability)
            .order_by(AgentInvocation.created_at.desc())
            .first()
        )
        self.assertIsNotNone(row)
        self.invocation_ids.append(row.id)
        return row

    def test_run_agent_records_ok_with_tokens_and_latency(self):
        with self.app.app_context():
            with patch(
                "app.infrastructure.ai_client.get_bedrock_client",
                return_value=_client("resposta pronta", input_tokens=20, output_tokens=4),
            ):
                text = run_agent("estrategico", "teste_ok", prompt="oi")
            self.assertEqual(text, "resposta pronta")
            row = self._track("teste_ok")
            self.assertEqual(row.status, "ok")
            self.assertEqual(row.agent_key, "estrategico")
            self.assertEqual(row.input_tokens, 20)
            self.assertEqual(row.output_tokens, 4)
            self.assertIsNotNone(row.latency_ms)
            self.assertGreaterEqual(row.latency_ms, 0)
            self.assertTrue(row.model_id)

    def test_bedrock_error_is_recorded_and_reraised(self):
        with self.app.app_context():
            with patch(
                "app.infrastructure.ai_client.get_bedrock_client",
                return_value=_client("", error=RuntimeError("sem rede")),
            ):
                with self.assertRaises(RuntimeError):
                    run_agent("tatico", "teste_erro", prompt="oi")
            row = self._track("teste_erro")
            self.assertEqual(row.status, "erro")
            self.assertEqual(row.agent_key, "tatico")

    def test_mark_fallback_and_record_outcome(self):
        with self.app.app_context():
            with patch(
                "app.infrastructure.ai_client.get_bedrock_client",
                return_value=_client("texto"),
            ):
                run_agent("estrategico", "teste_marca", prompt="oi")
            mark_fallback()
            record_outcome(None, "plano-47")
            row = self._track("teste_marca")
            self.assertEqual(row.status, "fallback")
            self.assertEqual(row.outcome_ref, "plano-47")

    def test_registry_failure_does_not_break_the_call(self):
        with self.app.app_context():
            with patch(
                "app.infrastructure.ai_client.get_bedrock_client",
                return_value=_client("segue"),
            ), patch("app.agents.runtime.Session", side_effect=RuntimeError("banco fora")):
                text = run_agent("estrategico", "teste_cego", prompt="oi")
            self.assertEqual(text, "segue")
            db.session.rollback()
            self.assertIsNone(AgentInvocation.query.filter_by(capability="teste_cego").first())

    def test_services_record_the_right_agent(self):
        report = {
            "relatorio_inteligencia": {"sintese_executiva": "Síntese."},
            "roadmap_estrategico": [],
            "plano_tatico": [],
            "markdown_executivo": "# Diagnóstico",
        }
        verdict = {
            "status": "Aprovado",
            "nota": 90,
            "feedback": "Critérios comprovados na evidência.",
            "pontos_fortes": [],
            "pendencias": [],
        }
        with self.app.app_context():
            item = SimpleNamespace(
                id=uuid.uuid4(),
                question_text="Como o time acompanha o indicador?",
                item_metadata={},
                rubric_grades=None,
                options=[],
            )
            with patch(
                "app.infrastructure.ai_client.get_bedrock_client",
                return_value=_client(json.dumps({"reply": "Vamos olhar o indicador.", "proposals": []})),
            ):
                turn = AssessmentConversationService()._converse(
                    message="O indicador está no mural.",
                    history=[],
                    theme_items=[item],
                    pending=[item],
                    coverage={"answered": 0, "total": 1},
                )
            self.assertIn("indicador", turn["reply"])
            self.assertEqual(turn["proposals"], [])
            conversation = self._track("conversa_avaliacao")
            self.assertEqual(conversation.agent_key, "estrategico")
            self.assertEqual(conversation.status, "ok")

            with patch(
                "app.infrastructure.ai_client.get_bedrock_client",
                return_value=_client("", error=RuntimeError("bedrock")),
            ):
                fallback = AssessmentConversationService()._converse(
                    message="de novo",
                    history=[],
                    theme_items=[item],
                    pending=[item],
                    coverage={"answered": 0, "total": 1},
                )
            self.assertTrue(fallback["reply"])
            self.assertEqual(fallback["proposals"], [])
            failed = self._track("conversa_avaliacao")
            self.assertEqual(failed.status, "fallback")
            self.assertNotEqual(failed.id, conversation.id)

            submission_id = str(uuid.uuid4())
            with patch(
                "app.infrastructure.ai_client.get_bedrock_client",
                return_value=_client(json.dumps(report)),
            ):
                _generate_structured_action_plan(
                    "fw",
                    "educacao",
                    "Inicial",
                    {"general": {}, "sector": {}},
                    [],
                    [],
                    submission_id=submission_id,
                )
            diagnostic = self._track("relatorio")
            self.assertEqual(diagnostic.agent_key, "estrategico")
            self.assertEqual(diagnostic.status, "ok")
            self.assertEqual(diagnostic.outcome_ref, submission_id)

            tenant = Tenant(
                name="P47 Gênese",
                context_data={
                    "dados_mercado": "Mercado local estável com clientes recorrentes e pouca oferta digital.",
                    "dados_clientes": "Clientes pedem prazo curto e acompanhamento visível do pedido na obra.",
                    "clima_organizacional": "O time executa no ritmo do dia e evita ferramenta que não ajude a entrega.",
                },
            )
            db.session.add(tenant)
            db.session.commit()
            self.tenant_ids.append(tenant.id)
            plan = SimpleNamespace(id=uuid.uuid4(), sprints=[], to_dict=lambda **kwargs: {"id": "plano"})
            service = TdGenesisService()
            with self.app.test_request_context():
                g.tenant_id = tenant.id
                g.user_id = uuid.UUID(self.sysadmin_id)
                with patch(
                    "app.infrastructure.ai_client.get_bedrock_client",
                    return_value=_client('{"sprints": []}'),
                ), patch.object(service, "_latest_completed_submission", return_value=object()), patch.object(
                    service, "_build_survey_snapshot", return_value={"priority_domains": []}
                ), patch(
                    "app.services.td_genesis_service.build_block_candidates", return_value=[]
                ), patch.object(
                    service, "_collect_gemba_impediments", return_value=[]
                ), patch.object(
                    service, "_build_prompt", return_value="prompt"
                ), patch.object(
                    service, "_fallback_sprints", return_value=[]
                ), patch.object(
                    service, "_materialize_plan", return_value=plan
                ):
                    service.generate_plan()
            genesis = self._track("genese")
            self.assertEqual(genesis.agent_key, "estrategico")
            self.assertEqual(genesis.status, "fallback")
            self.assertEqual(genesis.outcome_ref, str(plan.id))

            td_plan = TdPlan(tenant_id=tenant.id, survey_snapshot={}, is_active=True)
            db.session.add(td_plan)
            db.session.flush()
            sprint = TdSprint(
                tenant_id=tenant.id,
                plan_id=td_plan.id,
                title="Sprint P47",
                description="Entregar o relatório interno.",
                paneldx_domain="Processos",
                goals_payload={},
            )
            db.session.add(sprint)
            db.session.commit()
            self.plan_ids.append(td_plan.id)
            with self.app.test_request_context():
                g.tenant_id = tenant.id
                with patch(
                    "app.infrastructure.ai_client.get_bedrock_client",
                    return_value=_client(json.dumps(verdict)),
                ):
                    audited = TdModuladorService().evaluate(
                        str(sprint.id),
                        "Relatório interno arquivado na pasta da obra, com o checklist assinado.",
                    )
            self.assertTrue(audited["sprint_concluida"])
            modulador = self._track("modulador")
            self.assertEqual(modulador.agent_key, "tatico")
            self.assertEqual(modulador.status, "ok")
            self.assertEqual(modulador.outcome_ref, str(sprint.id))

    def test_usage_counts_distinct_companies_and_users(self):
        with self.app.app_context():
            now = datetime.now(timezone.utc)
            user_a = User(name="P47 Usuária A", email=f"p47-a-{uuid.uuid4().hex[:8]}@example.com")
            user_b = User(name="P47 Usuário B", email=f"p47-b-{uuid.uuid4().hex[:8]}@example.com")
            tenant_a = Tenant(name="P47 Alfa", has_active_project=True)
            tenant_b = Tenant(name="P47 Beta", has_active_project=False)
            db.session.add_all([user_a, user_b, tenant_a, tenant_b])
            db.session.flush()
            self.user_ids.extend([user_a.id, user_b.id])
            self.tenant_ids.extend([tenant_a.id, tenant_b.id])
            rows = [
                AgentInvocation(
                    agent_key="estrategico",
                    capability="relatorio",
                    tenant_id=tenant_a.id,
                    user_id=user_a.id,
                    status="ok",
                    created_at=now - timedelta(days=2),
                    input_tokens=10,
                    output_tokens=5,
                    latency_ms=100,
                ),
                AgentInvocation(
                    agent_key="estrategico",
                    capability="genese",
                    tenant_id=tenant_a.id,
                    user_id=user_b.id,
                    status="ok",
                    created_at=now - timedelta(days=20),
                    input_tokens=8,
                    output_tokens=3,
                ),
                AgentInvocation(
                    agent_key="estrategico",
                    capability="conversa_avaliacao",
                    tenant_id=tenant_a.id,
                    user_id=user_a.id,
                    status="ok",
                    created_at=now - timedelta(days=40),
                ),
                AgentInvocation(
                    agent_key="tatico",
                    capability="modulador",
                    tenant_id=tenant_b.id,
                    user_id=user_a.id,
                    status="ok",
                    created_at=now - timedelta(days=1),
                ),
            ]
            db.session.add_all(rows)
            db.session.commit()
            self.invocation_ids.extend(row.id for row in rows)

            response = self.client.get(
                "/api/sysadmin/agents-usage?days=30",
                headers={"X-User-ID": self.sysadmin_id},
            )
            self.assertEqual(response.status_code, 200, response.get_json())
            body = response.get_json()
            by_key = {agent["key"]: agent for agent in body["agents"]}
            estrategico = by_key["estrategico"]
            self.assertGreaterEqual(estrategico["companies_30d"], 1)
            self.assertGreaterEqual(estrategico["users_30d"], estrategico["users_7d"] + 1)
            by_name = {company["name"]: company for company in body["companies"]}
            self.assertTrue(by_name["P47 Alfa"]["has_active_project"])
            self.assertIsNotNone(by_name["P47 Alfa"]["agents"]["estrategico"])
            self.assertIsNotNone(by_name["P47 Beta"]["agents"]["tatico"])
            self.assertEqual(len(estrategico["weekly"]), 12)
            self.assertFalse(by_key["dexter"]["active"])
            self.assertEqual(by_key["dexter"]["outcomes"], {})

            denied = self.client.get(
                "/api/sysadmin/agents-usage",
                headers={"X-User-ID": self.lead_id},
            )
            self.assertEqual(denied.status_code, 403)

    def test_invoke_claude_still_returns_text(self):
        with self.app.app_context():
            with patch(
                "app.infrastructure.ai_client.get_bedrock_client",
                return_value=_client("somente o texto", input_tokens=3, output_tokens=2),
            ):
                text = invoke_claude("prompt", max_tokens=20, temperature=0.2)
            self.assertEqual(text, "somente o texto")
            self.assertIsInstance(text, str)
