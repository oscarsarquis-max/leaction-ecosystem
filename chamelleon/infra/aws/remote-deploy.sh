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

# A leitura direta do banco do inove4us foi substituída pela ponte de webhooks.
sudo systemctl disable --now chamelleon-inove-sync.timer >/dev/null 2>&1 || true
sudo rm -f /etc/systemd/system/chamelleon-inove-sync.service /etc/systemd/system/chamelleon-inove-sync.timer
sudo systemctl daemon-reload >/dev/null 2>&1 || true

echo "Deploy remoto concluido (dados preservados)."
