"""Referência do setor: baseline imutável, percentis e privacidade da escola."""

from __future__ import annotations

import hashlib
import json
import unittest
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app import create_app
from app.core.dev_users import DEV_LEAD_CONSTRUCAO_TENANT_ID, DEV_LEAD_TENANT_ID, DEV_TEAM_TENANT_ID
from app.database.models import AssessmentSubmission, Framework, Tenant, TenantUser, User, db
from app.models.sector_benchmark_models import (
    SectorBenchmarkBaseline,
    SectorBenchmarkCell,
    SectorBenchmarkPrior,
    SectorBenchmarkSnapshot,
)
from app.services.sector_benchmark import (
    DATA_DIR,
    SHA_FILE,
    cell_starts_for_sector,
    eligible_latest_submissions,
    file_sha256,
    load_original_refb,
    published_median,
    recalculate_framework,
    reference_for_viewer,
    restore_prior,
    summarize,
    tenant_is_demo_seed,
)


class SectorBenchmarkMathTests(unittest.TestCase):
    def test_percentiles_and_blend(self):
        stats = summarize([1, 2, 3, 4])
        self.assertEqual(stats["n"], 4)
        self.assertAlmostEqual(stats["mean"], 2.5)
        self.assertAlmostEqual(stats["p25"], 1.75)
        self.assertAlmostEqual(stats["p50"], 2.5)
        self.assertAlmostEqual(stats["p75"], 3.25)
        self.assertAlmostEqual(stats["std"], 1.118033988749895)
        self.assertEqual(published_median(2, None, 0, 5), 2)
        self.assertAlmostEqual(published_median(2, 4, 100, 5), 410 / 105)
        single = summarize([3])
        self.assertEqual(single["std"], 0)
        self.assertEqual(single["p50"], 3)

    def test_sector_without_rows_uses_education_without_copying(self):
        rows = load_original_refb()
        education, education_fallback = cell_starts_for_sector(rows, "Educação")
        telecom, telecom_fallback = cell_starts_for_sector(rows, "telecomunicações")
        construcao, construcao_fallback = cell_starts_for_sector(rows, "construção")
        self.assertFalse(education_fallback)
        self.assertTrue(telecom_fallback)
        self.assertTrue(construcao_fallback)
        self.assertEqual(education, telecom)
        self.assertEqual(education, construcao)
        self.assertEqual(len(rows), 45)
        self.assertEqual(len({row["id_refb"] for row in rows}), 45)
        self.assertEqual(len({(row["id_dime"], row["id_doma"]) for row in rows}), 45)
        self.assertAlmostEqual(education[("SV", "ds")], 1.75)

    def test_several_movements_average_the_midpoints(self):
        rows = [
            {"setr_refb": "Educação", "dimension_key": "SV", "domain_key": "ds", "lower": 1.5, "upper": 2.0},
            {"setr_refb": "Educação", "dimension_key": "SV", "domain_key": "ds", "lower": 2.0, "upper": 3.0},
        ]
        starts, fallback = cell_starts_for_sector(rows, "Educação")
        self.assertFalse(fallback)
        self.assertAlmostEqual(starts[("SV", "ds")], 2.125)

    def test_formation_hides_peers_and_leave_one_out(self):
        viewer = uuid.uuid4()
        peer = uuid.uuid4()
        hidden = reference_for_viewer({viewer: 3.0, peer: 9.87}, viewer, 3.0, 1.75, 5)
        self.assertEqual(hidden["kind"], "inicial")
        self.assertEqual(hidden["value"], 1.75)
        self.assertEqual(hidden["label"].startswith("Referencial inicial (PanelDX)"), True)
        self.assertIn("2 de 5", hidden["formation"])
        blob = json.dumps(hidden)
        self.assertNotIn("9.87", blob)
        self.assertNotIn(str(peer), blob)

        ids = [uuid.uuid4() for _ in range(6)]
        values = {ids[index]: float(index + 1) for index in range(5)}
        values[ids[5]] = 10.0
        shown = reference_for_viewer(values, ids[5], 10.0, 2.0, 5)
        self.assertEqual(shown["kind"], "setor")
        self.assertEqual(shown["n"], 5)
        self.assertAlmostEqual(shown["p50"], 3.0)
        self.assertAlmostEqual(shown["published_median"], 2.5)
        self.assertEqual(shown["position"], "acima de 3 em cada 4 escolas")
        self.assertNotIn("10.0", json.dumps(shown))

        low = reference_for_viewer(values, ids[0], 1.0, 2.0, 5)
        self.assertEqual(low["position"], "abaixo de 3 em cada 4 escolas")
        middle = reference_for_viewer(values, ids[2], 3.0, 2.0, 5)
        self.assertEqual(middle["position"], "no meio")

        tight = {uuid.uuid4(): float(index) for index in range(4)}
        tight[viewer] = 3.0
        formed = reference_for_viewer(tight, viewer, 3.0, 1.75, 5)
        self.assertEqual(formed["kind"], "inicial")
        self.assertIn("5 de 5", formed["formation"])

    def test_original_files_match_sha256(self):
        lines = [line for line in SHA_FILE.read_text(encoding="utf-8").splitlines() if line.strip()]
        self.assertGreaterEqual(len(lines), 4)
        for line in lines:
            digest, name = line.split()
            path = DATA_DIR / name
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), digest)
            self.assertEqual(file_sha256(path), digest)

    def test_demo_seed_criterion(self):
        self.assertTrue(tenant_is_demo_seed(DEV_TEAM_TENANT_ID, "Equipe Chamelleon (Dev)"))
        self.assertTrue(tenant_is_demo_seed(DEV_LEAD_TENANT_ID, "qualquer"))
        self.assertTrue(tenant_is_demo_seed(DEV_LEAD_CONSTRUCAO_TENANT_ID, "Engenharia Demo (Dev)"))
        self.assertTrue(tenant_is_demo_seed(uuid.uuid4(), "Telecom Norte (MVP)"))
        self.assertFalse(tenant_is_demo_seed(uuid.uuid4(), "Escola Homologacao Leaction"))
        self.assertFalse(tenant_is_demo_seed(uuid.uuid4(), "Empresa Teste"))


class SectorBenchmarkDbTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = create_app()
        cls.framework_id = f"bench-{uuid.uuid4().hex[:8]}"
        cls.other_id = f"outro-{uuid.uuid4().hex[:8]}"
        cls.tenant_in = uuid.uuid4()
        cls.tenant_out = uuid.uuid4()
        cls.tenant_other = uuid.uuid4()
        cls.user_in = uuid.uuid4()
        cls.user_out = uuid.uuid4()
        cls.user_other = uuid.uuid4()
        suffix = uuid.uuid4().hex[:8]
        now = datetime.now(timezone.utc)
        with cls.app.app_context():
            db.session.add_all(
                [
                    Framework(id=cls.framework_id, name="Bench teste", industry="telecom", is_active=True),
                    Framework(id=cls.other_id, name="Outro teste", industry="educação", is_active=True),
                    Tenant(id=cls.tenant_in, name=f"Escola entra {suffix}", include_in_benchmark=True),
                    Tenant(id=cls.tenant_out, name=f"Escola fora {suffix}", include_in_benchmark=False),
                    Tenant(id=cls.tenant_other, name=f"Escola outro fw {suffix}", include_in_benchmark=True),
                    User(id=cls.user_in, name="Entra", email=f"bench-in-{suffix}@example.com"),
                    User(id=cls.user_out, name="Fora", email=f"bench-out-{suffix}@example.com"),
                    User(id=cls.user_other, name="Outro", email=f"bench-other-{suffix}@example.com"),
                ]
            )
            db.session.flush()
            db.session.add_all(
                [
                    TenantUser(tenant_id=cls.tenant_in, user_id=cls.user_in, role="led"),
                    AssessmentSubmission(
                        tenant_id=cls.tenant_in,
                        user_id=cls.user_in,
                        framework_id=cls.framework_id,
                        status="completed",
                        pdim_pres={"1": 1.0},
                        created_at=now - timedelta(days=2),
                    ),
                    AssessmentSubmission(
                        tenant_id=cls.tenant_in,
                        user_id=cls.user_in,
                        framework_id=cls.framework_id,
                        status="completed",
                        pdim_pres={"1": 4.0},
                        created_at=now - timedelta(days=1),
                    ),
                    AssessmentSubmission(
                        tenant_id=cls.tenant_in,
                        user_id=cls.user_in,
                        framework_id=cls.other_id,
                        status="completed",
                        pdim_pres={"1": 9.0},
                        created_at=now,
                    ),
                    AssessmentSubmission(
                        tenant_id=cls.tenant_out,
                        user_id=cls.user_out,
                        framework_id=cls.other_id,
                        status="completed",
                        pdim_pres={"1": 5.0},
                        created_at=now,
                    ),
                    AssessmentSubmission(
                        tenant_id=cls.tenant_other,
                        user_id=cls.user_other,
                        framework_id=cls.other_id,
                        status="completed",
                        pdim_pres={"1": 8.0},
                        created_at=now - timedelta(days=3),
                    ),
                    AssessmentSubmission(
                        tenant_id=cls.tenant_other,
                        user_id=cls.user_other,
                        framework_id=cls.other_id,
                        status="completed",
                        pdim_pres={"1": 2.0},
                        created_at=now,
                    ),
                    AssessmentSubmission(
                        tenant_id=cls.tenant_other,
                        user_id=cls.user_other,
                        framework_id=cls.framework_id,
                        status="in_progress",
                        pdim_pres={"1": 5.0},
                        created_at=now,
                    ),
                ]
            )
            db.session.commit()

    @classmethod
    def tearDownClass(cls):
        with cls.app.app_context():
            snapshot_ids = [
                row[0]
                for row in db.session.query(SectorBenchmarkSnapshot.id)
                .filter(SectorBenchmarkSnapshot.framework_id.in_([cls.framework_id, cls.other_id]))
                .all()
            ]
            if snapshot_ids:
                SectorBenchmarkCell.query.filter(SectorBenchmarkCell.snapshot_id.in_(snapshot_ids)).delete(
                    synchronize_session=False
                )
                SectorBenchmarkSnapshot.query.filter(SectorBenchmarkSnapshot.id.in_(snapshot_ids)).delete(
                    synchronize_session=False
                )
            SectorBenchmarkPrior.query.filter(
                SectorBenchmarkPrior.framework_id.in_([cls.framework_id, cls.other_id])
            ).delete(synchronize_session=False)
            AssessmentSubmission.query.filter(
                AssessmentSubmission.tenant_id.in_([cls.tenant_in, cls.tenant_out, cls.tenant_other])
            ).delete(synchronize_session=False)
            TenantUser.query.filter(
                TenantUser.tenant_id.in_([cls.tenant_in, cls.tenant_out, cls.tenant_other])
            ).delete(synchronize_session=False)
            User.query.filter(User.id.in_([cls.user_in, cls.user_out, cls.user_other])).delete(
                synchronize_session=False
            )
            Tenant.query.filter(Tenant.id.in_([cls.tenant_in, cls.tenant_out, cls.tenant_other])).delete(
                synchronize_session=False
            )
            Framework.query.filter(Framework.id.in_([cls.framework_id, cls.other_id])).delete(
                synchronize_session=False
            )
            db.session.commit()

    def test_eligibility_uses_latest_completed_of_the_same_framework(self):
        with self.app.app_context():
            chosen = eligible_latest_submissions(self.other_id)
            by_tenant = {row.tenant_id: row for row in chosen}
            self.assertIn(self.tenant_other, by_tenant)
            self.assertNotIn(self.tenant_out, by_tenant)
            self.assertEqual(by_tenant[self.tenant_other].pdim_pres["1"], 2.0)
            self.assertEqual(by_tenant[self.tenant_in].pdim_pres["1"], 9.0)
            self.assertEqual(eligible_latest_submissions(self.framework_id), [])

    def test_baseline_refuses_update_and_delete(self):
        with self.app.app_context():
            before = db.session.query(SectorBenchmarkBaseline).count()
            self.assertEqual(before, 45)
            original = db.session.get(SectorBenchmarkBaseline, 1).grad_refb
            for statement in (
                "UPDATE sector_benchmark_baseline SET id_movi = id_movi WHERE id_refb = 1",
                "DELETE FROM sector_benchmark_baseline WHERE id_refb = 1",
            ):
                with self.assertRaises(DBAPIError):
                    db.session.execute(text(statement))
                    db.session.commit()
                db.session.rollback()
            self.assertEqual(db.session.get(SectorBenchmarkBaseline, 1).grad_refb, original)
            self.assertEqual(db.session.query(SectorBenchmarkBaseline).count(), 45)

    def test_prior_is_a_new_row_and_snapshot_does_not_rewrite_the_previous(self):
        with self.app.app_context():
            original = db.session.get(SectorBenchmarkBaseline, 1).grad_refb
            created = restore_prior(self.framework_id, "SV", "ds", None)
            self.assertEqual(db.session.get(SectorBenchmarkBaseline, 1).grad_refb, original)
            prior = db.session.get(SectorBenchmarkPrior, uuid.UUID(created["id"]))
            self.assertEqual(prior.note, "Voltar ao original")
            self.assertEqual(db.session.query(SectorBenchmarkPrior).filter_by(id=prior.id).count(), 1)

            submission = (
                AssessmentSubmission.query.filter_by(tenant_id=self.tenant_other, framework_id=self.other_id)
                .order_by(AssessmentSubmission.created_at.desc())
                .first()
            )
            first = recalculate_framework(self.other_id, trigger="manual", commit=True)
            cells = SectorBenchmarkCell.query.filter_by(
                snapshot_id=uuid.UUID(first["snapshot_id"]), dimension_key="SV"
            ).all()
            dimension_cells = [row for row in cells if row.domain_key is None]
            self.assertEqual(len(dimension_cells), 1, [row.domain_key for row in cells])
            cell = dimension_cells[0]
            published = cell.published_median
            submission.pdim_pres = {"1": 1.0}
            db.session.commit()
            second = recalculate_framework(self.other_id, trigger="manual", commit=True)
            db.session.expire_all()
            again = db.session.get(SectorBenchmarkCell, cell.id)
            self.assertEqual(again.published_median, published)
            self.assertNotEqual(first["snapshot_id"], second["snapshot_id"])

    def test_known_demo_tenants_stay_out_when_present(self):
        with self.app.app_context():
            for tenant_id in (DEV_TEAM_TENANT_ID, DEV_LEAD_TENANT_ID, DEV_LEAD_CONSTRUCAO_TENANT_ID):
                tenant = db.session.get(Tenant, tenant_id)
                if tenant is None:
                    continue
                self.assertFalse(tenant.include_in_benchmark, tenant.name)
