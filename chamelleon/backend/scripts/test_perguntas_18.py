"""Prompt 18: uma linha por pergunta e a checagem de coerência do Futuro."""
import sys
import types
from collections import defaultdict
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

for name in ("ddgs", "duckduckgo_search"):
    module = types.ModuleType(name)
    module.DDGS = object
    sys.modules[name] = module

from app.data.legacy_quest_loader import keep_questions_by_legacy_id
from app.services.assessment_conversation_service import futuro_coherence_issue


def test_same_domain_stays_distinct():
    rows = keep_questions_by_legacy_id(
        [
            {"id_ques": 10, "id_doma": 1, "prefu_ques": "P", "desc_ques": "Primeira nuance"},
            {"id_ques": 11, "id_doma": 1, "prefu_ques": "P", "desc_ques": "Segunda nuance"},
            {"id_ques": 10, "id_doma": 1, "prefu_ques": "P", "desc_ques": "Primeira nuance"},
        ]
    )
    assert [row["id_ques"] for row in rows] == [10, 11]


def test_futuro_sem_verba_nao_passa():
    rubrica = [
        {"grade": 0, "label": "Sem previsão", "description": "Fora de prazo e sem previsão."},
        {"grade": 4, "label": "Curto prazo", "description": "Adoção no prazo de um ano."},
    ]
    issue = futuro_coherence_issue(
        grade=4,
        justification="Queremos, mas estamos sem verba.",
        prefu="F",
        rubric_grades=rubrica,
    )
    assert issue
    presente = futuro_coherence_issue(
        grade=4,
        justification="Queremos, mas estamos sem verba.",
        prefu="P",
        rubric_grades=rubrica,
    )
    assert presente is None
    coerente = futuro_coherence_issue(
        grade=4,
        justification="Investimento confirmado para o próximo ciclo.",
        prefu="F",
        rubric_grades=rubrica,
    )
    assert coerente is None


def test_catalogo_real():
    from app import create_app
    from app.database.models import AssessmentItem
    from app.core.dev_users import DEV_FRAMEWORK_ID

    app = create_app()
    with app.app_context():
        rows = AssessmentItem.query.filter_by(framework_id=DEV_FRAMEWORK_ID).all()
        assert len(rows) == 162, len(rows)
        assert len({row.legacy_id_ques for row in rows}) == 162
        assert any(row.is_presurvey_item for row in rows)
        with_six = [
            row for row in rows if row.rubric_grades and len(row.rubric_grades) == 6
        ]
        assert with_six, "nenhuma rubrica com 6 graus"
        sample = with_six[0].rubric_grades[0]
        assert "grade" in sample and "label" in sample and "description" in sample

        cells = defaultdict(list)
        for row in rows:
            meta = row.item_metadata or {}
            cells[(meta.get("dimension_key"), meta.get("domain_key"), meta.get("prefu_ques"))].append(
                row.question_text
            )
        duplicated = [texts for texts in cells.values() if len(texts) > 1]
        assert duplicated, "esperava mais de uma pergunta no mesmo domínio e tempo"
        assert len(set(duplicated[0])) == len(duplicated[0])


def test_incoerente_nao_grava():
    import uuid as uuidlib

    from app import create_app
    from app.core.dev_users import DEV_FRAMEWORK_ID
    from app.database.models import (
        AssessmentItem,
        AssessmentResponse,
        AssessmentSubmission,
        Tenant,
        User,
        db,
    )
    from app.services.assessment_conversation_service import AssessmentConversationService

    app = create_app()
    with app.app_context():
        futuro = None
        for row in AssessmentItem.query.filter_by(framework_id=DEV_FRAMEWORK_ID).all():
            prefu = str((row.item_metadata or {}).get("prefu_ques") or "").upper()
            blob = " ".join(
                f"{grade.get('label', '')} {grade.get('description', '')}"
                for grade in (row.rubric_grades or [])
            ).lower()
            if prefu == "F" and ("prazo" in blob or "previsão" in blob or "previsao" in blob):
                futuro = row
                break
        assert futuro is not None

        tenant = Tenant(name="prompt-18")
        user = User(name="prompt-18", email=f"prompt-18-{uuidlib.uuid4()}@example.com")
        db.session.add(tenant)
        db.session.add(user)
        db.session.flush()
        submission = AssessmentSubmission(
            tenant_id=tenant.id,
            user_id=user.id,
            framework_id=DEV_FRAMEWORK_ID,
            status="in_progress",
        )
        db.session.add(submission)
        db.session.flush()

        service = AssessmentConversationService()
        updated, rejected, _notes = service._persist_proposals(
            submission=submission,
            user_uuid=user.id,
            tenant_id=tenant.id,
            theme_items=[futuro],
            proposals=[
                {
                    "assessment_item_id": str(futuro.id),
                    "selected_value": 4,
                    "justification": "A escola quer adotar, mas está sem verba.",
                }
            ],
        )
        assert updated == []
        assert rejected
        saved = AssessmentResponse.query.filter_by(
            submission_id=submission.id,
            assessment_item_id=futuro.id,
        ).count()
        assert saved == 0
        db.session.rollback()


if __name__ == "__main__":
    test_same_domain_stays_distinct()
    test_futuro_sem_verba_nao_passa()
    test_catalogo_real()
    test_incoerente_nao_grava()
    print("chamelleon 18: ok")
