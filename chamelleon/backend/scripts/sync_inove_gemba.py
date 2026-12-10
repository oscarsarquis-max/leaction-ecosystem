"""Lê o Gemba escolar do inove4us e abre tickets no Chamelleon.

Não existe APScheduler neste backend. Em produção o timer
infra/aws/systemd/chamelleon-inove-sync.timer dispara este comando a cada
30 minutos, e só é ligado quando INOVE4US_DATABASE_URL existe.
O mesmo trabalho está em `flask --app run:app inove-sync`.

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
        "inove gemba: lidas={read} registros={created} turmas={turmas_lidas} "
        "pontos={points_created} semanas={weeks} aulas={aulas_lidas} "
        "checkins={checkins} tickets={tickets_opened} ignoradas={skipped} "
        "sem_unidade={unmapped}".format(**summary)
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
