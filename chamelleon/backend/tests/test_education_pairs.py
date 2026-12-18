"""Educação responde uma pergunta por par. Construção e telecom ficam como estão."""

from __future__ import annotations

import unittest
from types import SimpleNamespace

from app import create_app
from app.database.models import AssessmentItem, AssessmentResponse, AssessmentSubmission, db
from app.services.diagnostic_scoring_service import responses_to_paneldx_answers
from app.services.education_pairs import (
    CATALOG_PAIRED,
    apply_education_pairs,
    items_for_submission,
    pair_map,
    responses_for_catalog,
)
from app.services.paneldx_maturity_calculator import (
    calculate_scores,
    compute_cell_scores,
    compute_matrix_domain_stats,
)
from app.services.td_framework_gap_service import compute_dimension_domain_gaps


class EducationPairTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = create_app()
        cls.ctx = cls.app.app_context()
        cls.ctx.push()
        apply_education_pairs()

    @classmethod
    def tearDownClass(cls):
        cls.ctx.pop()

    def test_education_answers_ninety_questions(self):
        items = AssessmentItem.query.filter_by(framework_id="educacao-v1").all()
        self.assertEqual(len(items), 162)
        active = items_for_submission(
            SimpleNamespace(framework_id="educacao-v1", catalog_version=CATALOG_PAIRED),
            items,
        )
        legacy = sorted(item.legacy_id_ques for item in active)
        self.assertEqual(len(legacy), 90)
        self.assertEqual(len({(self._cell(item)) for item in items}), 90)
        for number in list(range(28, 37)) + list(range(73, 82)):
            self.assertIn(number, legacy)
        self.assertNotIn(2, legacy)
        self.assertIn(91, legacy)
        self.assertIn(92, legacy)
        self.assertIn(99, legacy)
        self.assertNotIn(1, legacy)
        self.assertIn(121, legacy)
        self.assertIn(157, legacy)
        self.assertNotIn(40, legacy)
        self.assertNotIn(85, legacy)
        marks = pair_map(items)
        for number in range(1, 10):
            self.assertEqual(marks[number], 90 + number)
        self.assertEqual(marks[40], 121)
        self.assertEqual(marks[85], 157)
        self.assertEqual(len(marks), 72)

    def test_construction_and_telecom_stay(self):
        for framework_id, expected in (("construcao-civil-v1", 90), ("telecomunicacoes-v1", 90)):
            items = AssessmentItem.query.filter_by(framework_id=framework_id).all()
            self.assertEqual(len(items), expected)
            self.assertFalse(any((item.item_metadata or {}).get("superseded_by") for item in items))
            self.assertEqual(
                len(items_for_submission(SimpleNamespace(framework_id=framework_id, catalog_version=2), items)),
                expected,
            )

    def test_old_round_keeps_every_answer_and_new_round_uses_the_pair(self):
        items = AssessmentItem.query.filter_by(framework_id="educacao-v1").all()
        by_legacy = {item.legacy_id_ques: item for item in items}
        submission = (
            AssessmentSubmission.query.filter_by(framework_id="educacao-v1", status="completed")
            .order_by(AssessmentSubmission.created_at.asc())
            .first()
        )
        self.assertIsNotNone(submission)
        stored_present = submission.pgen_pres
        responses = AssessmentResponse.query.filter_by(submission_id=submission.id).all()
        old_items = items_for_submission(
            SimpleNamespace(framework_id="educacao-v1", catalog_version=None),
            items,
        )
        new_items = items_for_submission(
            SimpleNamespace(framework_id="educacao-v1", catalog_version=CATALOG_PAIRED),
            items,
        )
        old_answers = responses_to_paneldx_answers(responses_for_catalog(responses, old_items), {i.id: i for i in old_items})
        new_answers = responses_to_paneldx_answers(responses_for_catalog(responses, new_items), {i.id: i for i in new_items})
        _old_dom, old_dim, old_general = calculate_scores([a for a in old_answers if a["prefu_ques"] == "P"])
        _new_dom, new_dim, new_general = calculate_scores([a for a in new_answers if a["prefu_ques"] == "P"])
        self.assertEqual(len(old_items), 162)
        self.assertEqual(len(new_items), 90)
        self.assertNotEqual(new_general, old_general)
        self.assertEqual(old_dim.get("4"), new_dim.get("4"))
        self.assertEqual(stored_present, submission.pgen_pres)

        general = by_legacy[40]
        education = by_legacy[121]
        cell_answers = [
            {"dimension_key": "DA", "domain_key": "dc", "id_doma": 4, "prefu_ques": "P", "grad_ques": 1, "id_ques": "geral"},
            {"dimension_key": "DA", "domain_key": "dc", "id_doma": 4, "prefu_ques": "P", "grad_ques": 4, "id_ques": "edu"},
            {"dimension_key": "DA", "domain_key": "dc", "id_doma": 4, "prefu_ques": "F", "grad_ques": 2, "id_ques": "geral-f"},
            {"dimension_key": "DA", "domain_key": "dc", "id_doma": 4, "prefu_ques": "F", "grad_ques": 5, "id_ques": "edu-f"},
        ]
        both = compute_cell_scores(cell_answers)[0]
        only = compute_cell_scores([row for row in cell_answers if str(row["id_ques"]).startswith("edu")])[0]
        self.assertEqual(both["pres"], 2.5)
        self.assertEqual(only["pres"], 4)
        matrix = compute_matrix_domain_stats(cell_answers)
        self.assertEqual(matrix["4"]["mean_pres"], 2.5)
        paired_matrix = compute_matrix_domain_stats(
            [row for row in cell_answers if str(row["id_ques"]).startswith("edu")]
        )
        self.assertEqual(paired_matrix["4"]["mean_pres"], 4)
        self.assertEqual(general.legacy_id_ques, 40)
        self.assertEqual(education.legacy_id_ques, 121)

    def test_reapply_restores_the_mark_without_deleting_the_question(self):
        item = AssessmentItem.query.filter_by(framework_id="educacao-v1", legacy_id_ques=1).one()
        meta = dict(item.item_metadata or {})
        meta.pop("superseded_by", None)
        item.item_metadata = meta
        db.session.commit()
        result = apply_education_pairs()
        db.session.refresh(item)
        self.assertEqual((item.item_metadata or {}).get("superseded_by"), 91)
        self.assertGreaterEqual(result["marked"], 1)
        self.assertEqual(
            AssessmentItem.query.filter_by(framework_id="educacao-v1").count(),
            162,
        )

    def test_new_round_gap_uses_one_question_and_old_round_does_not_change(self):
        submission = (
            AssessmentSubmission.query.filter_by(framework_id="educacao-v1", status="completed")
            .order_by(AssessmentSubmission.created_at.asc())
            .first()
        )
        original = submission.catalog_version
        score = submission.pgen_pres
        try:
            submission.catalog_version = None
            db.session.flush()
            old_gaps = compute_dimension_domain_gaps(submission, include_non_positive=True)
            submission.catalog_version = CATALOG_PAIRED
            db.session.flush()
            new_gaps = compute_dimension_domain_gaps(submission, include_non_positive=True)
        finally:
            submission.catalog_version = original
            db.session.commit()
        db.session.refresh(submission)
        self.assertEqual(submission.pgen_pres, score)
        old_da = next(row for row in old_gaps if row["legacy_id_dime"] == 5 and row["legacy_id_doma"] == 4)
        new_da = next(row for row in new_gaps if row["legacy_id_dime"] == 5 and row["legacy_id_doma"] == 4)
        self.assertNotEqual(old_da["score_presente"], new_da["score_presente"])

    def _cell(self, item: AssessmentItem) -> tuple[str, str, str]:
        meta = item.item_metadata or {}
        return (
            str(meta.get("dimension_key")),
            str(meta.get("domain_key")),
            str(meta.get("prefu_ques") or "P").upper()[:1],
        )


if __name__ == "__main__":
    unittest.main()
