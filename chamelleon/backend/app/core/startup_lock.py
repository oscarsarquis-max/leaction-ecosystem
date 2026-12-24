"""Serializa o bloco de migração do arranque entre workers do gunicorn."""

from __future__ import annotations

import logging
from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import text

from app.database.models import db

logger = logging.getLogger(__name__)

# Chave fixa do Chamelleon: dois int4, 'CHAM' e 'ELON'.
STARTUP_LOCK_KEY1 = 0x4348414D
STARTUP_LOCK_KEY2 = 0x454C4F4E


@contextmanager
def startup_migration_lock() -> Iterator[None]:
    """O primeiro worker migra; os outros esperam e encontram o schema pronto."""
    conn = db.engine.connect()
    locked = False
    try:
        conn.execute(
            text("SELECT pg_advisory_lock(:k1, :k2)"),
            {"k1": STARTUP_LOCK_KEY1, "k2": STARTUP_LOCK_KEY2},
        )
        conn.commit()
        locked = True
        yield
    finally:
        if locked:
            try:
                conn.execute(
                    text("SELECT pg_advisory_unlock(:k1, :k2)"),
                    {"k1": STARTUP_LOCK_KEY1, "k2": STARTUP_LOCK_KEY2},
                )
                conn.commit()
            except Exception:
                logger.exception("Falha ao liberar o lock de migração do arranque.")
        conn.close()
