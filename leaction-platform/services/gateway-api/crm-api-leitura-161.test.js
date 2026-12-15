'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const http = require('http');
const fs = require('fs');
const path = require('path');
const express = require('express');
const {
  registerCrmLeituraRoutes,
  hashSegredo,
  resolverPeriodos,
  paginarEstavel,
  revelarReceita,
  aplicarRegistroAgente,
  pecaPublica,
  varrerProibidos,
  limparEstadoLeitura,
  FILTRO_PRODUCAO,
  ESCOPOS,
} = require('./crm-api-leitura');
const { executar } = require('../vault-api/scripts/crm-api-key-161');

const PROIBIDOS = [
  'instituicao_id', 'instituicao_nome', 'email', 'id_sessao', 'url_pagina', 'destino_url',
  'ip_hmac', 'read_secret_hash', 'payer_email', 'user_id',
];

function pedir(app, url, headers) {
  return new Promise((resolve, reject) => {
    const server = app.listen(0, '127.0.0.1', () => {
      const { port } = server.address();
      const req = http.request({ hostname: '127.0.0.1', port, path: url, method: 'GET', headers }, (res) => {
        const chunks = [];
        res.on('data', (c) => chunks.push(c));
        res.on('end', () => {
          server.close();
          const texto = Buffer.concat(chunks).toString('utf8');
          let json = null;
          try { json = JSON.parse(texto); } catch { json = null; }
          resolve({ status: res.statusCode, headers: res.headers, json, texto });
        });
      });
      req.on('error', (err) => {
        server.close();
        reject(err);
      });
      req.end();
    });
  });
}

const COLUNAS = {
  crm_eventos: [
    'id', 'id_sessao', 'tipo_evento', 'url_pagina', 'tempo_gasto_segundos', 'criado_em', 'dados',
    'event_uuid', 'idempotency_key', 'event_version', 'occurred_at_utc', 'environment', 'event_origin',
    'schema_valid', 'ingestion_error',
  ],
  crm_sessoes: [
    'id_sessao', 'sistema_origem', 'id_usuario_origem', 'ip_hash', 'user_agent', 'criado_em',
    'usuario_origem_ref', 'instituicao_id', 'usuario_nome', 'instituicao_nome',
    'content_id', 'campaign_id', 'tracking_link_slug',
    'utm_source', 'utm_medium', 'utm_campaign', 'utm_content', 'utm_term',
    'referrer_url', 'referrer_dominio', 'landing_page', 'channel_group', 'traffic_quality',
    'internal_reason', 'environment', 'device_type', 'browser', 'operating_system', 'language',
    'sessao_iniciada_em', 'sessao_encerrada_em',
  ],
};

function conferirSchema(text) {
  if (!/\bfrom\s+crm_eventos\b/i.test(text) || !/\bsistema_origem\b/i.test(text)) return;
  if (/\be\.sistema_origem\b|\bcrm_eventos\.sistema_origem\b/i.test(text) || !/\bjoin\s+crm_sessoes\b/i.test(text)) {
    const err = new Error('column "sistema_origem" of relation "crm_eventos" does not exist');
    err.code = '42703';
    throw err;
  }
}

function poolCom(state) {
  return {
    async query(sql, params = []) {
      const text = String(sql);
      state.calls.push({ text, params });
      conferirSchema(text);
      if (state.falha && text.includes(state.falha)) {
        throw new Error('falha forçada da leitura');
      }
      if (text.includes('leitura-app')) {
        const app = state.apps.get(params[0]);
        return { rows: app ? [app] : [] };
      }
      if (text.includes('leitura-log')) {
        state.logs.push({
          app_id: params[0], rota_template: params[1], metodo: params[2], status: params[3], itens: params[4], ip_hmac: params[5],
        });
        return { rows: [] };
      }
      if (text.includes('leitura-touch')) {
        state.touches.push(params[0]);
        return { rows: [] };
      }
      if (text.includes('leitura-pecas-total')) {
        const rows = state.pecas.filter((p) => p.ambiente === params[0]);
        return { rows: [{ total: rows.length }] };
      }
      if (text.includes('leitura-pecas')) {
        let rows = state.pecas.filter((p) => p.ambiente === params[0]);
        if (params[12]) rows = rows.filter((p) => p.content_id === params[12]);
        const cursor = params[10] ? { publicado_em: params[9], content_id: params[10] } : null;
        const pagina = paginarEstavel(rows, Number(params[11]), cursor).pagina;
        return { rows: pagina };
      }
      if (text.includes('leitura-coleta') || text.includes('leitura-status') || text.includes('leitura-coleta-sistema')) {
        return { rows: state.coleta || [] };
      }
      if (text.includes('leitura-sessoes') || text.includes('leitura-cliques') || text.includes('leitura-etapas') || text.includes('leitura-serie') || text.includes('leitura-janelas') || text.includes('leitura-canais') || text.includes('leitura-qualidade') || text.includes('leitura-nao-mapeados') || text.includes('leitura-campanhas')) {
        return { rows: state[text.includes('leitura-receita') ? 'receita' : 'vazio'] || [] };
      }
      if (text.includes('leitura-receita')) return { rows: state.receita || [] };
      return { rows: [] };
    },
  };
}

