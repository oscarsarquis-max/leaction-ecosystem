#!/bin/bash
set -e
APP_ROOT="/opt/chamelleon"
cd "${APP_ROOT}/backend"
if [ ! -d .venv ]; then python3 -m venv .venv; fi
. .venv/bin/activate
pip install -q -U pip
pip install -q -r requirements.txt gunicorn
if [ -f .env.production ] && [ ! -f .env ]; then cp .env.production .env; fi
export PYTHONPATH="${APP_ROOT}/backend"
python -c "
from app import create_app
from app.database.models import db
app = create_app()
with app.app_context():
    # Só cria tabelas em falta + patches ADD COLUMN (nunca DROP/TRUNCATE/seed)
    db.create_all()
    print('Tabelas OK (aditivo)')
"
sudo systemctl restart chamelleon-api || sudo systemctl start chamelleon-api
sudo systemctl reload nginx

# Timer da leitura do inove4us: só liga quando a URL existir. Sem ela, fica desligado.
INOVE_URL="${INOVE4US_DATABASE_URL:-}"
if [ -z "${INOVE_URL}" ] && [ -f .env ]; then
  INOVE_URL="$(grep -E '^INOVE4US_DATABASE_URL=.+' .env | head -n 1 | cut -d= -f2- | tr -d '"' | tr -d "'")"
fi
UNIT_DIR="${APP_ROOT}/infra/aws/systemd"
if [ -n "${INOVE_URL}" ] && [ -f "${UNIT_DIR}/chamelleon-inove-sync.service" ]; then
  sudo cp "${UNIT_DIR}/chamelleon-inove-sync.service" /etc/systemd/system/
  sudo cp "${UNIT_DIR}/chamelleon-inove-sync.timer" /etc/systemd/system/
  sudo systemctl daemon-reload
  sudo systemctl enable --now chamelleon-inove-sync.timer
  echo "Timer inove-sync ligado (30 min)."
else
  sudo systemctl disable --now chamelleon-inove-sync.timer >/dev/null 2>&1 || true
  echo "Timer inove-sync desligado."
fi
unset INOVE_URL

echo "Deploy remoto concluido (dados preservados)."
