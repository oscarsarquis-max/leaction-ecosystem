# Deploy do Action Hub

## Node do build de produção

O frontend de produção deve ser compilado com **Node 20.20.2** (mesma major e patch do EC2).

O Node 24 da estação Windows (`C:\Program Files\nodejs`) não entra no build de produção: o Hub em `/var/www/leaction-platform` roda Node 20.20.2, e o `next build` precisa da mesma linha.

O EC2 tem pouca RAM para `next build`. O build sai da máquina de desenvolvimento com Node 20.20.2 e o artefato `.next` sobe no release.

## Porta do gateway

A porta de escuta fica em um só lugar por ambiente:

| Ambiente | Onde se define a porta | Valor |
|----------|------------------------|-------|
| Local    | `GATEWAY_PORT` no `.env` da raiz e `HUB_GATEWAY_INTERNAL_URL` em `frontend/action-hub/.env.local` | `4001` / `http://127.0.0.1:4001` |
| Produção | `GATEWAY_PORT` em `ecosystem.config.js` (PM2) | `4011` |

O destino do proxy `/hub-api`, das rotas `/api/crm/*` e da página `/bio/[perfil]` vem só de `HUB_GATEWAY_INTERNAL_URL`. Em produção esse valor é `http://127.0.0.1:4011`. O rewrite do Next é gravado no **build**; mudar só o `.env` em runtime não altera o destino.

Não fixe `4001` nem `4011` no código do frontend nem no `next.config.ts`.

## Frontend em produção

O processo vivo escuta a porta definida no PM2 / nginx (`hub_action`). `HUB_FRONTEND_INTERNAL_URL` deve apontar para essa porta, para o monitor alcançar `/api/health` e `/hub-api/health`.

O monitor sonda:

1. health direto do gateway (`HUB_GATEWAY_INTERNAL_URL/health`);
2. **`/hub-api/health` pelo frontend** — o caminho que o cliente usa. Se o proxy apontar para a porta errada, este alarme dispara mesmo com o gateway saudável.

## GIT_SHA

`npm run build` no action-hub executa `scripts/write-git-sha.js` antes do `next build` e grava `frontend/action-hub/GIT_SHA`. O `/api/health` do frontend lê esse arquivo (e `GIT_SHA` assado no build).

## Healthchecks

Depois de qualquer deploy ou restart:

- Gateway: `GET /health` na porta de `ecosystem.config.js`
- Frontend: `GET /api/health`
- Proxy do cliente: `GET /hub-api/health` (ou `https://actionhub.com.br/hub-api/health`)
- Marketplace: `GET /api/marketplace/health` em `:4012`