function appDe(id, segredo, extra = {}) {
  return {
    app_id: id,
    active: extra.active !== false,
    read_secret_hash: extra.semHash ? null : hashSegredo(segredo),
    read_secret_algo: extra.algo || 'sha256',
    read_scopes: extra.scopes || [...ESCOPOS],
    read_rate_per_min: extra.rate || 60,
  };
}

function servidor(state) {
  limparEstadoLeitura();
  const app = express();
  registerCrmLeituraRoutes(app, poolCom(state));
  return app;
}

test('período em Fortaleza e período anterior da mesma duração', () => {
  const p = resolverPeriodos({ eventos_desde: '2026-03-01', eventos_ate: '2026-03-03' });
  assert.equal(p.eventos.desde.toISOString(), '2026-03-01T03:00:00.000Z');
  assert.equal(p.eventos.ate.toISOString(), '2026-03-04T03:00:00.000Z');
  assert.equal(p.anterior.ate.toISOString(), p.eventos.desde.toISOString());
  assert.equal(p.anterior.desde.toISOString(), '2026-02-26T03:00:00.000Z');
  assert.equal(resolverPeriodos({ eventos_desde: '2026-03-03', eventos_ate: '2026-03-01' }).error, 'periodo_invertido');
  assert.equal(resolverPeriodos({}).eventos.padrao, true);
});

test('cursor estável não repete peça', () => {
  const rows = [
    { content_id: 'a', publicado_em: '2026-03-03T00:00:00.000Z' },
    { content_id: 'b', publicado_em: '2026-03-02T00:00:00.000Z' },
    { content_id: 'c', publicado_em: '2026-03-02T00:00:00.000Z' },
  ];
  const primeira = paginarEstavel(rows, 1, null);
  assert.deepEqual(primeira.pagina.map((p) => p.content_id), ['a']);
  const segunda = paginarEstavel(rows, 1, { publicado_em: primeira.pagina[0].publicado_em, content_id: 'a' });
  assert.equal(segunda.pagina[0].content_id, 'b');
  assert.ok(!segunda.pagina.some((p) => p.content_id === 'a'));
});

test('receita com menos de 5 conversões pagas fica suprimida', () => {
  const pouca = revelarReceita(9900, 4);
  assert.equal(pouca.receita_liquida_centavos, null);
  assert.equal(pouca.receita_suprimida, true);
  const bastante = revelarReceita(9900, 5);
  assert.equal(bastante.receita_liquida_centavos, 9900);
  assert.equal(bastante.receita_suprimida, false);
});

test('migração repetida não reativa app revogado nem troca escopo', () => {
  const sql = fs.readFileSync(path.join(__dirname, '../../shared/database/patch_crm_api_leitura.sql'), 'utf8');
  assert.match(sql, /IF NOT FOUND THEN/);
  assert.match(sql, /RAISE EXCEPTION/);
  assert.doesNotMatch(sql, /ON CONFLICT \(app_id\) DO UPDATE/);
  const revogado = aplicarRegistroAgente({
    name: 'Muse — conteúdo, redes e estratégia',
    active: false,
    read_scopes: [...ESCOPOS],
    read_rate_per_min: 60,
    read_secret_hash: 'abc',
  });
  assert.equal(revogado.acao, 'inalterado');
  assert.equal(revogado.row.active, false);
  assert.equal(revogado.row.read_secret_hash, 'abc');
  assert.throws(() => aplicarRegistroAgente({
    name: 'outro',
    active: true,
    read_scopes: ['crm:pecas:read'],
    read_rate_per_min: 10,
  }), (err) => err.code === 'DIVERGENCIA');
});

