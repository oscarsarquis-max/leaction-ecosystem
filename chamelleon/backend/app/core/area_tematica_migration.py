"""Renomeia o campo antigo da sprint para area_tematica. Idempotente."""

from __future__ import annotations

from sqlalchemy import text

from app.database.models import db


def _columns() -> set[str]:
    rows = db.session.execute(
        text(
            "SELECT column_name FROM information_schema.columns "
            "WHERE table_schema = 'public' AND table_name = 'td_sprints'"
        )
    )
    return {row[0] for row in rows}


def migrate_sprint_area_tematica() -> dict[str, int]:
    exists = db.session.execute(
        text(
            "SELECT 1 FROM information_schema.tables "
            "WHERE table_schema = 'public' AND table_name = 'td_sprints'"
        )
    ).scalar()
    if not exists:
        return {"renamed": 0, "json_rows": 0, "rows": 0}

    cols = _columns()
    renamed = 0
    if "paneldx_domain" in cols and "area_tematica" not in cols:
        db.session.execute(text("ALTER TABLE td_sprints RENAME COLUMN paneldx_domain TO area_tematica"))
        renamed = 1
        cols.discard("paneldx_domain")
        cols.add("area_tematica")
    elif "paneldx_domain" in cols and "area_tematica" in cols:
        db.session.execute(
            text(
                "UPDATE td_sprints SET area_tematica = paneldx_domain "
                "WHERE (area_tematica IS NULL OR area_tematica = '') "
                "AND paneldx_domain IS NOT NULL"
            )
        )

    json_rows = 0
    if "area_tematica" in cols:
        result = db.session.execute(
            text(
                "UPDATE td_sprints SET goals_payload = "
                "(goals_payload - 'paneldx_domain') || jsonb_build_object("
                "'area_tematica', COALESCE(goals_payload->>'area_tematica', goals_payload->>'paneldx_domain')"
                ") WHERE goals_payload ? 'paneldx_domain'"
            )
        )
        json_rows = result.rowcount or 0

    rows = 0
    if "area_tematica" in cols:
        rows = db.session.execute(text("SELECT COUNT(*) FROM td_sprints")).scalar() or 0
        db.session.execute(
            text(
                "CREATE INDEX IF NOT EXISTS ix_td_sprints_area_tematica "
                "ON td_sprints (area_tematica)"
            )
        )

    db.session.commit()
    return {"renamed": renamed, "json_rows": int(json_rows), "rows": int(rows)}
