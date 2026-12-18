"""Aplica o domínio certo das perguntas 92–99. Não grava SQL solto.

Uso, na pasta backend:
  python scripts/apply_sv_domain_fix.py --dry-run
  python scripts/apply_sv_domain_fix.py
"""

from __future__ import annotations

import argparse
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from dotenv import load_dotenv

load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))

from app import create_app
from app.data.catalog_fixes.sv_domains_2026_12 import (
    apply_sv_domain_fix,
    assert_catalog_matches,
    patch_education_bundle,
)
from app.database.models import db
from app.services.education_pairs import apply_education_pairs


def _print_report(report: dict) -> None:
    print(f"dry_run {report['dry_run']}")
    print(f"alterados {len(report['changed'])}")
    print(f"ja_iguais {report['unchanged']}")
    for change in report["changed"]:
        print(
            f"{change['legacy_id']} "
            f"{change['domain_key_antes']}/{change['legacy_id_doma_antes']} -> "
            f"{change['domain_key_depois']}/{change['legacy_id_doma_depois']}"
        )
        print(f"  eixo {change['axis_antes']} -> {change['axis_depois']}")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    app = create_app()
    with app.app_context():
        if args.dry_run:
            report = apply_sv_domain_fix(dry_run=True, commit=False)
            _print_report(report)
            return 0
        try:
            report = apply_sv_domain_fix()
            apply_education_pairs()
            assert_catalog_matches()
            db.session.commit()
        except Exception:
            db.session.rollback()
            raise
        _print_report(report)
        updated = patch_education_bundle()
        print(f"bundle {updated}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
