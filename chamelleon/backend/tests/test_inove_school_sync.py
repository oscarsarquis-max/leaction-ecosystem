"""Turmas, semana e KRs lidos do inove4us, com linhas simuladas."""

from __future__ import annotations

import unittest
import uuid
from datetime import date, datetime, timedelta, timezone

from app import create_app
from app.database.models import Tenant, db
from app.models.inove_sync_models import GembaWeeklyLesson, InoveSyncedLesson
from app.models.kaizen_models import (
    STAGE_ALERTA,
    STAGE_CONCLUIDO,
    SOURCE_APP_INOVE4US,
    EVENT_TYPE_AULA_INTERROMPIDA,
    GembaEvent,
    GembaPoint,
    KaizenTicket,
)
from app.models.okr_models import OkrCheckin, OkrDriver, OkrKeyResult, OkrObjective
from app.models.operational_models import OperationalSite
from app.services.cockpit_service import _ppc_weekly
from app.services.inove_gemba_sync_service import InoveGembaSyncService
from app.services.inove_school_sync import (
    METRIC_METODOLOGIA,
    METRIC_OCORRENCIAS,
    METRIC_SEM_INTERRUPCAO,
    SUGGESTED_METRIC_BY_TEXT,
    bind_metric_keys,
    week_start,
)


class InoveSchoolSyncTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = create_app()
        cls.tenant_id = uuid.uuid4()
        cls.site_id = uuid.uuid4()
        cls.instituicao = uuid.uuid4().hex
        with cls.app.app_context():
            db.session.add(Tenant(id=cls.tenant_id, name=f"Escola inove {cls.instituicao[:6]}"))
            db.session.flush()
            db.session.add(
                OperationalSite(
                    id=cls.site_id,
                    tenant_id=cls.tenant_id,
                    name="Unidade",
                    industry_type="Educacao",
                    inove_instituicao_id=cls.instituicao,
                )
            )
            db.session.commit()

    @classmethod
    def tearDownClass(cls):
        with cls.app.app_context():
            db.session.rollback()
            OkrCheckin.query.filter_by(tenant_id=cls.tenant_id).delete(synchronize_session=False)
            kr_ids = [
                row.id
                for row in OkrKeyResult.query.filter_by(tenant_id=cls.tenant_id).all()
            ]
            OkrKeyResult.query.filter_by(tenant_id=cls.tenant_id).delete(synchronize_session=False)
            OkrObjective.query.filter_by(tenant_id=cls.tenant_id).delete(synchronize_session=False)
            OkrDriver.query.filter_by(tenant_id=cls.tenant_id).delete(synchronize_session=False)
            GembaWeeklyLesson.query.filter_by(tenant_id=cls.tenant_id).delete(synchronize_session=False)
            KaizenTicket.query.filter_by(tenant_id=cls.tenant_id).delete(synchronize_session=False)
            InoveSyncedLesson.query.filter_by(instituicao_key=cls.instituicao).delete(
                synchronize_session=False
            )
            GembaEvent.query.filter_by(tenant_id=cls.tenant_id).delete(synchronize_session=False)
            GembaPoint.query.filter_by(tenant_id=cls.tenant_id).delete(synchronize_session=False)
            OperationalSite.query.filter_by(id=cls.site_id).delete(synchronize_session=False)
            Tenant.query.filter_by(id=cls.tenant_id).delete(synchronize_session=False)
            db.session.commit()
            del kr_ids

    def test_turmas_nova_renomeada_e_desativada(self):
        with self.app.app_context():
            GembaWeeklyLesson.query.filter_by(tenant_id=self.tenant_id).delete(synchronize_session=False)
            GembaPoint.query.filter_by(tenant_id=self.tenant_id).delete(synchronize_session=False)
            db.session.commit()
            service = InoveGembaSyncService()
            primeira = service.sync(
                rows=[],
                turmas=[self._turma(1, "1º A", "Manhã", True)],
                aulas=[],
            )
            self.assertEqual(primeira["turmas_created"], 1)
            ponto = GembaPoint.query.filter_by(tenant_id=self.tenant_id, kind="turma").one()
            self.assertEqual(ponto.name, "1º A")
            self.assertEqual(ponto.turno, "Manhã")
            self.assertTrue(ponto.is_active)

            service.sync(
                rows=[],
                turmas=[
                    self._turma(1, "1º B", "Tarde", True),
                    self._turma(2, "2º A", "Manhã", True),
                ],
                aulas=[],
            )
            pontos = GembaPoint.query.filter_by(tenant_id=self.tenant_id, kind="turma").all()
            self.assertEqual(len(pontos), 2)
            renomeada = next(item for item in pontos if item.external_key.endswith(":1"))
            self.assertEqual(renomeada.name, "1º B")
            self.assertEqual(renomeada.turno, "Tarde")

            service.sync(
                rows=[],
                turmas=[self._turma(1, "1º B", "Tarde", False)],
                aulas=[],
            )
            db.session.refresh(renomeada)
            self.assertFalse(renomeada.is_active)
            self.assertIsNotNone(db.session.get(GembaPoint, renomeada.id))

    def test_semana_krs_e_cockpit(self):
        with self.app.app_context():
            self._kr(METRIC_METODOLOGIA, next(iter(SUGGESTED_METRIC_BY_TEXT)))
            textos = list(SUGGESTED_METRIC_BY_TEXT)
            self._kr(METRIC_SEM_INTERRUPCAO, textos[1], source="inove4us")
            self._kr(METRIC_OCORRENCIAS, textos[2], source="kaizen")
            agora = datetime.now(timezone.utc)
            evento_rapido = self._evento()
            evento_lento = self._evento()
            evento_aberto = self._evento()
            db.session.add_all(
                [
                    self._ticket(evento_rapido, STAGE_CONCLUIDO, agora - timedelta(days=10), agora - timedelta(days=2)),
                    self._ticket(evento_lento, STAGE_CONCLUIDO, agora - timedelta(days=20), agora - timedelta(days=1)),
                    self._ticket(evento_aberto, STAGE_ALERTA, agora - timedelta(days=3), agora),
                ]
            )
            db.session.commit()

            summary = InoveGembaSyncService().sync(
                rows=[],
                turmas=[self._turma(1, "1º A", "Manhã", True)],
                aulas=[
                    self._aula("draft", "2026-12-07"),
                    self._aula("planejado", "2026-12-07"),
                    self._aula("realizado", "2026-12-07", dinamica="din-1"),
                    self._aula(
                        "realizado",
                        "2026-12-08",
                        ocorrencia="interrompida",
                        data_evento="2026-12-08",
                    ),
                ],
            )
            semana = GembaWeeklyLesson.query.filter_by(tenant_id=self.tenant_id).one()
            self.assertEqual(semana.week_start, date(2026, 12, 7))
            self.assertEqual(semana.planned, 3)
            self.assertEqual(semana.given, 2)
            self.assertEqual(semana.with_active_method, 1)
            self.assertEqual(semana.interrupted, 1)
            self.assertGreaterEqual(summary["checkins"], 3)

            por_chave = {
                kr.metric_key: kr.current_value
                for kr in OkrKeyResult.query.filter_by(tenant_id=self.tenant_id).all()
            }
            self.assertEqual(por_chave[METRIC_METODOLOGIA], 50.0)
            self.assertEqual(por_chave[METRIC_SEM_INTERRUPCAO], 50.0)
            self.assertEqual(por_chave[METRIC_OCORRENCIAS], 33.3)
            self.assertGreaterEqual(
                OkrCheckin.query.filter_by(tenant_id=self.tenant_id, source="inove-sync").count(),
                3,
            )

            serie = _ppc_weekly(self.tenant_id, date(2026, 12, 10))
            desta = next(item for item in serie if item["week_start"] == "2026-12-07")
            self.assertEqual(desta["pct"], 66.7)
            self.assertEqual(desta["fulfilled"], 2)
            self.assertEqual(desta["evaluated"], 3)

    def test_so_liga_o_texto_sugerido_e_o_gestor_desliga(self):
        with self.app.app_context():
            sugerido = self._kr(None, next(iter(SUGGESTED_METRIC_BY_TEXT)))
            alterado = self._kr(None, "O gestor reescreveu este resultado", source="inove4us")
            db.session.commit()
            self.assertEqual(bind_metric_keys(self.tenant_id), 1)
            db.session.commit()
            db.session.refresh(sugerido)
            db.session.refresh(alterado)
            self.assertEqual(sugerido.metric_key, METRIC_METODOLOGIA)
            self.assertIsNone(alterado.metric_key)

            sugerido.metric_key = None
            sugerido.measurement_source = "manual"
            db.session.commit()
            self.assertEqual(bind_metric_keys(self.tenant_id), 0)
            db.session.refresh(sugerido)
            self.assertIsNone(sugerido.metric_key)

    def test_bloqueio_de_sql_de_escrita(self):
        with self.assertRaises(RuntimeError):
            InoveGembaSyncService._execute_select(None, "INSERT INTO inove_turmas (nome) VALUES ('x')", None)

    def _turma(self, turma_id, nome, turno, ativo):
        return {
            "turma_id": turma_id,
            "turma_nome": nome,
            "turno": turno,
            "ativo": ativo,
            "instituicao_b2b_id": self.instituicao,
        }

    def _aula(self, status, data_planejada, dinamica=None, ocorrencia=None, data_evento=None):
        return {
            "turma_id": 1,
            "status": status,
            "data_planejada": data_planejada,
            "data_conclusao": data_planejada if status == "realizado" else None,
            "dinamica_ativa_id": dinamica,
            "ocorrencia_tipo": ocorrencia,
            "data_evento": data_evento,
            "instituicao_b2b_id": self.instituicao,
        }

    def _kr(self, _metric, description, source="inove4us"):
        driver = OkrDriver(tenant_id=self.tenant_id, name="Direção", dimension_key="LA", sort_order=1)
        db.session.add(driver)
        db.session.flush()
        objective = OkrObjective(
            tenant_id=self.tenant_id,
            driver_id=driver.id,
            description="Objetivo",
        )
        db.session.add(objective)
        db.session.flush()
        kr = OkrKeyResult(
            tenant_id=self.tenant_id,
            objective_id=objective.id,
            description=description,
            kr_type="evidencia",
            measurement_source=source,
            target_value=80,
            current_value=0,
            metric_unit="%",
        )
        db.session.add(kr)
        db.session.flush()
        return kr

    def _evento(self):
        event = GembaEvent(
            tenant_id=self.tenant_id,
            source_app=SOURCE_APP_INOVE4US,
            event_date=date(2026, 12, 8),
            event_type=EVENT_TYPE_AULA_INTERROMPIDA,
            raw_payload={},
        )
        db.session.add(event)
        db.session.flush()
        db.session.add(
            InoveSyncedLesson(
                source_event_id=uuid.uuid4().int % 1_000_000_000,
                instituicao_key=self.instituicao,
                status="ingested",
                operational_site_id=self.site_id,
                gemba_event_id=event.id,
            )
        )
        return event

    def _ticket(self, event, stage, created_at, updated_at):
        return KaizenTicket(
            tenant_id=self.tenant_id,
            origin_event_id=event.id,
            title="Ocorrência",
            workflow_stage=stage,
            created_at=created_at,
            updated_at=updated_at,
        )


class WeekStartTests(unittest.TestCase):
    def test_semana_comeca_na_segunda(self):
        self.assertEqual(week_start(date(2026, 12, 10)), date(2026, 12, 7))
