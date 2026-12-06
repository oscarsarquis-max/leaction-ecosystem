#!/usr/bin/env bash
# GESTAO-002/005/036B — troca a imagem do Gestão sem derrubar o site.
# Uso: remote-deploy.sh <arquivo-tar-da-imagem> <tag>
# Recria gestao-api-a, espera /api/v1/ready, depois gestao-api-b.
# Não mexe no proxy. Nenhum serviço da Loja é tocado.
# Sem root, ou sem leitura dos env, sai antes de tocar qualquer contêiner.
set -euo pipefail

TAR="${1:?uso: remote-deploy.sh <tar> <tag>}"
TAG="${2:?uso: remote-deploy.sh <tar> <tag>}"
GESTAO_HOME=${GESTAO_HOME:-/opt/lojadepaes-gestao}
COMPOSE=(docker compose -f "$GESTAO_HOME/deploy/docker-compose.prod.yml" --env-file "$GESTAO_HOME/deploy/.env")
IMAGE="lojadepaes-gestao:${TAG}"
ENV_FILE="$GESTAO_HOME/deploy/.env"
APP_ENV="$GESTAO_HOME/secrets/app.env"
GIGIO_ENV="/etc/gestao/gigio.env"

if [ "$(id -u)" -ne 0 ]; then
  echo "ERRO: rode este script como root (sudo). Sem isso os env não são lidos e a troca dos contêineres falha calada." >&2
  exit 1
fi
for arquivo in "$APP_ENV" "$GIGIO_ENV"; do
  if [ ! -r "$arquivo" ]; then
    echo "ERRO: sem permissão para ler $arquivo. Nenhum contêiner foi alterado." >&2
    exit 1
  fi
done

previous=""
if [ -f "$ENV_FILE" ]; then
  previous=$(grep -E '^GESTAO_IMAGE=' "$ENV_FILE" | cut -d= -f2- || true)
fi

echo "== carregando imagem"
docker load -i "$TAR" >/dev/null
docker image inspect "$IMAGE" >/dev/null

# GESTAO_SEM_BANCO=1: só troca a imagem (ciclos sem migração e sem catálogo novo, ex.: GESTAO-005A).
if [ "${GESTAO_SEM_BANCO:-0}" = "1" ]; then
  echo "== banco: nada a fazer neste deploy (GESTAO_SEM_BANCO=1)"
else
  echo "== migrações do banco gestao (contêiner efêmero)"
  docker run --rm --network infra_default --env-file "$GESTAO_HOME/secrets/app.env" \
    --workdir /app/database --entrypoint alembic "$IMAGE" -c alembic.ini upgrade head

  echo "== catálogo de ingredientes (idempotente, nunca apaga)"
  docker run --rm --network infra_default --env-file "$GESTAO_HOME/secrets/app.env" \
    --entrypoint python "$IMAGE" -m app.cli carregar-catalogo
fi

printf 'GESTAO_IMAGE=%s\n' "$IMAGE" > "$ENV_FILE"

pronto() {
  local nome="$1"
  docker exec "$nome" python -c "
import sys, urllib.request as u
try:
    resposta = u.urlopen('http://127.0.0.1:8090/api/v1/ready', timeout=4)
except Exception as erro:
    print('ready falhou:', erro); sys.exit(1)
if getattr(resposta, 'status', 200) != 200:
    print('ready status', getattr(resposta, 'status', 200)); sys.exit(1)
" 2>&1
}

recria() {
  local nome="$1"
  echo "== recriando $nome"
  "${COMPOSE[@]}" up -d --no-deps --force-recreate "$nome"
  local i
  for i in $(seq 1 20); do
    if pronto "$nome" >/dev/null; then
      return 0
    fi
    sleep 2
  done
  pronto "$nome" >&2 || true
  docker logs --tail 40 "$nome" >&2 || true
  return 1
}

volta() {
  if [ -n "$previous" ] && docker image inspect "$previous" >/dev/null 2>&1; then
    echo "== voltando para a imagem anterior $previous" >&2
    printf 'GESTAO_IMAGE=%s\n' "$previous" > "$ENV_FILE"
    "${COMPOSE[@]}" up -d --no-deps --force-recreate gestao-api-a gestao-api-b || true
  fi
}

imagem_de() {
  docker inspect --format '{{.Config.Image}}' "$1"
}

saude_de() {
  docker inspect --format '{{if .State.Health}}{{.State.Health.Status}}{{else}}none{{end}}' "$1"
}

na_imagem_pedida() {
  local nome imagem estado i
  nome="$1"
  imagem=$(imagem_de "$nome")
  if [ "$imagem" != "$IMAGE" ]; then
    echo "ERRO: $nome está na imagem $imagem; esperado $IMAGE." >&2
    return 1
  fi
  estado=$(saude_de "$nome")
  i=0
  while [ "$estado" != "healthy" ] && [ "$i" -lt 30 ]; do
    sleep 2
    estado=$(saude_de "$nome")
    i=$((i + 1))
  done
  if [ "$estado" != "healthy" ]; then
    echo "ERRO: $nome está $estado; esperado healthy em $IMAGE." >&2
    return 1
  fi
}

if ! recria gestao-api-a; then
  volta
  echo "ERRO: gestao-api-a não ficou pronto" >&2
  exit 1
fi
if ! recria gestao-api-b; then
  volta
  echo "ERRO: gestao-api-b não ficou pronto" >&2
  exit 1
fi
if ! na_imagem_pedida gestao-api-a || ! na_imagem_pedida gestao-api-b; then
  volta
  echo "ERRO: gestao-api-a e gestao-api-b não ficaram healthy em $IMAGE." >&2
  exit 1
fi

echo "ok: gestao-api-a e gestao-api-b saudáveis com $IMAGE (anterior: ${previous:-nenhuma})"