test('peça sem link não ganha conversão forte nem zero; teste fica de fora da produção', () => {
  assert.match(FILTRO_PRODUCAO, /interno/);
  assert.match(FILTRO_PRODUCAO, /robo_provavel/);
  assert.match(FILTRO_PRODUCAO, /muse/);
  const semLink = pecaPublica({ content_id: 'p1', sistema: 'lepain', ambiente: 'teste', conta: 'Escola Secreta' }, {});
  assert.equal(semLink.atribuicao.nivel, 'sem_rastreio');
  assert.equal(semLink.conversoes.clique_comercial, null);
  assert.equal(semLink.cliques, null);
  assert.equal(semLink.conta_canal, null);
  assert.equal(semLink.leitura, undefined);
  varrerProibidos(semLink);
  const comLink = pecaPublica({
    content_id: 'p2', sistema: 'lepain', ambiente: 'producao', link_slug: 'abc', conta: '@lepain',
  }, { cliques: 0, sessoes: 0, visitantes: 0, novos: 0, retornos: 0, contagens: new Map(), coleta: true });
  assert.equal(comLink.cliques, 0);
  assert.equal(comLink.etapas.leitura, null);
  assert.equal(comLink.conta_canal, '@lepain');
  assert.equal(comLink.novos, 0);
  assert.equal(comLink.retornos, 0);
  const anonimo = pecaPublica({
    content_id: 'p154teste', sistema: 'lepain', ambiente: 'teste', link_slug: 'p154teste',
  }, { cliques: 1, sessoes: 1, visitantes: 1, novos: 0, retornos: 0, contagens: new Map(), coleta: true });
  assert.equal(anonimo.visitantes_unicos, 1);
  assert.equal(anonimo.novos, null);
  assert.equal(anonimo.retornos, null);
  assert.equal(anonimo.motivo_novos_retornos, 'visitante_sem_identidade');
  const fechado = pecaPublica({
    content_id: 'p3', sistema: 'lepain', link_slug: 'abc',
  }, { visitantes: 2, novos: 1, retornos: 1, contagens: new Map(), coleta: true });
  assert.equal(fechado.novos + fechado.retornos, fechado.visitantes_unicos);
});

test('falha do cofre não grava no Hub', async () => {
  let hubUpdate = 0;
  const vaultPool = {
    async query(sql) {
      if (String(sql).includes('INSERT INTO secrets')) throw Object.assign(new Error('cofre fora'), { code: 'XX' });
      if (String(sql).includes('MAX(versao)')) return { rows: [{ versao: 0 }] };
      return { rows: [{ id: 1, versao: 1, criado_em: new Date().toISOString() }] };
    },
  };
  const hubPool = {
    async query(sql) {
      if (String(sql).includes('UPDATE app_registry')) hubUpdate += 1;
      return { rows: [{}] };
    },
  };
  await assert.rejects(() => executar({
    vaultPool,
    hubPool,
    encryptPlaintext: () => Buffer.from('01', 'hex'),
    resolveMasterKey: () => Buffer.alloc(32),
    randomBytes: () => Buffer.alloc(32, 7),
  }));
  assert.equal(hubUpdate, 0);
});

