"""Gemba por setor: turma na escola, canteiro na obra, sprint só fora do controle local."""

from __future__ import annotations

import unittest
import uuid
from datetime import date, timedelta

from flask import g

from app import create_app
from app.database.models import Framework, Tenant, db
from app.models.compliance_models import NonConformity
from app.models.kaizen_models import GembaEvent, GembaPoint, KaizenTicket, Restriction
from app.models.operational_models import OperationalSite
from app.models.td_models import TdSprint
from app.services.field_operations_profile_service import (
    get_field_operations_profile,
    resolve_gemba_profile,
    update_field_operations_profile,
)
from app.services.gemba_ingestion_service import GembaIngestionService
from app.services.gemba_point_service import ensure_gemba_point, normalize_point_key
from app.services.kaizen_service import KaizenService
from app.services.restriction_escalation_service import RestrictionEscalationService

_FRAMEWORK_ID = "p45-gemba-edu"


class GembaPointRecurrenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = create_app()

    def setUp(self):
        self.ctx = self.app.app_context()
        self.ctx.push()
        self._delete_framework()
        self.tenant = Tenant(name=f"P45 {uuid.uuid4().hex[:8]}")
        db.session.add(self.tenant)
        db.session.flush()
        self.site = OperationalSite(
            tenant_id=self.tenant.id,
            name="Escola P45",
            industry_type="Educacao",
            is_active=True,
        )
        self.obra = OperationalSite(
            tenant_id=self.tenant.id,
            name="Canteiro P45",
            industry_type="Construcao",
            is_active=True,
        )
        db.session.add_all([self.site, self.obra])
        db.session.commit()

    def tearDown(self):
        db.session.rollback()
        self._purge()
        self._delete_framework()
        db.session.commit()
        self.ctx.pop()

    def test_one_occurrence_creates_no_ticket(self):
        point = self._point("8º B")
        result = self._ingest(point, date.today())
        self.assertEqual(result.tickets, [])
        self.assertEqual(self._ticket_count(), 0)
        self.assertEqual(self._restriction_count(point), 1)

    def test_second_occurrence_opens_one_ticket(self):
        point = self._point("8º B")
        self._ingest(point, date.today() - timedelta(days=3))
        result = self._ingest(point, date.today())
        self.assertEqual(len(result.tickets), 1)
        self.assertEqual(self._ticket_count(), 1)
        ticket = self._tickets()[0]
        self.assertEqual(ticket.gemba_point_id, point.id)
        self.assertIn("8º B", ticket.title)
        self.assertIn("2 ocorrências em 7 dias", ticket.title)
        linked = Restriction.query.filter_by(escalated_ticket_id=ticket.id).count()
        self.assertEqual(linked, 2)

    def test_third_links_open_ticket(self):
        point = self._point("8º B")
        self._ingest(point, date.today() - timedelta(days=3))
        self._ingest(point, date.today() - timedelta(days=1))
        result = self._ingest(point, date.today())
        self.assertEqual(result.tickets, [])
        self.assertEqual(self._ticket_count(), 1)
        ticket = self._tickets()[0]
        linked = Restriction.query.filter_by(gemba_point_id=point.id).all()
        self.assertEqual(len(linked), 3)
        self.assertTrue(all(row.escalated_ticket_id == ticket.id for row in linked))

    def test_different_classes_do_not_open(self):
        self._ingest(self._point("8º A"), date.today())
        self._ingest(self._point("8º B"), date.today())
        self.assertEqual(self._ticket_count(), 0)
        self.assertEqual(
            GembaPoint.query.filter_by(operational_site_id=self.site.id).count(), 2
        )

    def test_eight_days_apart_do_not_open(self):
        point = self._point("8º B")
        self._ingest(point, date.today() - timedelta(days=8))
        result = self._ingest(point, date.today())
        self.assertEqual(result.tickets, [])
        self.assertEqual(self._ticket_count(), 0)

    def test_critical_opens_immediately(self):
        point = self._point("8º B")
        result = self._ingest(point, date.today(), severity="Critica")
        self.assertEqual(len(result.tickets), 1)
        self.assertEqual(result.tickets[0].severity, "Critica")
        self.assertEqual(result.restrictions[0].escalated_ticket_id, result.tickets[0].id)

    def test_rdo_still_uses_three_in_fourteen(self):
        today = date.today()
        for offset in (2, 1):
            self._obra_restriction(today - timedelta(days=offset))
            opened = RestrictionEscalationService().check_and_escalate(
                tenant_id=self.tenant.id,
                operational_site_id=self.obra.id,
                category="MATERIAL",
                reference_date=today - timedelta(days=offset),
            )
            self.assertIsNone(opened)
        self._obra_restriction(today)
        opened = RestrictionEscalationService().check_and_escalate(
            tenant_id=self.tenant.id,
            operational_site_id=self.obra.id,
            category="MATERIAL",
            reference_date=today,
        )
        self.assertIsNotNone(opened)
        self.assertIn("3x em 14 dias", opened.title)

    def test_escalate_requires_outside_local_control(self):
        with self.app.test_request_context():
            g.tenant_id = self.tenant.id
            service = KaizenService()
            blocked = service.create_ticket({"title": "Causa local"})
            service.save_five_whys(
                str(blocked.id),
                {"root_cause": "Falta de escala interna", "within_local_control": True},
            )
            with self.assertRaises(ValueError) as local_control:
                service.escalate_to_sprint(str(blocked.id), {"paneldx_domain": "Processos"})
            self.assertEqual(
                str(local_control.exception),
                "A causa está sob controle da unidade: padronize localmente.",
            )

            unanswered = service.create_ticket({"title": "Causa sem resposta"})
            service.save_five_whys(
                str(unanswered.id),
                {"root_cause": "Ainda sem decisão", "within_local_control": None},
            )
            with self.assertRaises(ValueError) as missing:
                service.escalate_to_sprint(str(unanswered.id), {"paneldx_domain": "Processos"})
            self.assertEqual(
                str(missing.exception),
                "Responda se a causa está sob controle da unidade antes de escalar.",
            )

            allowed = service.create_ticket({"title": "Causa fora da escola"})
            service.save_five_whys(
                str(allowed.id),
                {"root_cause": "A rede não envia professor", "within_local_control": False},
            )
            result = service.escalate_to_sprint(
                str(allowed.id), {"paneldx_domain": "Processos"}
            )
            self.assertTrue(result["ticket"]["is_escalated"])
            self.assertEqual(result["sprint"]["paneldx_domain"], "Processos")

    def test_point_is_unique(self):
        first, created = ensure_gemba_point(
            tenant_id=self.tenant.id,
            operational_site_id=self.site.id,
            kind="turma",
            name="8º B",
        )
        second, again = ensure_gemba_point(
            tenant_id=self.tenant.id,
            operational_site_id=self.site.id,
            kind="turma",
            name="8º b",
        )
        self.assertTrue(created)
        self.assertFalse(again)
        self.assertEqual(first.id, second.id)
        self.assertEqual(normalize_point_key("Turma Á"), normalize_point_key("turma a"))
        self.assertEqual(
            GembaPoint.query.filter_by(operational_site_id=self.site.id, kind="turma").count(),
            1,
        )

    def test_resolve_gemba_profile(self):
        education = resolve_gemba_profile("Educacao")
        construction = resolve_gemba_profile("Construcao")
        self.assertEqual(education["level"], "point")
        self.assertEqual(education["point_kind"], "turma")
        self.assertEqual(education["control_unit_label"], "escola")
        self.assertEqual(
            education["recurrence"],
            {"threshold": 2, "window_days": 7, "scope": "point_any"},
        )
        self.assertEqual(construction["level"], "site")
        self.assertEqual(construction["control_unit_label"], "canteiro")
        self.assertEqual(
            construction["recurrence"],
            {"threshold": 3, "window_days": 14, "scope": "site_category"},
        )
        self.assertIsNone(resolve_gemba_profile("Telecom"))

        framework = Framework(id=_FRAMEWORK_ID, name="P45 Gemba", is_active=True)
        db.session.add(framework)
        db.session.commit()
        try:
            plain = update_field_operations_profile(
                _FRAMEWORK_ID,
                {"industry_type": "Educacao", "satellite_type": "inove4us"},
            )
            self.assertEqual(plain["gemba"]["recurrence"]["window_days"], 7)
            saved = update_field_operations_profile(
                _FRAMEWORK_ID,
                {
                    "industry_type": "Educacao",
                    "satellite_type": "inove4us",
                    "gemba": {
                        "level": "point",
                        "point_kind": "turma",
                        "recurrence": {
                            "threshold": 4,
                            "window_days": 9,
                            "scope": "point_any",
                        },
                    },
                },
            )
            self.assertEqual(saved["gemba"]["recurrence"]["threshold"], 4)
            self.assertEqual(resolve_gemba_profile("Educacao")["recurrence"]["window_days"], 9)
            loaded = get_field_operations_profile(_FRAMEWORK_ID)
            self.assertEqual(loaded["gemba"]["point_label"], "Turma")
            with self.assertRaises(ValueError):
                update_field_operations_profile(
                    _FRAMEWORK_ID,
                    {
                        "industry_type": "Educacao",
                        "gemba": {"level": "point", "point_kind": "turma"},
                    },
                )
        finally:
            self._delete_framework()
            db.session.commit()
        self.assertEqual(resolve_gemba_profile("Educacao")["recurrence"]["window_days"], 7)

    def test_saved_window_changes_the_rule(self):
        framework = Framework(id=_FRAMEWORK_ID, name="P45 Janela", is_active=True)
        db.session.add(framework)
        db.session.commit()
        try:
            update_field_operations_profile(
                _FRAMEWORK_ID,
                {
                    "industry_type": "Educacao",
                    "satellite_type": "inove4us",
                    "gemba": {
                        "level": "point",
                        "point_kind": "turma",
                        "recurrence": {
                            "threshold": 2,
                            "window_days": 10,
                            "scope": "point_any",
                        },
                    },
                },
            )
            point = self._point("8º B")
            self._ingest(point, date.today() - timedelta(days=8))
            result = self._ingest(point, date.today())
            self.assertEqual(len(result.tickets), 1)
            self.assertIn("10 dias", result.tickets[0].title)
        finally:
            self._delete_framework()
            db.session.commit()

        other = self._point("9º C")
        self._ingest(other, date.today() - timedelta(days=8))
        result = self._ingest(other, date.today())
        self.assertEqual(result.tickets, [])

    def _point(self, name: str) -> GembaPoint:
        point, _created = ensure_gemba_point(
            tenant_id=self.tenant.id,
            operational_site_id=self.site.id,
            kind="turma",
            name=name,
        )
        db.session.commit()
        return point

    def _ingest(self, point: GembaPoint, day: date, severity: str | None = None):
        payload = {
            "tenant_id": str(self.tenant.id),
            "operational_site_id": str(self.site.id),
            "gemba_point_id": str(point.id),
            "event_date": day.isoformat(),
            "ocorrencia_tipo": "substituicao",
            "turma_nome": point.name,
            "disciplina_nome": "Matemática",
            "professor_nome": "Prof. A",
            "title": f"Substituição — {point.name}",
            "description": "Professor ausente.",
        }
        if severity:
            payload["severity"] = severity
        return GembaIngestionService().ingest_inove_event(payload)

    def _obra_restriction(self, day: date) -> Restriction:
        row = Restriction(
            tenant_id=self.tenant.id,
            category="MATERIAL",
            title="Falta de material",
            operational_site_id=self.obra.id,
            occurrence_date=day,
        )
        db.session.add(row)
        db.session.flush()
        return row

    def _tickets(self) -> list[KaizenTicket]:
        return KaizenTicket.query.filter_by(tenant_id=self.tenant.id).all()

    def _ticket_count(self) -> int:
        return KaizenTicket.query.filter_by(tenant_id=self.tenant.id).count()

    def _restriction_count(self, point: GembaPoint) -> int:
        return Restriction.query.filter_by(gemba_point_id=point.id).count()

    def _purge(self) -> None:
        tenant_id = self.tenant.id
        NonConformity.query.filter_by(tenant_id=tenant_id).delete(synchronize_session=False)
        TdSprint.query.filter_by(tenant_id=tenant_id).delete(synchronize_session=False)
        Restriction.query.filter_by(tenant_id=tenant_id).delete(synchronize_session=False)
        KaizenTicket.query.filter_by(tenant_id=tenant_id).delete(synchronize_session=False)
        GembaEvent.query.filter_by(tenant_id=tenant_id).delete(synchronize_session=False)
        GembaPoint.query.filter_by(tenant_id=tenant_id).delete(synchronize_session=False)
        OperationalSite.query.filter_by(tenant_id=tenant_id).delete(synchronize_session=False)
        tenant = db.session.get(Tenant, tenant_id)
        if tenant is not None:
            db.session.delete(tenant)

    @staticmethod
    def _delete_framework() -> None:
        framework = db.session.get(Framework, _FRAMEWORK_ID)
        if framework is not None:
            db.session.delete(framework)
            db.session.flush()


if __name__ == "__main__":
    unittest.main()
