"""Nomes neutros e leitura dos nomes antigos."""

from __future__ import annotations

import unittest
import uuid

from flask import g

from app import create_app
from app.core.area_tematica_migration import migrate_sprint_area_tematica
from app.core.td_constants import read_area_tematica
from app.data.legacy_framework_loader import (
    LEGACY_METHODOLOGY_SCHEMA,
    METHODOLOGY_SCHEMA,
    build_full_methodology_document,
    methodology_schema_accepted,
)
from app.database.models import Framework, FrameworkBlock, Tenant, TenantUser, User, db
from app.models.td_models import TdPlan, TdSprint
from app.services.framework_taxonomy_service import import_taxonomy_from_methodology_document
from app.services.td_service import TdService


class AreaTematicaCompatTests(unittest.TestCase):
    def test_reads_old_and_new_field_names(self):
        self.assertEqual(read_area_tematica({"area_tematica": "Dados"}), "Dados")
        self.assertEqual(read_area_tematica({"paneldx_domain": "Cultura"}), "Cultura")
        self.assertEqual(
            read_area_tematica({"area_tematica": "Processos", "paneldx_domain": "Dados"}),
            "Processos",
        )

    def test_methodology_schema_accepts_old_name(self):
        self.assertEqual(build_full_methodology_document()["schema"], METHODOLOGY_SCHEMA)
        self.assertTrue(methodology_schema_accepted(LEGACY_METHODOLOGY_SCHEMA))
        self.assertTrue(methodology_schema_accepted(METHODOLOGY_SCHEMA))
        self.assertFalse(methodology_schema_accepted("outro"))


class AreaTematicaPlanTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = create_app()

    def test_old_plan_payload_and_idempotent_migration(self):
        with self.app.app_context():
            first = migrate_sprint_area_tematica()
            second = migrate_sprint_area_tematica()
            self.assertEqual(second["renamed"], 0)
            self.assertGreaterEqual(first["rows"], 0)

            membership = TenantUser.query.filter_by(role="sysadmin").first()
            self.assertIsNotNone(membership)
            user = db.session.get(User, membership.user_id)
            tenant = db.session.get(Tenant, membership.tenant_id)
            framework = db.session.get(Framework, "educacao-v1")
            self.assertIsNotNone(user)
            self.assertIsNotNone(tenant)
            self.assertIsNotNone(framework)

            g.tenant_id = tenant.id
            g.user_id = user.id
            g.role = membership.role

            plan = TdPlan.query.filter_by(tenant_id=tenant.id, is_active=True).first()
            if plan is None:
                plan = TdPlan(tenant_id=tenant.id, is_active=True)
                db.session.add(plan)
                db.session.commit()

            from app.core.tenant_framework_resolver import resolve_framework_for_tenant

            active = resolve_framework_for_tenant(tenant.id)
            self.assertIsNotNone(active)
            block = FrameworkBlock.query.filter_by(framework_id=active.id).first()
            self.assertIsNotNone(block)

            sprint = TdService().create_sprint(
                {
                    "title": "Plano antigo ainda lê a área",
                    "paneldx_domain": "Processos",
                    "origin_type": "baseline",
                    "plan_id": str(plan.id),
                    "framework_block_id": str(block.id),
                }
            )
            stored = db.session.get(TdSprint, sprint.id)
            self.assertEqual(stored.area_tematica, "Processos")
            self.assertEqual(stored.to_dict()["area_tematica"], "Processos")
            self.assertNotIn("paneldx_domain", stored.to_dict())
            db.session.delete(stored)
            db.session.commit()

            framework_id = f"compat-{uuid.uuid4().hex[:8]}"
            db.session.add(
                Framework(
                    id=framework_id,
                    name="Compatibilidade",
                    industry="Educacao",
                    is_active=True,
                )
            )
            db.session.commit()
            old_doc = build_full_methodology_document()
            old_doc["schema"] = LEGACY_METHODOLOGY_SCHEMA
            counts = import_taxonomy_from_methodology_document(framework_id, old_doc)
            self.assertGreater(counts["dimensions"], 0)