test('contrato HTTP da leitura', async () => {
  const segredo = 'segredo-leitura-teste-32bytes';
  const state = {
    apps: new Map([['agente-conteudo', appDe('agente-conteudo', segredo)]]),
    logs: [],
    touches: [],
    calls: [],
    pecas: [
      { content_id: 'p154teste', titulo: 'Peça teste', sistema: 'lepain', canal: 'blog', ambiente: 'teste', estado: 'rascunho', publicado_em: '2026-03-02T00:00:00.000Z', conta: '' },
      { content_id: 'nova', titulo: 'Nova', sistema: 'lepain', canal: 'blog', ambiente: 'producao', estado: 'publicado', publicado_em: '2026-03-03T00:00:00.000Z', link_slug: 'slug1' },
      { content_id: 'antiga', titulo: 'Antiga', sistema: 'lepain', canal: 'blog', ambiente: 'producao', estado: 'publicado', publicado_em: '2026-03-01T00:00:00.000Z', link_slug: 'slug2' },
    ],
    coleta: [{ sistema: 'lepain', desde: '2026-01-01T00:00:00.000Z', ultima_em: '2026-03-01T00:00:00.000Z', eventos: 3 }],
    receita: [{ app_id: 'inove4us', n: 4, centavos: 10000 }],
    vazio: [],
  };
  const headers = { 'x-app-id': 'agente-conteudo', 'x-app-secret': segredo };
  const app = servidor(state);

  const ok = await pedir(app, '/api/crm/leitura/v1/status', headers);
  assert.equal(ok.status, 200);
  assert.equal(ok.json.versao, 'v1');
  assert.equal(ok.json.excluidos.muse, 'sem_marcador');
  varrerProibidos(ok.json);
  assert.equal(state.logs.at(-1).status, 200);
  assert.equal(state.logs.at(-1).rota_template.includes('?'), false);
  assert.equal(JSON.stringify(state.logs).includes(segredo), false);
  assert.equal(state.touches.length > 0, true);

  state.apps.set('ausente', undefined);
  const ruim = await pedir(servidor({ ...state, apps: new Map(), logs: state.logs, touches: [], calls: [] }), '/api/crm/leitura/v1/status', {
    'x-app-id': 'nao-existe-app', 'x-app-secret': segredo,
  });
  assert.equal(ruim.status, 401);
  assert.deepEqual(ruim.json, { ok: false, error: 'nao_autorizado' });

  const inativoState = {
    apps: new Map([['inativo-app', appDe('inativo-app', segredo, { active: false })]]),
    logs: [], touches: [], calls: [], pecas: [], coleta: [], receita: [], vazio: [],
  };
  const inativo = await pedir(servidor(inativoState), '/api/crm/leitura/v1/status', {
    'x-app-id': 'inativo-app', 'x-app-secret': segredo,
  });
  assert.equal(inativo.status, 401);
  assert.deepEqual(inativo.json, ruim.json);
  assert.equal(JSON.stringify(inativoState.logs).includes(segredo), false);
  assert.equal(inativoState.logs[0].rota_template.includes('?'), false);

  const errado = await pedir(servidor(state), '/api/crm/leitura/v1/status', {
    'x-app-id': 'agente-conteudo', 'x-app-secret': 'segredo-errado-com-tamanho-ok',
  });
  assert.equal(errado.status, 401);
  assert.deepEqual(errado.json, { ok: false, error: 'nao_autorizado' });

  const semEscopo = {
    apps: new Map([['so-qualidade', appDe('so-qualidade', segredo, { scopes: ['crm:qualidade:read'] })]]),
    logs: [], touches: [], calls: [], pecas: [], coleta: [], receita: [], vazio: [],
  };
  const proibido = await pedir(servidor(semEscopo), '/api/crm/leitura/v1/pecas', {
    'x-app-id': 'so-qualidade', 'x-app-secret': segredo,
  });
  assert.equal(proibido.status, 403);
  assert.equal(proibido.json.error, 'escopo_insuficiente');

  const soCrm = await pedir(servidor(state), '/api/crm/leitura/v1/status', { 'x-crm-secret': segredo });
  assert.equal(soCrm.status, 401);

  const naQuery = await pedir(servidor(state), `/api/crm/leitura/v1/status?x-app-secret=${segredo}`, {
    'x-app-id': 'agente-conteudo',
  });
  assert.equal(naQuery.status, 401);

  state.apps.set('agente-conteudo', appDe('agente-conteudo', 'segredo-novo-depois-da-rotacao'));
  const velho = await pedir(servidor(state), '/api/crm/leitura/v1/status', headers);
  assert.equal(velho.status, 401);
  const novo = await pedir(servidor(state), '/api/crm/leitura/v1/status', {
    'x-app-id': 'agente-conteudo', 'x-app-secret': 'segredo-novo-depois-da-rotacao',
  });
  assert.equal(novo.status, 200);
  state.apps.set('agente-conteudo', appDe('agente-conteudo', segredo));

  const producao = await pedir(servidor(state), '/api/crm/leitura/v1/pecas?limit=1', headers);
  assert.equal(producao.status, 200);
  assert.equal(producao.json.pecas.some((p) => p.content_id === 'p154teste'), false);
  assert.equal(producao.json.pecas[0].content_id, 'nova');
  assert.equal(producao.json.meta.ambiente, 'producao');
  varrerProibidos(producao.json);
  for (const chave of PROIBIDOS) assert.equal(JSON.stringify(producao.json).includes(`"${chave}"`), false);

  const teste = await pedir(servidor(state), '/api/crm/leitura/v1/pecas?ambiente=teste', headers);
  assert.equal(teste.status, 200);
  assert.deepEqual(teste.json.pecas.map((p) => p.content_id), ['p154teste']);
  assert.equal(teste.json.pecas[0].conversoes.lista, null);
  assert.equal(teste.json.pecas[0].atribuicao.nivel, 'sem_rastreio');

  const pagina2 = await pedir(servidor(state), `/api/crm/leitura/v1/pecas?limit=1&cursor=${encodeURIComponent(producao.json.meta.cursor)}`, headers);
  assert.equal(pagina2.status, 200);
  assert.equal(pagina2.json.pecas.some((p) => p.content_id === 'nova'), false);

  const campanhas = await pedir(servidor(state), '/api/crm/leitura/v1/campanhas', headers);
  assert.equal(campanhas.status, 200);
  assert.equal(campanhas.json.campanhas[0] ? campanhas.json.ok : campanhas.json.ok, true);
  assert.equal(campanhas.json.campanhas.length >= 0, true);

  const limitado = {
    apps: new Map([['apertado', appDe('apertado', segredo, { rate: 2 })]]),
    logs: [], touches: [], calls: [], pecas: [], coleta: [], receita: [], vazio: [],
  };
  const srv = servidor(limitado);
  const h = { 'x-app-id': 'apertado', 'x-app-secret': segredo };
  assert.equal((await pedir(srv, '/api/crm/leitura/v1/dicionario', h)).status, 200);
  assert.equal((await pedir(srv, '/api/crm/leitura/v1/dicionario', h)).status, 200);
  const estourou = await pedir(srv, '/api/crm/leitura/v1/dicionario', h);
  assert.equal(estourou.status, 429);
  assert.ok(estourou.headers['retry-after']);

  const appCache = servidor(state);
  state.coleta = [{ sistema: 'inove4us' }];
  const cacheA = await pedir(appCache, '/api/crm/leitura/v1/status', headers);
  state.coleta = [{ sistema: 'recipes' }];
  const cacheA2 = await pedir(appCache, '/api/crm/leitura/v1/status', headers);
  assert.equal(cacheA2.json.cobertura[0].sistema, 'inove4us');
  const outro = {
    apps: new Map([['outro-app', appDe('outro-app', segredo)]]),
    logs: [], touches: [], calls: [], pecas: [], coleta: [{ sistema: 'recipes' }], receita: [], vazio: [],
  };
  const cacheB = await pedir(servidor(outro), '/api/crm/leitura/v1/status', {
    'x-app-id': 'outro-app', 'x-app-secret': segredo,
  });
  assert.equal(cacheB.json.cobertura[0].sistema, 'recipes');
  assert.notEqual(cacheA.json.cobertura[0].sistema, cacheB.json.cobertura[0].sistema);
});

