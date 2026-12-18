"""As perguntas 92–99 ficam no domínio do texto. A urgência e os outros setores não mudam."""

from __future__ import annotations

import copy
import gzip
import json
import unittest
from types import SimpleNamespace

from app import create_app
from app.data.catalog_fixes.sv_domains_2026_12 import (
    PRESENT_ANCHORS,
    PRESENT_TARGETS,
    URGENCY_EXPECTED,
    apply_sv_domain_fix,
    assert_catalog_matches,
    education_bundle_path,
    present_axis,
)
from app.database.models import AssessmentItem, AssessmentSubmission, db
from app.services.education_pairs import CATALOG_PAIRED, items_for_submission


class SharedVisionDomainTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = create_app()
        cls.ctx = cls.app.app_context()
        cls.ctx.push()

    @classmethod
    def tearDownClass(cls):
        cls.ctx.pop()

    def test_present_questions_follow_the_text(self):
        assert_catalog_matches()
        items = {
            item.legacy_id_ques: item
            for item in AssessmentItem.query.filter_by(framework_id="educacao-v1").all()
        }
        for legacy_id, (doma, domain_key) in PRESENT_TARGETS.items():
            item = items[legacy_id]
            meta = item.item_metadata or {}
            self.assertIn(PRESENT_ANCHORS[legacy_id].casefold(), item.question_text.casefold())
            self.assertEqual(meta.get("domain_key"), domain_key)
            self.assertEqual(meta.get("legacy_id_doma"), doma)
            self.assertEqual(item.axis, present_axis(domain_key))
            history = meta.get("domain_correction") or {}
            self.assertNotEqual(history.get("domain_key_antes"), domain_key)
        kept = items[91]
        self.assertEqual((kept.item_metadata or {}).get("domain_key"), "ds")
        self.assertNotIn("domain_correction", kept.item_metadata or {})

    def test_urgency_stays_where_it_was(self):
        items = {
            item.legacy_id_ques: item
            for item in AssessmentItem.query.filter_by(framework_id="educacao-v1").all()
        }
        for legacy_id, (doma, domain_key) in URGENCY_EXPECTED.items():
            meta = items[legacy_id].item_metadata or {}
            self.assertEqual(meta.get("domain_key"), domain_key)
            self.assertEqual(meta.get("legacy_id_doma"), doma)
            self.assertNotIn("domain_correction", meta)

    def test_pairs_are_one_to_one_and_education_has_ninety_questions(self):
        items = AssessmentItem.query.filter_by(framework_id="educacao-v1").all()
        active = items_for_submission(
            SimpleNamespace(framework_id="educacao-v1", catalog_version=CATALOG_PAIRED),
            items,
        )
        self.assertEqual(len(active), 90)
        by_legacy = {item.legacy_id_ques: item for item in items}
        for number in range(1, 10):
            self.assertEqual((by_legacy[number].item_metadata or {}).get("superseded_by"), 90 + number)
            self.assertNotIn("superseded_by", by_legacy[90 + number].item_metadata or {})

    def test_construction_and_telecom_do_not_have_these_questions(self):
        watched = set(PRESENT_TARGETS) | set(URGENCY_EXPECTED)
        for framework_id in ("construcao-civil-v1", "telecomunicacoes-v1"):
            rows = AssessmentItem.query.filter_by(framework_id=framework_id).all()
            self.assertEqual(len(rows), 90)
            found = [row.legacy_id_ques for row in rows if row.legacy_id_ques in watched]
            self.assertEqual(found, [])
            self.assertFalse(any((row.item_metadata or {}).get("domain_correction") for row in rows))

    def test_second_apply_keeps_the_original_history(self):
        item = AssessmentItem.query.filter_by(framework_id="educacao-v1", legacy_id_ques=92).one()
        before = copy.deepcopy(item.item_metadata)
        report = apply_sv_domain_fix()
        db.session.refresh(item)
        self.assertEqual(report["changed"], [])
        self.assertEqual(report["unchanged"], 8)
        self.assertEqual(item.item_metadata, before)

    def test_a_reseed_of_the_wrong_domain_is_corrected_without_replacing_history(self):
        item = AssessmentItem.query.filter_by(framework_id="educacao-v1", legacy_id_ques=92).one()
        original_meta = copy.deepcopy(item.item_metadata)
        original_axis = item.axis
        original_before = original_meta["domain_correction"]["domain_key_antes"]
        try:
            meta = dict(original_meta)
            meta["domain_key"] = "dc"
            meta["legacy_id_doma"] = 4
            meta["domain_name"] = "Cultura de Dados"
            item.item_metadata = meta
            item.axis = present_axis("dc")
            db.session.commit()
            report = apply_sv_domain_fix()
            db.session.refresh(item)
            self.assertEqual(len(report["changed"]), 1)
            self.assertEqual(item.item_metadata["domain_key"], "bm")
            self.assertEqual(item.item_metadata["domain_correction"]["domain_key_antes"], original_before)
            wiped = dict(item.item_metadata)
            wiped.pop("domain_correction", None)
            wiped["domain_key"] = "ic"
            wiped["legacy_id_doma"] = 3
            item.item_metadata = wiped
            item.axis = present_axis("ic")
            db.session.commit()
            seeded = apply_sv_domain_fix()
            db.session.refresh(item)
            self.assertEqual(len(seeded["changed"]), 1)
            self.assertEqual(item.item_metadata["domain_key"], "bm")
            self.assertEqual(item.item_metadata["domain_correction"]["domain_key_antes"], "ic")
            again = apply_sv_domain_fix()
            db.session.refresh(item)
            self.assertEqual(again["changed"], [])
            self.assertEqual(item.item_metadata["domain_correction"]["domain_key_antes"], "ic")
        finally:
            item.item_metadata = original_meta
            item.axis = original_axis
            db.session.commit()

    def test_completed_round_keeps_the_stored_score(self):
        submission = (
            AssessmentSubmission.query.filter_by(framework_id="educacao-v1", status="completed")
            .order_by(AssessmentSubmission.created_at.asc())
            .first()
        )
        self.assertIsNotNone(submission)
        score = submission.pgen_pres
        self.assertIsNone(submission.catalog_version)
        apply_sv_domain_fix()
        db.session.refresh(submission)
        self.assertEqual(submission.pgen_pres, score)
        self.assertIsNone(submission.catalog_version)

    def test_bundle_has_the_corrected_domain_and_no_local_history(self):
        with gzip.open(education_bundle_path(), "rt", encoding="utf-8") as handle:
            bundle = json.load(handle)
        by_legacy = {row["legacy_id_ques"]: row for row in bundle["assessment_items"]}
        self.assertEqual(by_legacy[92]["item_metadata"]["domain_key"], "bm")
        self.assertEqual(by_legacy[92]["item_metadata"]["legacy_id_doma"], 2)
        self.assertNotIn("domain_correction", by_legacy[92]["item_metadata"])
        self.assertEqual(by_legacy[99]["item_metadata"]["domain_key"], "dm")
        self.assertEqual(by_legacy[127]["item_metadata"]["domain_key"], "ds")
        self.assertEqual(by_legacy[135]["item_metadata"]["domain_key"], "dm")
        self.assertIn("indicadores claros", by_legacy[99]["question_text"].casefold())


if __name__ == "__main__":
    unittest.main()
