"""Seed de demonstração fechado fora do desenvolvimento explícito."""

from __future__ import annotations

import json
import os
import unittest
from unittest.mock import patch

from app import create_app
from app.database.models import User
from app.services.dev_client_seed_service import seed_environment_allowed

_SECRET_KEYS = {
    "password",
    "senha",
    "access_code",
    "dev_access_code",
    "credentials_hint",
    "codigo",
    "credential",
}
_PUBLIC_MUTATIONS = {
    ("POST", "/api/auth/register-lead"),
    ("POST", "/api/auth/resend-code"),
    ("POST", "/api/auth/check-email"),
    ("POST", "/api/auth/definir-senha"),
    ("POST", "/api/auth/login"),
}
_PUBLIC_GETS = {
    "/api/health",
    "/api/auth/sectors",
}
_SEED_PATHS = (
    "/api/seed/mvp",
    "/api/seed/sector-frameworks",
    "/api/seed/telecom",
    "/api/seed/dev-client/1",
)


def _gate(func) -> str | None:
    seen: set[int] = set()
    current = func
    while current is not None and id(current) not in seen:
        seen.add(id(current))
        gate = getattr(current, "_auth_gate", None)
        if gate:
            return gate
        current = getattr(current, "__wrapped__", None)
    return None


def _keys(value, found: set[str] | None = None) -> set[str]:
    found = found if found is not None else set()
    if isinstance(value, dict):
        found.update(value)
        for item in value.values():
            _keys(item, found)
    elif isinstance(value, list):
        for item in value:
            _keys(item, found)
    return found


class DevSeedClosedTests(unittest.TestCase):
    def setUp(self):
        self._saved = {
            key: os.environ.get(key)
            for key in (
                "CHAMELLEON_ENV",
                "CHAMELLEON_ENABLE_DEV_SEED",
                "SEED_DEV_ALLOW",
            )
        }

    def tearDown(self):
        for key, value in self._saved.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value

    def _use(self, env: str | None, enabled: str | None, allow: str | None):
        if env is None:
            os.environ.pop("CHAMELLEON_ENV", None)
        else:
            os.environ["CHAMELLEON_ENV"] = env
        if enabled is None:
            os.environ.pop("CHAMELLEON_ENABLE_DEV_SEED", None)
        else:
            os.environ["CHAMELLEON_ENABLE_DEV_SEED"] = enabled
        if allow is None:
            os.environ.pop("SEED_DEV_ALLOW", None)
        else:
            os.environ["SEED_DEV_ALLOW"] = allow

    def test_old_flags_and_missing_env_do_not_enable_seed(self):
        cases = (
            (None, "1", "1"),
            ("production", "1", "1"),
            ("prod", "1", "1"),
            ("development", None, "1"),
            ("development", "0", "1"),
            ("local", "", "1"),
        )
        for env, enabled, allow in cases:
            with self.subTest(env=env, enabled=enabled, allow=allow):
                self._use(env, enabled, allow)
                self.assertFalse(seed_environment_allowed())

    def test_blocked_seed_is_404_and_does_not_change_users(self):
        cases = (
            (None, None, None),
            (None, "1", "1"),
            ("production", "1", "1"),
            ("development", None, "1"),
        )
        for env, enabled, allow in cases:
            with self.subTest(env=env, enabled=enabled):
                self._use(env, enabled, allow)
                app = create_app()
                with app.app_context():
                    before = {
                        str(user.id): (user.updated_at, user.password_hash)
                        for user in User.query.all()
                    }
                client = app.test_client()
                for path in _SEED_PATHS:
                    response = client.post(path, json={})
                    self.assertEqual(response.status_code, 404, path)
                    self.assertEqual(client.get(path).status_code, 404, path)
                with app.app_context():
                    after = {
                        str(user.id): (user.updated_at, user.password_hash)
                        for user in User.query.all()
                    }
                self.assertEqual(set(before), set(after))
                for user_id, previous in before.items():
                    current = after[user_id]
                    self.assertEqual(previous[0], current[0])
                    self.assertTrue(previous[1] == current[1])

    def test_dev_seed_works_without_returning_secrets(self):
        self._use("development", "1", "0")
        self.assertTrue(seed_environment_allowed())
        app = create_app()
        client = app.test_client()

        class _Framework:
            id = "construcao-civil-v1"

        with patch(
            "app.services.dev_client_seed_service.ensure_demo_accounts",
            return_value=_Framework(),
        ):
            response = client.post("/api/seed/mvp")
        self.assertEqual(response.status_code, 200)
        body = response.get_json()
        self.assertEqual(body["status"], "ok")
        self.assertIn("accounts", body)
        self.assertIn("CHAMELLEON_SYSADMIN_PASSWORD", body["credentials"])
        self.assertTrue(_SECRET_KEYS.isdisjoint(_keys(body)))
        raw = json.dumps(body)
        self.assertNotIn("segredo-de-teste", raw)

        leaked = {
            "lead_email": "pessoa@example.com",
            "access_code": "CODIGO-QUE-NAO-PODE-SAIR",
            "password": "segredo-de-teste",
            "stage": 1,
        }
        with patch(
            "app.services.dev_client_seed_service.apply_dev_client_stage",
            return_value=leaked,
        ):
            staged = client.post("/api/seed/dev-client/1", json={})
        self.assertEqual(staged.status_code, 200)
        staged_body = staged.get_json()
        staged_raw = json.dumps(staged_body)
        self.assertNotIn("CODIGO-QUE-NAO-PODE-SAIR", staged_raw)
        self.assertNotIn("segredo-de-teste", staged_raw)
        self.assertTrue(_SECRET_KEYS.isdisjoint(_keys(staged_body)))
        self.assertEqual(staged_body["accounts"][0]["email"], "pessoa@example.com")

    def test_open_routes_stay_known(self):
        self._use("production", None, "1")
        app = create_app()
        unexpected = []
        open_gets = []
        for rule in app.url_map.iter_rules():
            if rule.endpoint == "static":
                continue
            view = app.view_functions[rule.endpoint]
            gate = _gate(view)
            methods = rule.methods - {"HEAD", "OPTIONS"}
            for method in sorted(methods):
                if method in {"POST", "PUT", "PATCH", "DELETE"}:
                    if gate is None and (method, rule.rule) not in _PUBLIC_MUTATIONS:
                        unexpected.append(f"{method} {rule.rule}")
                elif method == "GET" and gate is None:
                    if rule.rule not in _PUBLIC_GETS:
                        open_gets.append(rule.rule)
        self.assertEqual(unexpected, [])
        self.assertEqual(sorted(set(open_gets)), [])


if __name__ == "__main__":
    unittest.main()