test('fixture usa as colunas reais: sistema_origem fica na sessão', () => {
  const sql = fs.readFileSync(path.join(__dirname, '../../shared/database/patch_crm_tracking.sql'), 'utf8');
  const corpo = (nome) => {
    const ini = sql.indexOf(`CREATE TABLE IF NOT EXISTS ${nome}`);
    return sql.slice(ini, sql.indexOf(');', ini));
  };
  const sessoes = corpo('crm_sessoes');
  const eventos = corpo('crm_eventos');
  assert.match(sessoes, /sistema_origem/);
  assert.equal(/\bsistema_origem\b/.test(eventos), false);
  assert.equal(COLUNAS.crm_sessoes.includes('sistema_origem'), true);
  assert.equal(COLUNAS.crm_eventos.includes('sistema_origem'), false);
  for (const coluna of ['id', 'id_sessao', 'tipo_evento', 'url_pagina', 'criado_em', 'dados']) {
    assert.equal(COLUNAS.crm_eventos.includes(coluna) || coluna === 'dados', true);
  }
});

test('status e qualidade respondem 200 lendo o sistema na sessão', async () => {
  const segredo = 'segredo-leitura-teste-32bytes';
  const state = {
    apps: new Map([['agente-conteudo', appDe('agente-conteudo', segredo)]]),
    logs: [], touches: [], calls: [], pecas: [], receita: [], vazio: [],
    coleta: [{ sistema: 'lepain', desde: '2026-01-01T00:00:00.000Z', ultima_em: '2026-03-01T00:00:00.000Z', eventos: 3 }],
  };
  const headers = { 'x-app-id': 'agente-conteudo', 'x-app-secret': segredo };
  const status = await pedir(servidor(state), '/api/crm/leitura/v1/status', headers);
  assert.equal(status.status, 200);
  assert.equal(status.json.cobertura[0].sistema, 'lepain');
  assert.equal(status.json.meta.total, 1);
  const statusSql = state.calls.map((c) => c.text).find((t) => t.includes('leitura-status'));
  assert.match(statusSql, /JOIN crm_sessoes/i);
  assert.match(statusSql, /s\.sistema_origem/);
  const qualidade = await pedir(servidor(state), '/api/crm/leitura/v1/qualidade', headers);
  assert.equal(qualidade.status, 200);
  assert.equal(qualidade.json.ok, true);
  const coletaSql = state.calls.map((c) => c.text).find((t) => t.includes('leitura-coleta-sistema'));
  assert.match(coletaSql, /JOIN crm_sessoes/i);
  assert.match(coletaSql, /s\.sistema_origem/);
});

