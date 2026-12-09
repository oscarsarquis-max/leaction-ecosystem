"""Lê o Gemba escolar do inove4us e abre tickets no Chamelleon.

Não existe APScheduler neste backend. Agende este comando no cron do sistema
operacional se a leitura precisar ser periódica. Exemplo (a cada 15 minutos):

    */15 * * * * cd /caminho/chamelleon/backend && python scripts/sync_inove_gemba.py

A variável INOVE4US_DATABASE_URL deve apontar para uma role Postgres só de SELECT.
O comando não grava nada no banco do inove4us.
"""
import sys
import types
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

for name in ("ddgs", "duckduckgo_search"):
    module = types.ModuleType(name)
    module.DDGS = object
    sys.modules.setdefault(name, module)

from app import create_app
from app.services.inove_gemba_sync_service import InoveGembaSyncService


def main() -> int:
    app = create_app()
    with app.app_context():
        summary = InoveGembaSyncService().sync()
    print(
        "inove gemba: lidas={read} registros={created} turmas={points_created} "
        "sem_turma={without_turma} tickets={tickets_opened} ignoradas={skipped} "
        "sem_unidade={unmapped}".format(**summary)
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
