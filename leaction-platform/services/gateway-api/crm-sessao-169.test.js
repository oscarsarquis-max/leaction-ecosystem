'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const express = require('express');
const { registerCrmTrackingRoutes } = require('./crm-tracking');

const VISITANTE = '44444444-4444-4444-8444-444444444444';

function criarPool() {
  const state = { sessions: new Map(), events: [], pieces: new Map() };

  async function query(sql, params = []) {
    const text = String(sql);
    if (text.includes('sessao-visitante')) {
      const rows = [...state.sessions.values()]
        .filter((row) => row.sistema_origem === params[0] && (row.visitante_id === params[1] || (!row.visitante_id && row.id_sessao === params[1])))
        .sort((a, b) => String(b.criado_em).localeCompare(String(a.criado_em)));
      const atual = rows[0];
      if (!atual) return { rows: [] };
      const eventos = state.events.filter((ev) => ev.id_sessao === atual.id_sessao);
      const ultimo = eventos.length ? eventos[eventos.length - 1].criado_em : atual.criado_em;
      return { rows: [{ ...atual, ultimo_evento_em: ultimo }] };
    }
    if (text.includes('FROM crm_content_pieces WHERE content_id = $1')) {
      const row = state.pieces.get(params[0]);
      return { rows: row ? [row] : [] };
    }
    if (text.includes('INSERT INTO crm_sessoes')) {
      const id = params[0];
      if (!state.sessions.has(id)) {
        state.sessions.set(id, {
          id_sessao: id,
          sistema_origem: params[1],
          utm_content: params[12],
          content_id: params[25],
          visitante_id: params[28],
          criado_em: new Date().toISOString(),
        });
      }
      return { rows: [] };
    }
    if (text.includes('UPDATE crm_sessoes')) return { rows: [] };
    if (text.includes('INSERT INTO crm_eventos')) {
      state.events.push({
        id_sessao: params[0],
        tipo_evento: params[1],
        criado_em: new Date().toISOString(),
      });
      return { rows: [{ id: state.events.length, criado_em: new Date() }] };
    }
    return { rows: [] };
  }

  return {
    state,
    query,
    async connect() {
      return { query, release() {} };
    },
  };
}

async function comGateway(fn) {
  const anterior = process.env.CRM_TRACKING_SECRET;
  process.env.CRM_TRACKING_SECRET = 'segredo-teste-169';
  const pool = criarPool();
  const app = express();
  app.use(express.json());
  registerCrmTrackingRoutes(app, pool);
  const server = await new Promise((resolve) => {
    const aberto = app.listen(0, '127.0.0.1', () => resolve(aberto));
  });
  try {
    await fn({ port: server.address().port, pool });
  } finally {
    await new Promise((resolve, reject) => server.close((err) => (err ? reject(err) : resolve())));
    if (anterior == null) delete process.env.CRM_TRACKING_SECRET;
    else process.env.CRM_TRACKING_SECRET = anterior;
  }
}

async function receber(port, body) {
  const resposta = await fetch(`http://127.0.0.1:${port}/api/crm/tracking/receber`, {
    method: 'POST',
    headers: { 'content-type': 'application/json', 'x-crm-secret': 'segredo-teste-169' },
    body: JSON.stringify(body),
  });
  return { status: resposta.status, json: await resposta.json() };
}

test('eventos seguidos ficam na mesma sessão', async () => {
  await comGateway(async ({ port, pool }) => {
    const primeiro = await receber(port, {
      sistema_origem: 'lepain',
      id_sessao: VISITANTE,
      tipo_evento: 'pageview',
      url_pagina: '/pt',
    });
    const segundo = await receber(port, {
      sistema_origem: 'lepain',
      id_sessao: VISITANTE,
      tipo_evento: 'pageview',
      url_pagina: '/pt/insights',
    });
    assert.equal(primeiro.status, 201);
    assert.equal(segundo.status, 201);
    assert.equal(primeiro.json.id_sessao, VISITANTE);
    assert.equal(segundo.json.id_sessao, primeiro.json.id_sessao);
    assert.equal(pool.state.sessions.size, 1);
  });
});

test('31 minutos sem evento abre sessão nova', async () => {
  await comGateway(async ({ port, pool }) => {
    const primeiro = await receber(port, {
      sistema_origem: 'lepain',
      id_sessao: VISITANTE,
      tipo_evento: 'pageview',
      url_pagina: '/pt',
    });
    assert.equal(primeiro.status, 201);
    const antigo = new Date(Date.now() - 31 * 60 * 1000).toISOString();
    for (const evento of pool.state.events) evento.criado_em = antigo;
    const sessao = pool.state.sessions.get(primeiro.json.id_sessao);
    sessao.criado_em = antigo;
    const segundo = await receber(port, {
      sistema_origem: 'lepain',
      id_sessao: VISITANTE,
      tipo_evento: 'pageview',
      url_pagina: '/pt',
    });
    assert.equal(segundo.status, 201);
    assert.notEqual(segundo.json.id_sessao, primeiro.json.id_sessao);
    assert.equal(pool.state.sessions.get(segundo.json.id_sessao).visitante_id, VISITANTE);
    assert.equal(pool.state.sessions.size, 2);
  });
});

test('utm novo abre sessão nova e a peça ganha o crédito', async () => {
  await comGateway(async ({ port, pool }) => {
    pool.state.pieces.set('peca-a', { content_id: 'peca-a' });
    pool.state.pieces.set('peca-b', { content_id: 'peca-b' });
    const primeiro = await receber(port, {
      sistema_origem: 'lepain',
      id_sessao: VISITANTE,
      tipo_evento: 'pageview',
      url_pagina: '/pt',
      utm: { content: 'peca-a' },
    });
    const segundo = await receber(port, {
      sistema_origem: 'lepain',
      id_sessao: VISITANTE,
      tipo_evento: 'pageview',
      url_pagina: '/pt',
      utm: { content: 'peca-b' },
    });
    assert.equal(primeiro.status, 201);
    assert.equal(segundo.status, 201);
    assert.notEqual(segundo.json.id_sessao, primeiro.json.id_sessao);
    assert.equal(pool.state.sessions.get(primeiro.json.id_sessao).content_id, 'peca-a');
    assert.equal(pool.state.sessions.get(segundo.json.id_sessao).content_id, 'peca-b');
    assert.equal(pool.state.sessions.get(segundo.json.id_sessao).visitante_id, VISITANTE);
  });
});
