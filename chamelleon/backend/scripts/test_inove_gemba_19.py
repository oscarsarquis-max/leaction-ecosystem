"""A leitura direta do banco do inove4us saiu. Este script não grava variável nenhuma."""

from __future__ import annotations

import inspect

from app.services.inove_gemba_sync_service import InoveGembaSyncService


def main() -> int:
    source = inspect.getsource(InoveGembaSyncService)
    if "INOVE4US_DATABASE_URL" in source or "psycopg2.connect" in source:
        print("ainda ha conexao direta com o inove4us")
        return 1
    print("ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
