"""Webhook inove4us: JWT, idempotência, pendência e a semana recalculada."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
import unittest
import uuid

from app import create_app
from app.database.models import Tenant, db
from app.models.inove_inbound_models import InoveInboundEvent
from app.models.inove_sync_models import GembaWeeklyLesson, InoveSyncedLesson
from app.models.kaizen_models import GembaEvent, GembaPoint, KaizenTicket, Restriction
from app.models.okr_models import OkrCheckin, OkrDriver, OkrKeyResult, OkrObjective
from app.models.operational_models import OperationalSite
from app.services.inove_inbound_service import process_institution
from app.services.inove_school_sync import (
    METRIC_METODOLOGIA,
    SUGGESTED_METRIC_BY_TEXT,
    apply_metric_checkins,
    bind_metric_keys,
    metric_values,
)
from app.services.sysadmin_organization_service import connect_school_to_inove

SECRET = "segredo-de-teste-local"


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _token(claims: dict, secret: str = SECRET) -> str:
    header = _b64(json.dumps({"alg": "HS256", "typ": "JWT"}, separators=(",", ":")).encode())
    body = _b64(json.dumps(claims, separators=(",", ":")).encode())
    signing = f"{header}.{body}".encode("ascii")
    signature = _b64(hmac.new(secret.encode(), signing, hashlib.sha256).digest())
    return f"{header}.{body}.{signature}"


def _claims(event_type: str, payload: dict, *, jti: str | None = None, exp: int | None = None) -> dict:
    now = int(time.time())
    return {
        "iss": "inove4us",
        "aud": "chamelleon",
        "jti": jti or uuid.uuid4().hex,
        "iat": now,
        "exp": now + 600 if exp is None else exp,
        "event_type": event_type,
        "payload": payload,
    }


class InoveWebhookTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import os

        os.environ["INOVE4US_CHAMELLEON_SHARED_SECRET"] = SECRET
        cls.app = create_app()
        cls.client = cls.app.test_client()
        cls.tenant_id = uuid.uuid4()
        cls.site_id = uuid.uuid4()
        cls.instituicao = uuid.uuid4().hex
        with cls.app.app_context():
            db.session.add(Tenant(id=cls.tenant_id, name=f"Webhook {cls.instituicao[:6]}"))
            db.session.flush()
            db.session.add(
                OperationalSite(
                    id=cls.site_id,
                    tenant_id=cls.tenant_id,
                    name="Escola webhook",
                    industry_type="Educacao",
                    inove_instituicao_id=cls.instituicao,
                )
            )
            db.session.commit()

    def setUp(self):
        with self.app.app_context():
            self._wipe()
            site = db.session.get(OperationalSite, self.site_id)
            site.inove_instituicao_id = self.instituicao
            db.session.commit()

    @classmethod
    def tearDownClass(cls):
        with cls.app.app_context():
            db.session.rollback()
            cls._wipe()
            OperationalSite.query.filter_by(id=cls.site_id).delete(synchronize_session=False)
            Tenant.query.filter_by(id=cls.tenant_id).delete(synchronize_session=False)
            db.session.commit()

    @classmethod
    def _wipe(cls):
        InoveInboundEvent.query.filter(
            InoveInboundEvent.instituicao_id.in_([cls.instituicao, "inst-pendente"])
        ).delete(synchronize_session=False)
        OkrCheckin.query.filter_by(tenant_id=cls.tenant_id).delete(synchronize_session=False)
        OkrKeyResult.query.filter_by(tenant_id=cls.tenant_id).delete(synchronize_session=False)
        OkrObjective.query.filter_by(tenant_id=cls.tenant_id).delete(synchronize_session=False)
        OkrDriver.query.filter_by(tenant_id=cls.tenant_id).delete(synchronize_session=False)
        GembaWeeklyLesson.query.filter_by(tenant_id=cls.tenant_id).delete(synchronize_session=False)
        KaizenTicket.query.filter_by(tenant_id=cls.tenant_id).delete(synchronize_session=False)
        Restriction.query.filter_by(tenant_id=cls.tenant_id).delete(synchronize_session=False)
        InoveSyncedLesson.query.filter(
            InoveSyncedLesson.instituicao_key.in_([cls.instituicao, "inst-pendente"])
        ).delete(synchronize_session=False)
        GembaEvent.query.filter_by(tenant_id=cls.tenant_id).delete(synchronize_session=False)
        GembaPoint.query.filter_by(tenant_id=cls.tenant_id).delete(synchronize_session=False)

    def test_jwt_valido_expirado_iss_aud_e_jti(self):
        payload = self._lesson(status="planejado")
        ok = self._post("LESSON_PLANNED", payload)
        self.assertEqual(ok.status_code, 200)
        self.assertEqual(ok.get_json()["status"], "ack")

        expired = _claims("LESSON_PLANNED", payload, exp=int(time.time()) - 10)
        self.assertEqual(self._post_token(expired).status_code, 401)

        bad_iss = _claims("LESSON_PLANNED", payload)
        bad_iss["iss"] = "outro"
        self.assertEqual(self._post_token(bad_iss).status_code, 401)

        bad_aud = _claims("LESSON_PLANNED", payload)
        bad_aud["aud"] = "school"
        self.assertEqual(self._post_token(bad_aud).status_code, 401)

        replay = _claims("LESSON_UPDATED", payload, jti="jti-fixo")
        self.assertEqual(self._post_token(replay).status_code, 200)
        self.assertEqual(self._post_token(replay).status_code, 409)

    def test_idempotencia_nao_dobra_a_semana(self):
        payload = self._lesson(status="realizado", aula=81, evento=810)
        self.assertEqual(self._post("LESSON_COMPLETED", payload).status_code, 200)
        self.assertEqual(self._post("LESSON_COMPLETED", payload).status_code, 200)
        with self.app.app_context():
            row = GembaWeeklyLesson.query.filter_by(tenant_id=self.tenant_id).one()
            self.assertEqual(row.given, 1)
            self.assertEqual(row.planned, 1)

    def test_pendente_entra_quando_a_escola_liga(self):
        payload = self._lesson(status="realizado", aula=82, evento=820)
        payload["instituicao_id"] = "inst-pendente"
        self.assertEqual(self._post("LESSON_COMPLETED", payload).status_code, 200)
        with self.app.app_context():
            stored = InoveInboundEvent.query.filter_by(
                instituicao_id="inst-pendente", event_type="LESSON_COMPLETED"
            ).one()
            self.assertEqual(stored.status, "pendente")
            site = db.session.get(OperationalSite, self.site_id)
            site.inove_instituicao_id = "inst-pendente"
            db.session.commit()
            summary = process_institution("inst-pendente")
            self.assertGreaterEqual(summary["processed"], 1)
            stored = InoveInboundEvent.query.filter_by(
                instituicao_id="inst-pendente", event_type="LESSON_COMPLETED"
            ).one()
            self.assertEqual(stored.status, "processado")
            self.assertIsNotNone(stored.processed_at)
            site.inove_instituicao_id = self.instituicao
            db.session.commit()

    def test_turma_nova_renomeada_desativada_e_krs(self):
        created = {
            "instituicao_id": self.instituicao,
            "turma_id": 77,
            "turma_nome": "7A",
            "turno": "manha",
            "school_turma_id": "school-77",
            "ativo": True,
        }
        self.assertEqual(self._post("CLASS_UPSERT", created).status_code, 200)
        renamed = {**created, "turma_nome": "7A tarde"}
        self.assertEqual(self._post("CLASS_UPSERT", renamed).status_code, 200)
        lesson = self._lesson(status="realizado", aula=83, evento=830, turma=77)
        lesson["ocorrencia_tipo"] = "interrompida"
        lesson["metodologia_ativa"] = "sim"
        lesson["metodologia_nome"] = "mapa"
        self.assertEqual(self._post("LESSON_OCCURRENCE", lesson).status_code, 200)
        off = {**created, "turma_nome": "7A tarde", "ativo": False}
        self.assertEqual(self._post("CLASS_DEACTIVATED", off).status_code, 200)
        with self.app.app_context():
            point = GembaPoint.query.filter_by(tenant_id=self.tenant_id, kind="turma").filter(
                GembaPoint.external_key == "inove-turma:77"
            ).one()
            self.assertEqual(point.name, "7A tarde")
            self.assertEqual(point.turno, "manha")
            self.assertFalse(point.is_active)
            week = GembaWeeklyLesson.query.filter_by(gemba_point_id=point.id).one()
            self.assertEqual(week.given, 1)
            self.assertEqual(week.interrupted, 1)
            self.assertEqual(week.with_active_method, 1)
            self.assertGreaterEqual(
                GembaEvent.query.filter_by(tenant_id=self.tenant_id).count(),
                1,
            )
            driver = OkrDriver(
                tenant_id=self.tenant_id,
                name="Direção",
                dimension_key="LA",
                sort_order=1,
            )
            db.session.add(driver)
            db.session.flush()
            objective = OkrObjective(
                tenant_id=self.tenant_id,
                driver_id=driver.id,
                description="Objetivo",
            )
            db.session.add(objective)
            db.session.flush()
            db.session.add(
                OkrKeyResult(
                    tenant_id=self.tenant_id,
                    objective_id=objective.id,
                    description=next(iter(SUGGESTED_METRIC_BY_TEXT)),
                    kr_type="evidencia",
                    measurement_source="inove4us",
                    target_value=80,
                    current_value=0,
                    metric_unit="%",
                )
            )
            db.session.commit()
            self.assertEqual(bind_metric_keys(self.tenant_id), 1)
            db.session.commit()
            values = metric_values(self.tenant_id)
            self.assertEqual(values[METRIC_METODOLOGIA], 100.0)
            self.assertGreaterEqual(apply_metric_checkins(self.tenant_id)["checkins"], 1)
            linked = connect_school_to_inove(str(self.site_id), "")
            self.assertIsNone(linked["inove_instituicao_id"])
            connect_school_to_inove(str(self.site_id), self.instituicao)

    def test_corpo_grande_e_recusado(self):
        response = self.client.post(
            "/api/webhooks/inove4us",
            data=b"x" * (32 * 1024 + 1),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 413)
        self.assertNotIn("detalhe", response.get_data(as_text=True).lower())

    def _lesson(self, *, status, aula=80, evento=800, turma=77):
        return {
            "instituicao_id": self.instituicao,
            "id_aula": aula,
            "id_evento": evento,
            "turma_id": turma,
            "turma_nome": "7A",
            "turno": "manha",
            "data": "2026-12-10",
            "semana_referencia": "2026-12-07",
            "status": status,
            "metodologia_ativa": "não",
            "professor_id": 7,
            "professor_nome": "Professora",
        }

    def _post(self, event_type, payload):
        return self._post_token(_claims(event_type, payload))

    def _post_token(self, claims):
        token = _token(claims)
        return self.client.post(
            "/api/webhooks/inove4us",
            data=json.dumps({"event_type": claims["event_type"]}),
            content_type="application/json",
            headers={
                "Authorization": f"Bearer {token}",
                "X-Inove4us-Event-Type": claims["event_type"],
            },
        )


if __name__ == "__main__":
    unittest.main()
