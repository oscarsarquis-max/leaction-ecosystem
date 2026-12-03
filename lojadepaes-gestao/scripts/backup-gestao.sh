#!/usr/bin/env bash
# Cópia completa do banco `gestao` (formato custom do pg_dump). Roda no host da Lightsail.
# Uso: backup-gestao.sh [diretório]
# Não toca no banco da Loja.
set -euo pipefail

DIR="${1:-/opt/lojadepaes-gestao/backups}"
mkdir -p "$DIR"
TS="$(date -u +%Y%m%dT%H%M%SZ)"
ARQUIVO="$DIR/gestao-${TS}.dump"

docker exec infra-db-1 pg_dump -U lojadepaes -Fc gestao > "$ARQUIVO"
ls -la "$ARQUIVO"
echo "ARQUIVO=$ARQUIVO"
