'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const express = require('express');
const { classificarEvento } = require('./crm-funcionalidades');
const {
  classificarTrafego,
  montarOrigemSessao,
  normalizarUtm,
  registerCrmTrackingRoutes,
  resolverChannelGroup,
  sanitizarIngestaoLoja,
} = require('./crm-tracking');

const SESSAO = '11111111-1111-4111-8111-111111111111';

test('resolverChannelGroup cobre pago, social, campanha, busca, proprio, direto, referencia e desconhecido', () => {
  const declarado = (extra) => ({ declarouOrigem: true, ...extra });
  assert.equal(
    resolverChannelGroup(declarado({ utm: { source: 'google', medium: 'cpc' } })),
    'google_pago'
  );
  assert.equal(
    resolverChannelGroup(declarado({ utm: { source: 'instagram', medium: 'social' } })),
    'instagram_organico'
  );
  assert.equal(
    resolverChannelGroup(declarado({ utm: { source: 'meta', medium: 'paid_social' } })),
    'meta_pago'
  );
  assert.equal(resolverChannelGroup(declarado({ utm: { campaign: 'lancamento' } })), 'campanha_outros');
  assert.equal(resolverChannelGroup(declarado({ referrerDominio: 'google.com.br' })), 'busca_organica');
  assert.equal(resolverChannelGroup(declarado({ referrerDominio: 'www.lojadepaes.com.br' })), 'proprio');
  assert.equal(resolverChannelGroup(declarado({})), 'direto');
  assert.equal(resolverChannelGroup(declarado({ referrerDominio: 'news.example.com' })), 'referencia');
  assert.equal(resolverChannelGroup(declarado({ referrerDominio: 12 })), 'desconhecido');
  assert.equal(resolverChannelGroup({}), 'desconhecido');
  assert.equal(
    resolverChannelGroup({ declarouOrigem: false, referrerDominio: 'google.com.br' }),
    'desconhecido'
  );
});

test('classificarTrafego: qa vence environment, que vence crawler, que vence lista interna', () => {
  const anteriorRefs = process.env.CRM_REFS_INTERNAS;
  const anteriorIps = process.env.CRM_IP_HASHES_INTERNOS;
  process.env.CRM_REFS_INTERNAS = 'interno-1';
  process.env.CRM_IP_HASHES_INTERNOS = 'hash-interno';
  const bot = 'Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)';
  try {
    assert.deepEqual(
      classificarTrafego({
        qa: true,
        environment: 'homologacao',
        userAgent: bot,
        usuarioRef: 'interno-1',
        ipHash: 'hash-interno',
      }),
      { traffic_quality: 'teste', internal_reason: 'parametro_qa' }
    );
    assert.deepEqual(
      classificarTrafego({
        qa: false,
        environment: 'homologacao',
        userAgent: bot,
        usuarioRef: 'interno-1',
        ipHash: 'hash-interno',
      }),
      { traffic_quality: 'teste', internal_reason: 'parametro_qa' }
    );
    assert.deepEqual(
      classificarTrafego({
        environment: 'producao',
        userAgent: bot,
        usuarioRef: 'interno-1',
        ipHash: 'hash-interno',
      }),
      { traffic_quality: 'robo_provavel', internal_reason: 'user_agent' }
    );
    assert.equal(
      classificarTrafego({
        environment: 'producao',
        userAgent: 'Mozilla/5.0',
        usuarioRef: 'interno-1',
        ipHash: 'hash-interno',
      }).internal_reason,
      'usuario_interno'
    );
    assert.equal(
      classificarTrafego({
        environment: 'producao',
        userAgent: 'Mozilla/5.0',
        usuarioRef: 'visitante',
        ipHash: 'hash-interno',
      }).internal_reason,
      'ip_marcado'
    );
    assert.deepEqual(
      classificarTrafego({
        userAgent: 'Mozilla/5.0',
        usuarioRef: 'visitante',
        ipHash: 'outro',
        declarouOrigem: true,
      }),
      { traffic_quality: 'real', internal_reason: null }
    );
    assert.deepEqual(
      classificarTrafego({
        userAgent: 'Mozilla/5.0',
        usuarioRef: 'visitante',
        ipHash: 'outro',
        declarouOrigem: false,
      }),
      { traffic_quality: 'desconhecido', internal_reason: null }
    );
  } finally {
    if (anteriorRefs == null) delete process.env.CRM_REFS_INTERNAS;
    else process.env.CRM_REFS_INTERNAS = anteriorRefs;
    if (anteriorIps == null) delete process.env.CRM_IP_HASHES_INTERNOS;
    else process.env.CRM_IP_HASHES_INTERNOS = anteriorIps;
  }
});

