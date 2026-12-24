"""O snapshot legado reproduz o catálogo que antes vinha do banco."""

from __future__ import annotations

import hashlib
import json
import os
import unittest
from pathlib import Path

from app import create_app
from app.data.legacy_framework_loader import (
    build_full_methodology_document,
    load_full_taxonomy_from_legacy,
    load_la_methodology_structure,
    load_universal_methodology_structure,
)
from app.data.legacy_quest_loader import (
    load_education_framework_questions,
    load_universal_assessment_items,
)
from app.data.legacy_snapshot import SNAPSHOT_DIR
from app.database.models import Framework, TenantUser, User, db

BACKEND = Path(__file__).resolve().parents[1]
REPO = BACKEND.parent


def _digest(payload) -> str:
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True, default=str)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


class LegacySnapshotTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.pop("LEGACY_QUEST_DATABASE_URL", None)
        cls.app = create_app()
        os.environ.pop("LEGACY_QUEST_DATABASE_URL", None)
        cls.client = cls.app.test_client()

    def test_manifest_matches_files(self):
        manifest = json.loads((SNAPSHOT_DIR / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["origin"]["database"], "LeAction_SysF")
        for table, meta in manifest["files"].items():
            path = SNAPSHOT_DIR / meta["file"]
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            rows = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(digest, meta["sha256"], table)
            self.assertEqual(len(rows), meta["rows"], table)

    def test_loader_hashes_match_legacy_database(self):
        universal = load_universal_assessment_items(for_new_framework=True)
        education, source = load_education_framework_questions()
        self.assertEqual(len(universal), 73)
        self.assertTrue(universal[0].get("rubric_grades"))
        self.assertEqual(_digest(universal), "468502fa5dd1f25d")
        self.assertEqual(source, "legacy")
        self.assertEqual(len(education), 162)
        self.assertEqual(_digest(education), "c8961424d1f28221")
        self.assertEqual(_digest(load_universal_methodology_structure()), "1b1eff4405e99eab")
        self.assertEqual(_digest(load_la_methodology_structure()), "ab0eb5e76a8cd136")
        self.assertEqual(_digest(build_full_methodology_document()), "e19cebf3a7ee7552")
        taxonomy = load_full_taxonomy_from_legacy()
        self.assertEqual(len(taxonomy["dimensions"]), 5)
        self.assertEqual(len(taxonomy["domains"]), 9)
        self.assertEqual(len(taxonomy["blocks"]), 105)
        self.assertEqual(len(taxonomy["deliverables"]), 103)

    def test_methodology_route_without_legacy_url(self):
        with self.app.app_context():
            membership = TenantUser.query.filter_by(role="sysadmin").first()
            self.assertIsNotNone(membership)
            user = db.session.get(User, membership.user_id)
            framework = db.session.get(Framework, "educacao-v1")
            self.assertIsNotNone(framework)
            headers = {"X-User-ID": str(user.id)}

        stored = self.client.get(
            "/api/framework/educacao-v1/methodology-document",
            headers=headers,
        )
        live = self.client.post(
            "/api/framework/methodology-document",
            headers=headers,
            json={},
        )
        persisted = self.client.post(
            "/api/framework/methodology-document",
            headers=headers,
            json={"framework_id": "educacao-v1"},
        )
        taxonomy = self.client.get(
            "/api/framework/educacao-v1/taxonomy",
            headers=headers,
        )
        self.assertEqual(stored.status_code, 200)
        self.assertEqual(live.status_code, 200)
        self.assertEqual(persisted.status_code, 200)
        self.assertEqual(taxonomy.status_code, 200)
        self.assertEqual(_digest(stored.get_json()), "06cfd1711ec4fac3")
        self.assertEqual(_digest(live.get_json()), "60cd59a492e6edf4")
        self.assertEqual(_digest(persisted.get_json()), "d9816d93d5fc8033")
        self.assertEqual(_digest(taxonomy.get_json()), "c041ef12a909dcaa")

    def test_application_loaders_do_not_read_legacy_url(self):
        quest = (BACKEND / "app" / "data" / "legacy_quest_loader.py").read_text(encoding="utf-8")
        framework = (BACKEND / "app" / "data" / "legacy_framework_loader.py").read_text(encoding="utf-8")
        self.assertNotIn("LEGACY_QUEST_DATABASE_URL", quest)
        self.assertNotIn("LEGACY_QUEST_DATABASE_URL", framework)
        self.assertNotIn("psycopg2", quest)
        self.assertNotIn("psycopg2", framework)


class FixedPasswordTests(unittest.TestCase):
    def test_fixed_demo_password_is_absent(self):
        needle = "Panel" + "DX1!"
        roots = [
            BACKEND / "app",
            BACKEND / "scripts",
            REPO / "frontend" / "src",
            REPO / "frontend" / "public",
        ]
        hits = []
        for root in roots:
            for path in root.rglob("*"):
                if path.suffix.lower() not in {".py", ".js", ".jsx", ".html"}:
                    continue
                text = path.read_text(encoding="utf-8", errors="replace")
                if needle in text:
                    hits.append(str(path.relative_to(REPO)))
        self.assertEqual(hits, [])

    def test_rbac_has_no_demo_paneldx_accounts(self):
        text = (REPO / "frontend" / "src" / "config" / "rbac.js").read_text(encoding="utf-8")
        self.assertNotIn("paneldx.com.br", text)
        self.assertNotIn("Panel" + "DX1!", text)
