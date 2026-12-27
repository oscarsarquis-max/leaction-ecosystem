'use strict';

const jwt = require('jsonwebtoken');
const { randomUUID } = require('crypto');
const { identidadeSecret, chamelleonEventosUrl } = require('./segredos');
const { alertarSuporte } = require('./mail');

const LOG = '[IdentidadeOutbox]';
const BATCH = 20;
const BACKOFF_MIN = 1;

function backoffMinutes(attempts) {
  return Math.max(1, Number(attempts) || 1) * BACKOFF_MIN;
}

async function enfileirarEvento(pool, { usuarioId, eventType, payload }) {
  const idempotency_key = `${eventType}-${payload.sub}-v${payload.acesso_versao}-${randomUUID()}`;
  await pool.query(
    `INSERT INTO identidade_outbox (usuario_id, event_type, payload_json, idempotency_key)
     VALUES ($1, $2, $3::jsonb, $4)`,
    [usuarioId, eventType, JSON.stringify(payload), idempotency_key]
  );
  return idempotency_key;
}

async function claim(pool) {
  const client = await pool.connect();
  try {
    await client.query('BEGIN');
    const selected = await client.query(
      `SELECT id FROM identidade_outbox
        WHERE status IN ('pending', 'failed')
          AND (next_retry_at IS NULL OR next_retry_at <= NOW())
        ORDER BY created_at ASC
        LIMIT $1
        FOR UPDATE SKIP LOCKED`,
      [BATCH]
    );
    if (!selected.rows.length) {
      await client.query('COMMIT');
      return [];
    }
    const ids = selected.rows.map((r) => r.id);
    const claimed = await client.query(
      `UPDATE identidade_outbox
          SET status = 'processing', last_error = NULL
        WHERE id = ANY($1::uuid[])
        RETURNING *`,
      [ids]
    );
    await client.query('COMMIT');
    return claimed.rows;
  } catch (err) {
    await client.query('ROLLBACK').catch(() => {});
    throw err;
  } finally {
    client.release();
  }
}

function assinar(row) {
  const secret = identidadeSecret();
  if (!secret) throw new Error('canal_desligado');
  return jwt.sign(
    {
      iss: 'leaction-hub',
      aud: 'chamelleon',
      event_type: row.event_type,
      idempotency_key: row.idempotency_key,
      payload: row.payload_json,
    },
    secret,
    { algorithm: 'HS256', expiresIn: 300 }
  );
}

async function marcarEntregue(pool, id) {
  await pool.query(
    `UPDATE identidade_outbox
        SET status = 'delivered', last_error = NULL, next_retry_at = NULL,
            delivered_at = NOW(), http_status = 200
      WHERE id = $1`,
    [id]
  );
}

async function marcarRecusado(pool, row, httpStatus, erro) {
  await pool.query(
    `UPDATE identidade_outbox
        SET status = 'recusado', last_error = $2, next_retry_at = NULL,
            http_status = $3, attempts = attempts + 1
      WHERE id = $1`,
    [row.id, String(erro || 'recusado').slice(0, 500), httpStatus]
  );
  try {
    await alertarSuporte(
      'Evento de acesso ao Chamelleon recusado',
      `Evento ${row.event_type} recusado. Pedido ${row.idempotency_key}. Resultado ${httpStatus}.`
    );
  } catch (err) {
    console.warn(`${LOG} alerta falhou: ${err.message}`);
  }
}

async function marcarFalha(pool, row, erro) {
  const attempts = Number(row.attempts || 0) + 1;
  const minutes = backoffMinutes(attempts);
  await pool.query(
    `UPDATE identidade_outbox
        SET status = 'failed', attempts = $2, last_error = $3,
            next_retry_at = NOW() + ($4::int * INTERVAL '1 minute')
      WHERE id = $1`,
    [row.id, attempts, String(erro || 'falha').slice(0, 500), minutes]
  );
}

async function entregar(pool, row) {
  let token;
  try {
    token = assinar(row);
  } catch (err) {
    await marcarFalha(pool, row, err.message);
    return;
  }
  const body = {
    event_type: row.event_type,
    idempotency_key: row.idempotency_key,
    token,
  };
  let resp;
  try {
    resp = await fetch(chamelleonEventosUrl(), {
      method: 'POST',
      headers: {
        Authorization: `Bearer ${token}`,
        'Content-Type': 'application/json',
        Accept: 'application/json',
      },
      body: JSON.stringify(body),
      signal: AbortSignal.timeout(8000),
    });
  } catch (err) {
    await marcarFalha(pool, row, err.message || 'sem_resposta');
    console.warn(`${LOG} evento ${row.event_type} pedido ${row.idempotency_key} resultado sem_resposta`);
    return;
  }
  const data = await resp.json().catch(() => ({}));
  if (resp.status >= 200 && resp.status < 300) {
    await marcarEntregue(pool, row.id);
    console.log(`${LOG} evento ${row.event_type} pedido ${row.idempotency_key} resultado entregue`);
    return;
  }
  if (resp.status === 401 || resp.status === 422) {
    const erro = data.erro || (resp.status === 401 ? 'assinatura' : 'recusado');
    await marcarRecusado(pool, row, resp.status, erro);
    console.warn(`${LOG} evento ${row.event_type} pedido ${row.idempotency_key} resultado ${resp.status}`);
    return;
  }
  await marcarFalha(pool, row, `HTTP ${resp.status}`);
  console.warn(`${LOG} evento ${row.event_type} pedido ${row.idempotency_key} resultado ${resp.status}`);
}

async function processarEventos(pool) {
  if (!identidadeSecret()) return { claimed: 0 };
  const rows = await claim(pool);
  for (const row of rows) {
    await entregar(pool, row);
  }
  return { claimed: rows.length };
}

function startIdentidadeOutbox(pool, intervalMs = 5000) {
  const tick = () => {
    processarEventos(pool).catch((err) => console.warn(`${LOG} ${err.message}`));
  };
  tick();
  return setInterval(tick, intervalMs);
}

async function ultimoEvento(pool, usuarioId) {
  const res = await pool.query(
    `SELECT status, last_error
       FROM identidade_outbox
      WHERE usuario_id = $1
      ORDER BY created_at DESC
      LIMIT 1`,
    [usuarioId]
  );
  const row = res.rows[0];
  if (!row) return null;
  const mapa = {
    delivered: 'entregue',
    pending: 'pendente',
    processing: 'pendente',
    failed: 'pendente',
    recusado: 'recusado',
  };
  return { status: mapa[row.status] || 'pendente', erro: row.last_error || null };
}

module.exports = {
  enfileirarEvento,
  processarEventos,
  startIdentidadeOutbox,
  ultimoEvento,
};
