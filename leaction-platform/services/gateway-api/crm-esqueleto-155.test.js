'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const express = require('express');
const { FUNCIONALIDADES } = require('./crm-funcionalidades');
const { registerCrmTrackingRoutes } = require('./crm-tracking');

const SESSAO = '15500000-0000-4000-8000-000000000155';
const OUTRA = '15500000-0000-4000-8000-000000000156';
const UUID_EVENTO = '15500000-0000-4000-8000-0000000000aa';

function criarPool() {
  const state = { events: [], fila: new Map(), duplicados: 0 };

  async function query(sql, params = []) {
    const text = String(sql);
    if (/^\s*(BEGIN|COMMIT|ROLLBACK)\b/i.test(text)) return { rows: [] };
    if (text.includes('INSERT INTO crm_eventos_duplicados')) {
      state.duplicados += 1;
      return { rows: [] };
    }
    if (text.includes('INSERT INTO crm_eventos_nao_mapeados')) {
      const chave = `${params[0]}|${params[1]}`;
      const atual = state.fila.get(chave) || { qtd: 0, ultima_em: null, sistema: params[0], tipo: params[1] };
      atual.qtd += 1;
      atual.ultima_em = new Date().toISOString();
      state.fila.set(chave, atual);
      return { rows: [] };
    }
    if (text.includes('FROM crm_eventos_nao_mapeados')) {
      const atual = state.fila.get(`${params[0]}|${params[1]}`);
      return { rows: atual ? [atual] : [] };
    }
    if (text.includes('FROM crm_eventos') && text.includes('idempotency_key')) {
      const row = state.events.find(
        (ev) => (params[0] && ev.event_uuid === params[0]) || (params[1] && ev.idempotency_key === params[1])
      );
      return { rows: row ? [{ id: row.id, criado_em: row.criado_em }] : [] };
    }
    if (text.includes('INSERT INTO crm_sessoes') || text.includes('UPDATE crm_sessoes')) {
      return { rows: [] };
    }
    if (text.includes('UPDATE crm_eventos SET occurred_at_utc')) {
      const ev = state.events.find((item) => item.id === params[0]);
      if (ev && !ev.occurred_at) ev.occurred_at = ev.criado_em;
      return { rows: [] };
    }
    if (text.includes('INSERT INTO crm_eventos')) {
      const row = {
        id: state.events.length + 1,
        tipo: params[1],
        event_uuid: params[5],
        idempotency_key: params[6],
        occurred_at: params[8],
        schema_valid: params[11],
        ingestion_error: params[12],
        criado_em: new Date().toISOString(),
      };
      state.events.push(row);
      return { rows: [{ id: row.id, criado_em: row.criado_em }] };
    }
    return { rows: [] };
  }

  return {
    state,
    async connect() {
      return { query, release() {} };
    },
    query,
  };
}

async function comGateway(fn) {
  const anterior = process.env.CRM_TRACKING_SECRET;
  process.env.CRM_TRACKING_SECRET = 'segredo-teste-155';
  const pool = criarPool();
  const app = express();
  app.use(express.json());
  registerCrmTrackingRoutes(app, pool);
  const server = await new Promise((resolve) => {
    const aberto = app.listen(0, '127.0.0.1', () => resolve(aberto));
  });
  const { port } = server.address();
  try {
    await fn({ port, pool });
  } finally {
    await new Promise((resolve, reject) => server.close((err) => (err ? reject(err) : resolve())));
    if (anterior == null) delete process.env.CRM_TRACKING_SECRET;
    else process.env.CRM_TRACKING_SECRET = anterior;
  }
}

async function postar(port, body) {
  const resposta = await fetch(`http://127.0.0.1:${port}/api/crm/tracking/receber`, {
    method: 'POST',
    headers: {
      'content-type': 'application/json',
      'x-crm-secret': 'segredo-teste-155',
    },
    body: JSON.stringify(body),
  });
  const json = await resposta.json();
  return { status: resposta.status, json };
}

function base(extra) {
  return {
    sistema_origem: 'inove4us',
    id_sessao: SESSAO,
    tipo_evento: 'pageview',
    url_pagina: '/mesa-do-inovador',
    ...extra,
  };
}

test('mesma idempotency_key duas vezes grava uma linha e a segunda responde duplicado', async () => {
  await comGateway(async ({ port, pool }) => {
    const primeiro = await postar(port, base({ idempotency_key: 'chave-155', tipo_evento: 'pageview' }));
    const segundo = await postar(port, base({
      idempotency_key: 'chave-155',
      id_sessao: OUTRA,
      tipo_evento: 'pageview',
    }));
    assert.equal(primeiro.status, 201);
    assert.equal(segundo.status, 200);
    assert.equal(segundo.json.duplicado, true);
    assert.equal(segundo.json.id_evento, primeiro.json.id_evento);
    assert.equal(pool.state.events.length, 1);
    assert.equal(pool.state.duplicados, 1);
  });
});

