# inove4us → Chamelleon

A leitura direta do banco do inove4us foi substituída pela ponte de webhooks.
O Chamelleon não abre conexão com o Postgres do inove4us. Cada sistema continua
dono dos próprios dados.

O inove4us B2C envia `POST /api/webhooks/inove4us` com JWT HS256. O Chamelleon
responde 200 depois do token válido. Se a escola ainda não está ligada, o evento
fica pendente e entra quando alguém informa o id da instituição.

## Variáveis

No inove4us (emissor):

- `CHAMELLEON_BRIDGE_ENABLED` — `true` para enviar. Sem isso, a ponte não corre.
- `CHAMELLEON_B2C_SHARED_SECRET` — segredo HS256. Sem ele, nada é enviado.
- `CHAMELLEON_WEBHOOK_URL` — destino. Em produção, o padrão é
  `https://chamelleon.com.br/api/webhooks/inove4us`.

No Chamelleon (receptor):

- `INOVE4US_CHAMELLEON_SHARED_SECRET` — o mesmo segredo, com outro nome.

O primeiro deploy do inove4us sobe com `CHAMELLEON_BRIDGE_ENABLED=false`.

## Comandos

`flask inove-sync` só reprocessa pendências já gravadas no Chamelleon.
A carga inicial das aulas sai do inove4us, com `backend/scripts/backfill_chamelleon.py`.
