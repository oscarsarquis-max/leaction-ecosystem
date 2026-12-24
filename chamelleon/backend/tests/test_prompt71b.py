"""Acertos do 71: língua do gestor, português da geração e conclusão."""

from __future__ import annotations

import re
import unittest
from pathlib import Path

from app.services.desafios_service import _swap_pair_row
from app.services.manager_language import format_decimal, manager_sentence, squad_wait_hint
from app.services.sector_glossary import glossary_for_framework

ROOT = Path(__file__).resolve().parents[1]
BANNED = re.compile(r"\b(desafios?|squads?|sprints?)\b", re.IGNORECASE)
INTERNAL = (
    "squad_member",
    "open_sprints",
    "squad_wait_hint",
    "present_sprint",
    "TdSprint",
    "/td/desafios",
)


def _manager_text(path: Path) -> str:
    text = path.read_text(encoding="utf-8")
    for token in INTERNAL:
        text = text.replace(token, "")
    return text


class Prompt71bLanguageTests(unittest.TestCase):
    def test_wait_hint_uses_quem_conduza(self):
        self.assertEqual(squad_wait_hint(8, 7), "8 sem quem conduza, há 7 dias")

    def test_decimal_uses_comma(self):
        self.assertEqual(format_decimal(1.5), "1,5")
        self.assertEqual(format_decimal(2.28, 2), "2,28")

    def test_generation_fixture_is_manager_portuguese(self):
        class Framework:
            industry = "Educacao"
            rules_metadata = {}

        glossary = glossary_for_framework(Framework())
        raw = "problem Validation Toolkit ainda não valida o problema com a escola."
        cleaned = manager_sentence(raw, glossary)
        self.assertTrue(cleaned[:1].isupper())
        self.assertNotIn("Toolkit", cleaned)
        self.assertNotIn("Problem Validation", cleaned)
        self.assertIn("pacote de validação de problemas", cleaned.lower())

    def test_manager_phrases_drop_desafio_squad_sprint(self):
        files = [
            ROOT / "app" / "services" / "manager_language.py",
            ROOT / "app" / "services" / "transformation_team_service.py",
            ROOT / "app" / "services" / "desafios_service.py",
        ]
        found = []
        for path in files:
            for index, line in enumerate(_manager_text(path).splitlines(), start=1):
                parts = [
                    part
                    for part in re.findall(r'"([^"]*)"', line) + re.findall(r"'([^']*)'", line)
                    if part not in {"sprint", "squad", "sprints"}
                ]
                quoted = " ".join(parts)
                if BANNED.search(quoted):
                    found.append(f"{path.name}:{index}:{quoted}")
        self.assertEqual(found, [])

    def test_empty_theme_takes_interview_quote(self):
        row = _swap_pair_row(
            {
                "dimension_name": "Visão Compartilhada",
                "domain_name": "Métricas Digitais",
                "legacy_id_dime": 1,
                "legacy_id_doma": 9,
                "falas": [],
            },
            {},
            {(1, 9): ["Os indicadores que usamos são só administrativos."]},
        )
        self.assertEqual(row["falas"], ["Os indicadores que usamos são só administrativos."])