test('mesmo event_uuid duas vezes grava uma linha e a segunda responde duplicado', async () => {
  await comGateway(async ({ port, pool }) => {
    const primeiro = await postar(port, base({ event_uuid: UUID_EVENTO }));
    const segundo = await postar(port, base({ event_uuid: UUID_EVENTO, id_sessao: OUTRA }));
    assert.equal(primeiro.status, 201);
    assert.equal(segundo.status, 200);
    assert.equal(segundo.json.duplicado, true);
    assert.equal(segundo.json.id_evento, primeiro.json.id_evento);
    assert.equal(pool.state.events.length, 1);
  });
});

test('evento sem definição é gravado e entra na fila', async () => {
  await comGateway(async ({ port, pool }) => {
    const resposta = await postar(port, base({ tipo_evento: 'tipo_solto_155', url_pagina: '/qualquer' }));
    assert.equal(resposta.status, 201);
    assert.equal(pool.state.events.length, 1);
    assert.equal(pool.state.events[0].tipo, 'tipo_solto_155');
    const fila = pool.state.fila.get('inove4us|tipo_solto_155');
    assert.equal(fila.qtd, 1);
  });
});

test('conta_snapshot é gravado e fica fora da fila', async () => {
  await comGateway(async ({ port, pool }) => {
    const resposta = await postar(port, base({ tipo_evento: 'conta_snapshot' }));
    assert.equal(resposta.status, 201);
    assert.equal(pool.state.events.length, 1);
    assert.equal(pool.state.events[0].tipo, 'conta_snapshot');
    assert.equal(pool.state.fila.size, 0);
  });
});

test('propriedade obrigatória faltando grava schema_valid false e ingestion_error', async () => {
  const extra = {
    chave: 'contrato_155',
    rotulo: 'Contrato de teste',
    sistema: 'inove4us',
    tipos: ['evento_contrato_155'],
    paginas: [],
    obrigatorios: ['motivo'],
  };
  FUNCIONALIDADES.push(extra);
  try {
    await comGateway(async ({ port, pool }) => {
      const resposta = await postar(port, base({
        tipo_evento: 'evento_contrato_155',
        dados: { outro: 'valor' },
      }));
      assert.equal(resposta.status, 201);
      const ev = pool.state.events[0];
      assert.equal(ev.schema_valid, false);
      assert.match(ev.ingestion_error, /motivo/);
      assert.equal(pool.state.fila.size, 0);
    });
  } finally {
    const indice = FUNCIONALIDADES.indexOf(extra);
    if (indice >= 0) FUNCIONALIDADES.splice(indice, 1);
  }
});

test('alerta de conversão não mapeada dispara uma vez só no mesmo dia', async () => {
  await comGateway(async ({ port, pool }) => {
    const erros = [];
    const original = console.error;
    console.error = (...args) => {
      erros.push(args);
    };
    try {
      const primeiro = await postar(port, base({ tipo_evento: 'pedido_fantasma_155', url_pagina: '/x' }));
      const segundo = await postar(port, base({
        tipo_evento: 'pedido_fantasma_155',
        url_pagina: '/x',
        id_sessao: OUTRA,
      }));
      assert.equal(primeiro.status, 201);
      assert.equal(segundo.status, 201);
    } finally {
      console.error = original;
    }
    const alertas = erros.filter((args) => args[0] === '[crm/alerta] conversao nao mapeada');
    assert.equal(alertas.length, 1);
    assert.equal(pool.state.fila.get('inove4us|pedido_fantasma_155').qtd, 2);
    assert.equal(pool.state.events.length, 2);
  });
});

test('contrato antigo, sem nenhum campo novo, responde 201', async () => {
  await comGateway(async ({ port, pool }) => {
    const resposta = await postar(port, {
      sistema_origem: 'inove4us',
      id_sessao: SESSAO,
      tipo_evento: 'pageview',
      url_pagina: '/mesa-do-inovador',
    });
    assert.equal(resposta.status, 201);
    assert.equal(resposta.json.ok, true);
    assert.equal(resposta.json.duplicado, undefined);
    assert.equal(pool.state.events.length, 1);
    assert.equal(pool.state.events[0].event_uuid, null);
    assert.equal(pool.state.events[0].idempotency_key, null);
    assert.equal(pool.state.fila.size, 0);
  });
});
