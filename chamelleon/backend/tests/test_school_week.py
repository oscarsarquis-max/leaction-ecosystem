"""Semana da escola: aula do dia, grade, compromissos e o canteiro que não muda."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import unittest
import uuid
from datetime import date, timedelta

from app import create_app
from app.core.rbac.constants import ROLE_LED
from app.database.models import (
    Framework,
    FrameworkBlock,
    FrameworkDomain,
    Tenant,
    TenantFramework,
    TenantUser,
    User,
    db,
)
from app.models.inove_inbound_models import InoveInboundEvent
from app.models.inove_sync_models import GembaLesson, GembaWeeklyLesson, InoveSyncedLesson
from app.models.kaizen_models import GembaEvent, GembaPoint, KaizenTicket, Restriction
from app.models.okr_models import OkrDriver, OkrKeyResult, OkrObjective
from app.models.operational_models import IndustryType, OperationalSite, WeeklyCommitment
from app.models.td_models import TdPlan, TdSprint
from app.services.field_operations_profile_service import resolve_gemba_profile
from app.services.school_week_service import build_school_week

SECRET = "segredo-de-teste-local"
TODAY = date(2026, 12, 9)


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _token(claims: dict) -> str:
    header = _b64(json.dumps({"alg": "HS256", "typ": "JWT"}, separators=(",", ":")).encode())
    body = _b64(json.dumps(claims, separators=(",", ":")).encode())
    signature = _b64(hmac.new(SECRET.encode(), f"{header}.{body}".encode(), hashlib.sha256).digest())
    return f"{header}.{body}.{signature}"


def _claims(event_type: str, payload: dict) -> dict:
    import time

    now = int(time.time())
    return {
        "iss": "inove4us",
        "aud": "chamelleon",
        "jti": uuid.uuid4().hex,
        "iat": now,
        "exp": now + 600,
        "event_type": event_type,
        "payload": payload,
    }


class SchoolWeekTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import os

        os.environ["INOVE4US_CHAMELLEON_SHARED_SECRET"] = SECRET
        cls.app = create_app()
        cls.client = cls.app.test_client()
        suffix = uuid.uuid4().hex[:8]
        cls.tenant_id = uuid.uuid4()
        cls.user_id = uuid.uuid4()
        cls.site_id = uuid.uuid4()
        cls.construction_id = uuid.uuid4()
        cls.other_tenant = uuid.uuid4()
        cls.other_site = uuid.uuid4()
        cls.instituicao = f"escola-{suffix}"
        cls.framework_id = f"p59-{suffix}"
        with cls.app.app_context():
            db.session.add_all(
                [
                    Tenant(id=cls.tenant_id, name=f"Semana {suffix}"),
                    Tenant(id=cls.other_tenant, name=f"Canteiro {suffix}"),
                    User(id=cls.user_id, name="Gestora", email=f"p59-{suffix}@example.com"),
                ]
            )
            db.session.flush()
            db.session.add_all(
                [
                    TenantUser(tenant_id=cls.tenant_id, user_id=cls.user_id, role=ROLE_LED),
                    TenantUser(tenant_id=cls.other_tenant, user_id=cls.user_id, role=ROLE_LED),
                    OperationalSite(
                        id=cls.site_id,
                        tenant_id=cls.tenant_id,
                        name="Colégio Horizonte",
                        industry_type="Educacao",
                        inove_instituicao_id=cls.instituicao,
                    ),
                    OperationalSite(
                        id=cls.other_site,
                        tenant_id=cls.other_tenant,
                        name="Obra Norte",
                        industry_type="Construcao",
                    ),
                    Framework(id=cls.framework_id, name="P59", is_active=True),
                ]
            )
            db.session.flush()
            domain = FrameworkDomain(
                framework_id=cls.framework_id,
                domain_key="cap",
                name_doma="Capacidade",
            )
            db.session.add(domain)
            db.session.flush()
            db.session.add(
                FrameworkBlock(
                    framework_id=cls.framework_id,
                    domain_id=domain.id,
                    name_bloc="Pedagogias Digitais",
                )
            )
            db.session.add_all(
                [
                    TenantFramework(
                        tenant_id=cls.tenant_id,
                        framework_id=cls.framework_id,
                        status="active",
                    ),
                    TenantFramework(
                        tenant_id=cls.other_tenant,
                        framework_id=cls.framework_id,
                        status="active",
                    ),
                ]
            )
            driver = OkrDriver(
                tenant_id=cls.tenant_id,
                name="Aula",
                dimension_key="LA",
                sort_order=1,
            )
            db.session.add(driver)
            db.session.flush()
            objective = OkrObjective(
                tenant_id=cls.tenant_id,
                driver_id=driver.id,
                description="Aula digital",
            )
            db.session.add(objective)
            db.session.flush()
            db.session.add(
                OkrKeyResult(
                    tenant_id=cls.tenant_id,
                    objective_id=objective.id,
                    description="Aulas com metodologia ativa ou recurso digital registradas no inove4us",
                    kr_type="evidencia",
                    measurement_source="inove4us",
                    metric_key="aulas_metodologia_ativa_pct",
                    target_value=60,
                    current_value=0,
                    metric_unit="%",
                )
            )
            db.session.commit()

    @classmethod
    def tearDownClass(cls):
        with cls.app.app_context():
            db.session.rollback()
            cls._wipe()
            TdSprint.query.filter_by(tenant_id=cls.tenant_id).delete(synchronize_session=False)
            TdPlan.query.filter_by(tenant_id=cls.tenant_id).delete(synchronize_session=False)
            WeeklyCommitment.query.filter(
                WeeklyCommitment.tenant_id.in_([cls.tenant_id, cls.other_tenant])
            ).delete(synchronize_session=False)
            OperationalSite.query.filter(
                OperationalSite.id.in_([cls.site_id, cls.other_site])
            ).delete(synchronize_session=False)
            TenantFramework.query.filter(
                TenantFramework.tenant_id.in_([cls.tenant_id, cls.other_tenant])
            ).delete(synchronize_session=False)
            FrameworkBlock.query.filter_by(framework_id=cls.framework_id).delete(synchronize_session=False)
            FrameworkDomain.query.filter_by(framework_id=cls.framework_id).delete(synchronize_session=False)
            Framework.query.filter_by(id=cls.framework_id).delete(synchronize_session=False)
            TenantUser.query.filter_by(user_id=cls.user_id).delete(synchronize_session=False)
            User.query.filter_by(id=cls.user_id).delete(synchronize_session=False)
            Tenant.query.filter(Tenant.id.in_([cls.tenant_id, cls.other_tenant])).delete(
                synchronize_session=False
            )
            db.session.commit()

    def setUp(self):
        with self.app.app_context():
            self._wipe()

    @classmethod
    def _wipe(cls):
        InoveInboundEvent.query.filter_by(instituicao_id=cls.instituicao).delete(synchronize_session=False)
        InoveSyncedLesson.query.filter_by(instituicao_key=cls.instituicao).delete(synchronize_session=False)
        GembaWeeklyLesson.query.filter_by(tenant_id=cls.tenant_id).delete(synchronize_session=False)
        GembaLesson.query.filter_by(tenant_id=cls.tenant_id).delete(synchronize_session=False)
        KaizenTicket.query.filter_by(tenant_id=cls.tenant_id).delete(synchronize_session=False)
        Restriction.query.filter_by(tenant_id=cls.tenant_id).delete(synchronize_session=False)
        GembaEvent.query.filter_by(tenant_id=cls.tenant_id).delete(synchronize_session=False)
        GembaPoint.query.filter_by(tenant_id=cls.tenant_id).delete(synchronize_session=False)
        WeeklyCommitment.query.filter_by(tenant_id=cls.tenant_id).delete(synchronize_session=False)
        db.session.commit()

    def test_perfil_escolhe_a_tela_e_o_menu(self):
        with self.app.app_context():
            school = resolve_gemba_profile("Educacao")
            site = resolve_gemba_profile("Construcao")
            self.assertEqual(school["planning_view"], "semana_escola")
            self.assertEqual(school["planning_menu_label"], "Semana da escola")
            self.assertEqual(site["planning_view"], "canteiro_semanal")
            self.assertEqual(site["planning_menu_label"], "Planejamento semanal")
            self.assertIsNone(resolve_gemba_profile("Telecom"))
            self.assertEqual(
                resolve_gemba_profile(IndustryType.EDUCACAO)["planning_view"],
                "semana_escola",
            )
            self.assertEqual(
                resolve_gemba_profile(IndustryType.CONSTRUCAO)["planning_view"],
                "canteiro_semanal",
            )

    def test_construcao_nao_herda_tela_nem_inove_de_uma_unidade_escola(self):
        suffix = uuid.uuid4().hex[:8]
        tenant_id = uuid.uuid4()
        user_id = uuid.uuid4()
        site_id = uuid.uuid4()
        construcao_id = f"p59b-obra-{suffix}"
        educacao_id = f"p59b-escola-{suffix}"
        instituicao = f"obra-{suffix}"
        with self.app.app_context():
            db.session.add_all(
                [
                    Tenant(id=tenant_id, name=f"Obra {suffix}"),
                    User(id=user_id, name="Engenheiro", email=f"p59b-{suffix}@example.com"),
                    Framework(
                        id=construcao_id,
                        name="Obra",
                        industry="Construção Civil",
                        is_active=True,
                    ),
                    Framework(
                        id=educacao_id,
                        name="Escola antiga",
                        industry="educação",
                        is_active=True,
                    ),
                ]
            )
            db.session.flush()
            db.session.add_all(
                [
                    TenantUser(tenant_id=tenant_id, user_id=user_id, role=ROLE_LED),
                    TenantFramework(
                        tenant_id=tenant_id, framework_id=educacao_id, status="inactive"
                    ),
                    TenantFramework(
                        tenant_id=tenant_id, framework_id=construcao_id, status="active"
                    ),
                    OperationalSite(
                        id=site_id,
                        tenant_id=tenant_id,
                        name="Unidade escolar dentro da obra",
                        industry_type="Educacao",
                        inove_instituicao_id=instituicao,
                    ),
                ]
            )
            db.session.commit()
        try:
            headers = {"X-User-ID": str(user_id), "X-Tenant-ID": str(tenant_id)}
            week = self.client.get("/api/client/school-week", headers=headers)
            self.assertEqual(week.status_code, 200)
            self.assertEqual(week.get_json()["week"]["planning_view"], "canteiro_semanal")
            self.assertEqual(week.get_json()["week"]["menu_label"], "Planejamento semanal")
            self.assertNotIn("grid", week.get_json()["week"])

            created = self.client.post(
                "/api/operational/sites",
                json={"name": f"Escola indevida {suffix}", "industry_type": "Educacao"},
                headers=headers,
            )
            self.assertEqual(created.status_code, 400)

            linked = self.client.put(
                f"/api/operational/sites/{site_id}",
                json={"inove_instituicao_id": instituicao},
                headers=headers,
            )
            self.assertEqual(linked.status_code, 400)

            posted = self._post(
                "LESSON_PLANNED",
                {
                    "instituicao_id": instituicao,
                    "id_aula": 59101,
                    "turma_id": 77,
                    "turma_nome": "9º C",
                    "data": "2026-12-07",
                    "status": "planejado",
                },
            )
            self.assertEqual(posted.status_code, 200)
            with self.app.app_context():
                event = InoveInboundEvent.query.filter_by(instituicao_id=instituicao).one()
                self.assertEqual(event.status, "ignorado")
                self.assertIn("não é de educação", event.error or "")
                self.assertEqual(
                    GembaLesson.query.filter_by(tenant_id=tenant_id).count(),
                    0,
                )
        finally:
            with self.app.app_context():
                InoveInboundEvent.query.filter_by(instituicao_id=instituicao).delete(
                    synchronize_session=False
                )
                GembaLesson.query.filter_by(tenant_id=tenant_id).delete(synchronize_session=False)
                OperationalSite.query.filter_by(tenant_id=tenant_id).delete(synchronize_session=False)
                TenantFramework.query.filter_by(tenant_id=tenant_id).delete(synchronize_session=False)
                Framework.query.filter(Framework.id.in_([construcao_id, educacao_id])).delete(
                    synchronize_session=False
                )
                TenantUser.query.filter_by(tenant_id=tenant_id).delete(synchronize_session=False)
                User.query.filter_by(id=user_id).delete(synchronize_session=False)
                Tenant.query.filter_by(id=tenant_id).delete(synchronize_session=False)
                db.session.commit()

    def test_aula_preserva_o_que_o_evento_nao_trouxe(self):
        planned = self._lesson(turma=11, aula=110, day="2026-12-07", status="planejado")
        planned.update(
            {
                "metodologia_ativa": "sim",
                "metodologia_nome": "Rotação por estações",
                "disciplina_nome": "Matemática",
                "professor_nome": "Ana Reis",
                "turma_nome": "6º ano A",
            }
        )
        self.assertEqual(self._post("LESSON_PLANNED", planned).status_code, 200)
        completed = {
            "instituicao_id": self.instituicao,
            "id_aula": 110,
            "id_evento": 1110,
            "turma_id": 11,
            "turma_nome": "6º ano A",
            "data": "2026-12-07",
            "status": "realizado",
        }
        self.assertEqual(self._post("LESSON_COMPLETED", completed).status_code, 200)
        occurred = {
            "instituicao_id": self.instituicao,
            "id_aula": 110,
            "id_evento": 1111,
            "turma_id": 11,
            "data": "2026-12-07",
            "ocorrencia_tipo": "interrompida",
        }
        self.assertEqual(self._post("LESSON_OCCURRENCE", occurred).status_code, 200)
        with self.app.app_context():
            row = GembaLesson.query.filter_by(tenant_id=self.tenant_id, external_lesson_id="110").one()
            self.assertEqual(row.status, "realizado")
            self.assertTrue(row.active_method)
            self.assertEqual(row.method_name, "Rotação por estações")
            self.assertEqual(row.discipline_name, "Matemática")
            self.assertEqual(row.teacher_name, "Ana Reis")
            self.assertEqual(row.occurrence_type, "interrompida")

    def test_grade_indicadores_compromissos_e_causas(self):
        self._seed_week()
        with self.app.app_context():
            body = build_school_week(self.tenant_id, today=TODAY)
            by_name = {row["name"]: row for row in body["grid"]}
            cells = {cell["date"]: cell for cell in by_name["6º ano A"]["cells"]}
            self.assertEqual(cells["2026-12-07"]["state"], "todas_dadas")
            self.assertEqual(cells["2026-12-08"]["state"], "substituicao")
            self.assertEqual(cells["2026-12-09"]["state"], "planejada")
            self.assertEqual(cells["2026-12-10"]["state"], "sem_aula")
            self.assertEqual(cells["2026-12-11"]["state"], "planejada")
            self.assertEqual(cells["2026-12-11"]["text"], "1 plan.")
            self.assertEqual(by_name["8º ano B"]["cells"][0]["state"], "interrompida")
            self.assertEqual(body["indicators"]["given"]["given"], 2)
            self.assertEqual(body["indicators"]["given"]["planned"], 4)
            self.assertEqual(body["indicators"]["interrupted"]["count"], 1)
            self.assertIn("8º ano B", body["indicators"]["interrupted"]["hint"])
            self.assertEqual(body["indicators"]["active_method"]["kr_label"], "LA-2")
            self.assertEqual(body["indicators"]["active_method"]["target"], 60)
            self.assertEqual(body["indicators"]["commitments"]["done"], 1)
            self.assertEqual(body["indicators"]["commitments"]["due"], 3)
            labels = [item["label"] for item in body["causes"]]
            self.assertIn("Falta de substituto", labels)
            self.assertIn("Equipamento", labels)
            self.assertIn("Aula interrompida", labels)
            self.assertEqual(len(body["series"]["bars"]), 8)
            self.assertEqual(body["series"]["current_pct"], 33)

        denied = self._patch_commitment(self.not_done_id, {"is_completed": False})
        self.assertEqual(denied.status_code, 400)
        accepted = self._patch_commitment(
            self.not_done_id,
            {"is_completed": False, "non_completion_cause": "Equipamento", "non_completion_note": "projetor"},
        )
        self.assertEqual(accepted.status_code, 200)
        challenge = self.client.post(
            "/api/client/school-week/challenge",
            json={"cause": "Equipamento"},
            headers=self._headers(),
        )
        self.assertEqual(challenge.status_code, 201)
        sprint = challenge.get_json()["sprint"]
        self.assertEqual(sprint["title"], "Reduzir aulas interrompidas — Equipamento")
        self.assertEqual(sprint["origin_type"], "kaizen_emergent")
        self.assertEqual(sprint["kanban_stage"], "Kaizen_Entrada")
        self.assertIsNone(sprint["framework_block_id"])

    def test_construcao_continua_com_o_planejamento_semanal(self):
        with self.app.app_context():
            self.assertEqual(
                resolve_gemba_profile("Construcao")["planning_view"],
                "canteiro_semanal",
            )
        response = self.client.post(
            "/api/operational/planning/weekly-goals",
            json={
                "site_id": str(self.other_site),
                "commitments": [
                    {"date": "2026-12-07", "items": ["Concretar laje"]},
                ],
            },
            headers={
                "X-User-ID": str(self.user_id),
                "X-Tenant-ID": str(self.other_tenant),
            },
        )
        self.assertEqual(response.status_code, 200)
        loaded = self.client.get(
            f"/api/operational/planning/weekly-goals?site_id={self.other_site}&start_date=2026-12-07&end_date=2026-12-07",
            headers={
                "X-User-ID": str(self.user_id),
                "X-Tenant-ID": str(self.other_tenant),
            },
        )
        self.assertEqual(loaded.status_code, 200)
        item = loaded.get_json()["commitments"]["2026-12-07"][0]
        self.assertEqual(set(item), {"id", "description", "sequence", "is_completed"})
        self.assertEqual(item["description"], "Concretar laje")
        self.assertIsNone(item["is_completed"])
        school = self.client.get(
            "/api/client/school-week",
            headers={
                "X-User-ID": str(self.user_id),
                "X-Tenant-ID": str(self.other_tenant),
            },
        )
        self.assertEqual(school.status_code, 200)
        self.assertEqual(school.get_json()["week"]["planning_view"], "canteiro_semanal")

    def _seed_week(self):
        specs = [
            (11, "6º ano A", "2026-12-07", "realizado", "sim", "Rotação por estações", "", 701),
            (11, "6º ano A", "2026-12-08", "realizado", "não", "", "substituicao", 702),
            (11, "6º ano A", "2026-12-09", "planejado", "não", "", "", 703),
            (11, "6º ano A", "2026-12-11", "planejado", "não", "", "", 704),
            (12, "8º ano B", "2026-12-07", "planejado", "não", "", "interrompida", 705),
        ]
        for turma, name, day, status, method, method_name, occurrence, aula in specs:
            payload = self._lesson(turma=turma, aula=aula, day=day, status=status)
            payload.update(
                {
                    "turma_nome": name,
                    "metodologia_ativa": method,
                    "disciplina_nome": "Matemática",
                    "professor_nome": "Ana Reis",
                }
            )
            if method_name:
                payload["metodologia_nome"] = method_name
            if occurrence:
                payload["ocorrencia_tipo"] = occurrence
            event = "LESSON_OCCURRENCE" if occurrence else "LESSON_PLANNED"
            if status == "realizado" and not occurrence:
                event = "LESSON_COMPLETED"
            self.assertEqual(self._post(event, payload).status_code, 200)
        with self.app.app_context():
            done = WeeklyCommitment(
                tenant_id=self.tenant_id,
                operational_site_id=self.site_id,
                commitment_date=TODAY - timedelta(days=2),
                description="Reunião pedagógica",
                sequence=0,
                is_completed=True,
                responsible_name="Marta Lins",
            )
            pending_cause = WeeklyCommitment(
                tenant_id=self.tenant_id,
                operational_site_id=self.site_id,
                commitment_date=TODAY - timedelta(days=1),
                description="Checklist dos projetores",
                sequence=0,
                is_completed=False,
                non_completion_cause="Equipamento",
                responsible_name="Lucas Prado",
            )
            today_row = WeeklyCommitment(
                tenant_id=self.tenant_id,
                operational_site_id=self.site_id,
                commitment_date=TODAY,
                description="Observação de aula",
                sequence=0,
                is_completed=None,
            )
            later = WeeklyCommitment(
                tenant_id=self.tenant_id,
                operational_site_id=self.site_id,
                commitment_date=TODAY + timedelta(days=1),
                description="Conselho de classe",
                sequence=0,
                is_completed=None,
            )
            unmarked = WeeklyCommitment(
                tenant_id=self.tenant_id,
                operational_site_id=self.site_id,
                commitment_date=TODAY - timedelta(days=2),
                description="Banco de substitutos",
                sequence=1,
                is_completed=None,
                responsible_name="Marta Lins",
            )
            db.session.add_all([done, pending_cause, today_row, later, unmarked])
            db.session.commit()
            self.not_done_id = str(unmarked.id)

    def _lesson(self, *, turma, aula, day, status):
        return {
            "instituicao_id": self.instituicao,
            "id_aula": aula,
            "id_evento": aula * 10,
            "turma_id": turma,
            "turma_nome": "Turma",
            "turno": "manha",
            "data": day,
            "status": status,
            "professor_nome": "Ana Reis",
        }

    def _post(self, event_type, payload):
        claims = _claims(event_type, payload)
        return self.client.post(
            "/api/webhooks/inove4us",
            data=json.dumps({"event_type": event_type}),
            content_type="application/json",
            headers={
                "Authorization": f"Bearer {_token(claims)}",
                "X-Inove4us-Event-Type": event_type,
            },
        )

    def _headers(self):
        return {"X-User-ID": str(self.user_id), "X-Tenant-ID": str(self.tenant_id)}

    def _patch_commitment(self, commitment_id, payload):
        return self.client.patch(
            f"/api/operational/planning/commitments/{commitment_id}",
            json=payload,
            headers=self._headers(),
        )


if __name__ == "__main__":
    unittest.main()