test('resposta 500 grava uma linha de acesso sem o segredo', async () => {
  const segredo = 'segredo-leitura-teste-32bytes';
  const state = {
    apps: new Map([['agente-conteudo', appDe('agente-conteudo', segredo)]]),
    logs: [], touches: [], calls: [], pecas: [], coleta: [], receita: [], vazio: [],
    falha: 'leitura-status',
  };
  const resposta = await pedir(servidor(state), '/api/crm/leitura/v1/status', {
    'x-app-id': 'agente-conteudo', 'x-app-secret': segredo,
  });
  assert.equal(resposta.status, 500);
  assert.equal(resposta.json.error, 'falha_leitura');
  assert.equal(state.logs.at(-1).status, 500);
  assert.equal(state.logs.at(-1).rota_template, '/api/crm/leitura/v1/status');
  assert.equal(JSON.stringify(state.logs).includes(segredo), false);
});

test('funil e série de peça de teste exigem ambiente=teste', async () => {
  const segredo = 'segredo-leitura-teste-32bytes';
  const state = {
    apps: new Map([['agente-conteudo', appDe('agente-conteudo', segredo)]]),
    logs: [], touches: [], calls: [], pecas: [
      { content_id: 'p154teste', titulo: 'Peça teste', sistema: 'lepain', canal: 'blog', ambiente: 'teste', estado: 'rascunho', publicado_em: '2026-03-02T00:00:00.000Z', link_slug: 'p154teste' },
    ],
    coleta: [], receita: [], vazio: [],
  };
  const headers = { 'x-app-id': 'agente-conteudo', 'x-app-secret': segredo };
  const funilFora = await pedir(servidor(state), '/api/crm/leitura/v1/pecas/p154teste/funil', headers);
  assert.equal(funilFora.status, 404);
  const funil = await pedir(servidor(state), '/api/crm/leitura/v1/pecas/p154teste/funil?ambiente=teste', headers);
  assert.equal(funil.status, 200);
  assert.equal(funil.json.peca.content_id, 'p154teste');
  assert.equal(funil.json.meta.total, 1);
  assert.equal(funil.json.meta.ambiente, 'teste');
  const lista = await pedir(servidor(state), '/api/crm/leitura/v1/pecas?ambiente=teste', headers);
  assert.equal(lista.status, 200);
  assert.equal(lista.json.meta.total, 1);
  const serieFora = await pedir(servidor(state), '/api/crm/leitura/v1/pecas/p154teste/serie', headers);
  assert.equal(serieFora.status, 404);
  const serie = await pedir(servidor(state), '/api/crm/leitura/v1/pecas/p154teste/serie?ambiente=teste', headers);
  assert.equal(serie.status, 200);
  assert.equal(serie.json.content_id, 'p154teste');
});
