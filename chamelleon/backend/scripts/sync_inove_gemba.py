"""Reprocessa eventos do inove4us que já chegaram por webhook.

Não abre o banco do inove4us. O mesmo trabalho está em
`flask --app run:app inove-sync`.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app import create_app
from app.services.inove_inbound_service import process_pending


def main() -> int:
    app = create_app()
    with app.app_context():
        summary = process_pending()
    print(" ".join(f"{key}={value}" for key, value in summary.items()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
