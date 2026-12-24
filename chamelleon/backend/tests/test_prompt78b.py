"""Arranque com vários workers: lock consultivo e índice sem derrubar o processo."""

from __future__ import annotations

import os
import unittest
from concurrent.futures import ProcessPoolExecutor
from unittest.mock import patch

from sqlalchemy import text
from sqlalchemy.exc import OperationalError

from app import create_app
from app.core.area_tematica_migration import migrate_sprint_area_tematica
from app.core.startup_lock import STARTUP_LOCK_KEY1, STARTUP_LOCK_KEY2, startup_migration_lock
from app.database.models import db


def _health_after_create_app(_ignored: int = 0) -> int:
    app = create_app()
    return app.test_client().get("/api/health").status_code


class StartupLockTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = create_app()

    def test_lock_keys_are_fixed(self):
        self.assertEqual(STARTUP_LOCK_KEY1, 0x4348414D)
        self.assertEqual(STARTUP_LOCK_KEY2, 0x454C4F4E)

    def test_lock_is_released_after_error(self):
        with self.app.app_context():
            with self.assertRaises(RuntimeError):
                with startup_migration_lock():
                    raise RuntimeError("falha proposital")
            held = db.session.execute(
                text(
                    "SELECT COUNT(*) FROM pg_locks "
                    "WHERE locktype = 'advisory' AND classid = :k1 AND objid = :k2"
                ),
                {"k1": STARTUP_LOCK_KEY1, "k2": STARTUP_LOCK_KEY2},
            ).scalar()
            self.assertEqual(held, 0)

    def test_index_timeout_does_not_raise(self):
        with self.app.app_context():
            with patch(
                "app.core.area_tematica_migration.INDEX_STATEMENT_TIMEOUT_MS",
                1,
            ):
                with patch.object(
                    db.session,
                    "execute",
                    side_effect=[
                        None,
                        None,
                        OperationalError("CREATE INDEX", {}, Exception("statement timeout")),
                    ],
                ):
                    from app.core import area_tematica_migration as mig

                    mig._ensure_area_tematica_index()
            migrate_sprint_area_tematica()
            health = self.app.test_client().get("/api/health")
            self.assertEqual(health.status_code, 200)


class ConcurrentStartupTests(unittest.TestCase):
    def test_two_processes_create_app_without_deadlock(self):
        with ProcessPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(_health_after_create_app, range(2)))
        self.assertEqual(results, [200, 200])

    def test_four_processes_create_app_without_deadlock(self):
        with ProcessPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(_health_after_create_app, range(4)))
        self.assertEqual(results, [200, 200, 200, 200])


if __name__ == "__main__":
    unittest.main()
