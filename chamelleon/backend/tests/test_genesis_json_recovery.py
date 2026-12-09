"""JSON cortado da Gênese ainda aproveita as sprints já fechadas."""

from __future__ import annotations

import unittest

from app.services.td_genesis_service import _extract_json_object


class GenesisJsonRecoveryTests(unittest.TestCase):
    def test_complete_json_stays_intact(self):
        data = _extract_json_object('{"sprints":[{"nome_sprint":"A"}]}')
        self.assertEqual(data["sprints"][0]["nome_sprint"], "A")

    def test_truncated_json_keeps_closed_sprints(self):
        raw = (
            '{"sprints":[{"nome_sprint":"Fechar gap","objetivo":"um {trecho}"},'
            '{"nome_sprint":"cortada","objetivo":"sem fechar'
        )
        data = _extract_json_object(raw)
        self.assertEqual(len(data["sprints"]), 1)
        self.assertEqual(data["sprints"][0]["nome_sprint"], "Fechar gap")

    def test_garbage_still_fails(self):
        with self.assertRaises(ValueError):
            _extract_json_object("sem json aqui")