test('UTM entra em minusculas, sem acento, cortada, e vazio vira nulo', () => {
  const utm = normalizarUtm({
    source: '  Google  ',
    medium: 'CPC',
    campaign: 'Pão de campanha',
    content: '',
    term: 'x'.repeat(300),
  });
  assert.equal(utm.source, 'google');
  assert.equal(utm.medium, 'cpc');
  assert.equal(utm.campaign, 'pao de campanha');
  assert.equal(utm.content, null);
  assert.equal(utm.term.length, 255);
});

test('loja e as demais origens limpam segredo na URL nova', () => {
  const loja = sanitizarIngestaoLoja('lojadepaes', {
    usuario: { ref: 'hash', intId: null },
    referrer_url: 'https://google.com/search?q=pao&token=abc&email=pessoa%40padaria.com',
    landing_page: '/pedido?page=1&senha=x&next=aluno%40escola.com',
    utm: { source: 'pessoa@padaria.com', medium: 'cpc' },
  });
  assert.equal(loja.referrer_url, 'https://google.com/search?q=pao');
  assert.equal(loja.landing_page, '/pedido?page=1');
  assert.equal(loja.utm.source, null);
  assert.equal(loja.utm.medium, 'cpc');

  const inove = sanitizarIngestaoLoja('inove4us', {
    usuario: { ref: '21', intId: 21 },
    landing_page: '/aula?token=1&ok=2',
    utm: { source: 'Boletim' },
  });
  assert.equal(inove.landing_page, '/aula?ok=2');
  assert.equal(inove.utm.source, 'Boletim');
  assert.equal(inove.usuario.ref, '21');
});

function criarPool() {
  const sessions = new Map();
  let evento = 0;
  const client = {
    async query(sql, params = []) {
      const text = String(sql);
      if (/^\s*(BEGIN|COMMIT|ROLLBACK)\b/i.test(text)) return { rows: [] };
      if (text.includes('INSERT INTO crm_sessoes')) {
        const id = params[0];
        if (!sessions.has(id)) {
          const cols = text
            .match(/INSERT INTO crm_sessoes \(([\s\S]*?)\)\s*VALUES/i)[1]
            .split(',')
            .map((col) => col.trim())
            .filter(Boolean);
          const row = {};
          cols.forEach((col, index) => {
            row[col] = params[index];
          });
          sessions.set(id, row);
        }
        return { rows: [] };
      }
      if (text.includes('UPDATE crm_sessoes')) {
        const row = sessions.get(params[0]);
        const coalesce = /(\w+)\s*=\s*COALESCE\(\s*\1\s*,\s*\$(\d+)/gi;
        let match = coalesce.exec(text);
        while (match) {
          const coluna = match[1];
          const valor = params[Number(match[2]) - 1];
          if (row[coluna] == null) row[coluna] = valor;
          match = coalesce.exec(text);
        }
        const encerra = text.match(/sessao_encerrada_em\s*=\s*\$(\d+)/i);
        if (encerra && !/COALESCE\(\s*sessao_encerrada_em/i.test(text)) {
          row.sessao_encerrada_em = params[Number(encerra[1]) - 1];
        }
        return { rows: [] };
      }
      if (text.includes('INSERT INTO crm_eventos')) {
        evento += 1;
        return {
          rows: [{ id: evento, criado_em: new Date(Date.UTC(2026, 11, 14, 13, 40, evento)) }],
        };
      }
      return { rows: [] };
    },
    release() {},
  };
  return {
    sessions,
    async connect() {
      return client;
    },
    async query() {
      return { rows: [] };
    },
  };
}

async function comGateway(fn) {
  const anterior = process.env.CRM_TRACKING_SECRET;
  process.env.CRM_TRACKING_SECRET = 'segredo-teste-152';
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
      'x-crm-secret': 'segredo-teste-152',
    },
    body: JSON.stringify(body),
  });
  const json = await resposta.json();
  return { status: resposta.status, json };
}

test('a primeira origem da sessao nao e sobrescrita pelo evento seguinte', async () => {
  await comGateway(async ({ port, pool }) => {
    const primeiro = await postar(port, {
      sistema_origem: 'lojadepaes',
      id_sessao: SESSAO,
      tipo_evento: 'pageview',
      url_pagina: '/',
      utm: { source: 'Google', medium: 'cpc', campaign: 'Pão' },
      referrer_url: 'https://news.example.com/a?token=segredo',
    });
    assert.equal(primeiro.status, 201);
    const segundo = await postar(port, {
      sistema_origem: 'lojadepaes',
      id_sessao: SESSAO,
      tipo_evento: 'pageview',
      url_pagina: '/pedido',
      utm: { source: 'facebook', medium: 'cpc', campaign: 'outra' },
      referrer_url: 'https://google.com/',
      qa: true,
    });
    assert.equal(segundo.status, 201);
    const sessao = pool.sessions.get(SESSAO);
    assert.equal(sessao.utm_source, 'google');
    assert.equal(sessao.utm_campaign, 'pao');
    assert.equal(sessao.channel_group, 'google_pago');
    assert.equal(sessao.traffic_quality, 'real');
    assert.equal(sessao.referrer_dominio, 'news.example.com');
    assert.equal(String(sessao.referrer_url).includes('token'), false);
    assert.equal(sessao.sessao_iniciada_em.toISOString(), '2026-12-14T13:40:01.000Z');
    assert.equal(sessao.sessao_encerrada_em.toISOString(), '2026-12-14T13:40:02.000Z');
  });
});

