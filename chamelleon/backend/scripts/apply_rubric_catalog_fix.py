"""Aplica a correção de escalas de 2026-12. Não grava SQL solto.

Uso, na pasta backend:
  python scripts/apply_rubric_catalog_fix.py --dry-run
  python scripts/apply_rubric_catalog_fix.py
"""

from __future__ import annotations

import argparse
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from dotenv import load_dotenv

load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))

from app import create_app
from app.data.catalog_fixes.rubrics_2026_12 import apply_and_check, apply_catalog_fixes
from app.database.models import db


def _print_report(report: dict) -> None:
    print(f"dry_run {report['dry_run']}")
    print(f"alterados {len(report['changed'])}")
    print(f"ja_iguais {report['unchanged']}")
    missing = report["missing_in_education"]
    print("ausentes_educacao " + (",".join(str(item) for item in missing) if missing else "nenhum"))
    for change in report["changed"]:
        antes = " | ".join(change["rotulos_antes"]) or "(vazia)"
        depois = " | ".join(change["rotulos_depois"])
        print(
            f"{change['framework_id']} {change['legacy_id']} "
            f"{change['prefu_antes']}->{change['prefu_depois']} "
            f"[{antes}] -> [{depois}]"
        )
    print("respostas_por_tenant")
    if not report["responses_by_tenant"]:
        print("  nenhuma")
    for row in report["responses_by_tenant"]:
        print(f"  {row['tenant']}: {row['respostas']}")
    print("questao_85_como_presente")
    rows_85 = report["questao_85"]
    if not rows_85:
        print("  nenhuma resposta")
    for row in rows_85:
        print(
            f"  {row['tenant']} {row['framework_id']} "
            f"nota {row['selected_value']} prefu_antes {row['prefu_antes']}"
        )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    app = create_app()
    with app.app_context():
        if args.dry_run:
            report = apply_catalog_fixes(dry_run=True, mark_responses=False, commit=False)
            _print_report(report)
            return 1 if report["missing_in_education"] else 0
        try:
            report = apply_and_check()
            db.session.commit()
        except Exception:
            db.session.rollback()
            raise
        _print_report(report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