test('o contrato antigo, sem campo novo, continua respondendo 201', async () => {
  await comGateway(async ({ port, pool }) => {
    const resposta = await postar(port, {
      sistema_origem: 'inove4us',
      id_sessao: SESSAO,
      tipo_evento: 'pageview',
      url_pagina: '/mesa-do-inovador',
    });
    assert.equal(resposta.status, 201);
    assert.equal(resposta.json.ok, true);
    assert.equal(resposta.json.id_sessao, SESSAO);
    const origem = montarOrigemSessao({ body: {}, userAgent: '', usuarioRef: null, ipHash: 'x' });
    assert.equal(origem.channel_group, 'desconhecido');
    assert.equal(origem.traffic_quality, 'desconhecido');
    assert.equal(origem.environment, 'producao');
    const sessao = pool.sessions.get(SESSAO);
    assert.equal(sessao.utm_source, null);
    assert.equal(sessao.referrer_url, null);
    assert.equal(sessao.landing_page, null);
    assert.equal(sessao.channel_group, 'desconhecido');
    assert.equal(sessao.traffic_quality, 'desconhecido');
    assert.equal(sessao.environment, 'producao');
  });
});

test('corpo sem bloco de origem fica desconhecido, nao direto', async () => {
  await comGateway(async ({ port, pool }) => {
    const resposta = await postar(port, {
      sistema_origem: 'lojadepaes',
      id_sessao: SESSAO,
      tipo_evento: 'pageview',
      url_pagina: '/',
    });
    assert.equal(resposta.status, 201);
    const sessao = pool.sessions.get(SESSAO);
    assert.equal(sessao.channel_group, 'desconhecido');
    assert.equal(sessao.traffic_quality, 'desconhecido');
  });
});

test('referrer vazio declarado e direto de verdade, com trafego real', async () => {
  await comGateway(async ({ port, pool }) => {
    const resposta = await postar(port, {
      sistema_origem: 'lojadepaes',
      id_sessao: SESSAO,
      tipo_evento: 'pageview',
      url_pagina: '/',
      referrer_url: '',
    });
    assert.equal(resposta.status, 201);
    const sessao = pool.sessions.get(SESSAO);
    assert.equal(sessao.channel_group, 'direto');
    assert.equal(sessao.traffic_quality, 'real');
  });
});

test('qa sem origem declarada continua teste e vence a ausencia', async () => {
  await comGateway(async ({ port, pool }) => {
    const resposta = await postar(port, {
      sistema_origem: 'inove4us',
      id_sessao: SESSAO,
      tipo_evento: 'pageview',
      url_pagina: '/mesa-do-inovador',
      qa: true,
    });
    assert.equal(resposta.status, 201);
    const sessao = pool.sessions.get(SESSAO);
    assert.equal(sessao.traffic_quality, 'teste');
    assert.equal(sessao.internal_reason, 'parametro_qa');
    assert.equal(sessao.channel_group, 'desconhecido');
  });
});

test('eventos que estavam no limbo entram na funcionalidade do proprio sistema', () => {
  const cls = (sistema, tipo) =>
    classificarEvento({ sistema_origem: sistema, tipo_evento: tipo, url_pagina: '/' });
  assert.equal(cls('inove4us-school', 'escola_gratuita_criada').chave, 'escola_gratuita');
  assert.equal(cls('lojadepaes', 'carrinho_adicionar').chave, 'pedido');
  assert.equal(cls('lojadepaes', 'criar_pao_iniciar').chave, 'crie_seu_pao');
  assert.equal(cls('lojadepaes', 'gigio_abrir').chave, 'gigio');
  assert.equal(cls('centraldopadeiro', 'gigio_abrir').chave, 'gigio');
  assert.equal(cls('centraldopadeiro', 'gigio_perguntar').chave, 'gigio');
  assert.equal(cls('centraldopadeiro', 'cta_recipes').chave, 'recipes');
  assert.equal(cls('lepain', 'rn_quero').chave, 'right_now');
  assert.equal(cls('recipes', 'tela_hoje').chave, 'hoje');
  assert.equal(cls('recipes', 'tela_entradas').chave, 'entradas');
  assert.equal(cls('recipes', 'tela_producao').chave, 'producao');
  assert.equal(cls('inove4us-school', 'conta_snapshot').excluido, true);
  assert.equal(cls('recipes', 'conta_snapshot').excluido, true);
});
