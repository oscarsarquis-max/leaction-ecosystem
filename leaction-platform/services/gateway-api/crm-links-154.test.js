'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const express = require('express');
const { registerCrmTrackingRoutes } = require('./crm-tracking');
const { registerCrmLinksRoutes } = require('./crm-links');

const SESSAO = '22222222-2222-4222-8222-222222222222';
const HOME = 'https://centraldopadeiro.com.br/';

function criarPool() {
  const state = {
    pieces: new Map(),
    campaigns: new Map(),
    links: new Map(),
    sessions: new Map(),
    events: [],
    failClique: false,
  };

  function naJanela(quando, params) {
    const t = new Date(quando).getTime();
    return t >= new Date(params[1]).getTime() && t < new Date(params[2]).getTime();
  }

  async function query(sql, params = []) {
    const text = String(sql);
    if (state.failClique && (text.includes('SET cliques = cliques + 1') || text.includes("'link_clicado'"))) {
      throw new Error('banco indisponivel');
    }
    if (text.includes('INSERT INTO crm_content_pieces')) {
      const row = {
        content_id: params[0],
        sistema: params[1],
        conta: params[2],
        canal: params[3],
        formato: params[4],
        titulo: params[5],
        gancho: params[6],
        tema: params[7],
        publico: params[8],
        hipotese: params[9],
        cta: params[10],
        destino_url: params[11],
        organico_ou_pago: params[12],
        parceiro: params[13],
        publicado_em: params[14],
        url_publica: params[15],
        id_plataforma: params[16],
        estado: params[17],
        criado_em: new Date().toISOString(),
        atualizado_em: null,
      };
      state.pieces.set(row.content_id, row);
      return { rows: [row] };
    }
    if (text.includes('INSERT INTO crm_campaigns')) {
      const row = {
        campaign_id: params[0],
        nome: params[1],
        estado: params[9],
        criado_em: new Date().toISOString(),
      };
      state.campaigns.set(row.campaign_id, row);
      return { rows: [row] };
    }
    if (text.includes('INSERT INTO crm_tracking_links')) {
      const row = {
        slug: params[0],
        destino_url: params[1],
        content_id: params[2],
        campaign_id: params[3],
        utm_source: params[4],
        utm_medium: params[5],
        utm_campaign: params[6],
        utm_content: params[7],
        utm_term: params[8],
        ativo: params[9],
        cliques: 0,
        primeiro_clique_em: null,
        ultimo_clique_em: null,
      };
      state.links.set(row.slug, row);
      return { rows: [row] };
    }
    if (text.includes('SET cliques = cliques + 1')) {
      const row = state.links.get(params[0]);
      if (row) {
        row.cliques += 1;
        const agora = new Date().toISOString();
        row.primeiro_clique_em = row.primeiro_clique_em || agora;
        row.ultimo_clique_em = agora;
      }
      return { rows: [] };
    }
    if (text.includes('INSERT INTO crm_eventos') && text.includes("'link_clicado'")) {
      state.events.push({
        tipo_evento: 'link_clicado',
        dados: JSON.parse(params[0]),
        criado_em: new Date().toISOString(),
        id_sessao: null,
      });
      return { rows: [] };
    }
    if (text.includes('FROM crm_tracking_links') && text.includes('destino_url') && text.includes('WHERE slug = $1')) {
      const row = state.links.get(params[0]);
      return { rows: row ? [row] : [] };
    }
    if (text.includes('FROM crm_tracking_links') && text.includes('ativo IS TRUE')) {
      const rows = [...state.links.values()].filter((row) => row.content_id === params[0] && row.ativo !== false);
      return { rows };
    }
    if (text.includes('UPDATE crm_content_pieces') && text.includes('patch_peca')) {
      const row = state.pieces.get(params[0]);
      if (!row) return { rows: [] };
      for (const match of text.matchAll(/(\w+)\s*=\s*\$(\d+)/g)) {
        if (match[1] === 'atualizado_em') continue;
        row[match[1]] = params[Number(match[2]) - 1];
      }
      row.atualizado_em = new Date().toISOString();
      return { rows: [{ ...row }] };
    }
    if (text.includes('UPDATE crm_tracking_links') && text.includes('destino_url = $2')) {
      for (const row of state.links.values()) {
        if (row.content_id === params[0] && row.ativo !== false) row.destino_url = params[1];
      }
      return { rows: [] };
    }
    if (text.includes('FROM crm_content_pieces WHERE content_id = $1')) {
      const row = state.pieces.get(params[0]);
      return { rows: row ? [{ ...row }] : [] };
    }
    if (text.includes("tipo_evento = 'link_clicado'")) {
      const n = state.events.filter(
        (ev) => ev.tipo_evento === 'link_clicado'
          && ev.dados.content_id === params[0]
          && ev.dados.robo !== true
          && naJanela(ev.criado_em, params)
      ).length;
      return { rows: [{ n }] };
    }
    if (text.includes('FROM crm_sessoes') && text.includes('COUNT(*)') && !text.includes('JOIN')) {
      const n = [...state.sessions.values()].filter((row) => {
        if (row.content_id !== params[0]) return false;
        if (!text.includes('crm_eventos')) return naJanela(row.criado_em, params);
        const inicio = row.sessao_iniciada_em || row.criado_em;
        const eventoNoPeriodo = state.events.some(
          (ev) => ev.id_sessao === row.id_sessao && naJanela(ev.criado_em, params)
        );
        return naJanela(inicio, params) || eventoNoPeriodo;
      }).length;
      return { rows: [{ n }] };
    }
    if (text.includes("tipo_evento = 'pageview'") && text.includes('tempo_gasto_segundos > 0')) {
      return { rows: [{ n: 0 }] };
    }
    if (text.includes("LIKE 'cta_%'")) return { rows: [{ n: 0 }] };
    if (text.includes('pagamento_aprovado')) {
      const n = state.events.filter(
        (ev) => ev.tipo_evento === 'pagamento_aprovado'
          && ev.content_id === params[0]
          && naJanela(ev.criado_em, params)
      ).length;
      return { rows: [{ n }] };
    }
    if (text.includes('INSERT INTO crm_sessoes')) {
      return guardarSessao(text, params);
    }
    if (text.includes('UPDATE crm_sessoes')) {
      return atualizarSessao(text, params);
    }
    if (text.includes('INSERT INTO crm_eventos')) {
      state.events.push({
        tipo_evento: params[1],
        criado_em: new Date().toISOString(),
        content_id: null,
      });
      return { rows: [{ id: state.events.length, criado_em: new Date() }] };
    }
    return { rows: [] };
  }

  function guardarSessao(text, params) {
    const id = params[0];
    if (!state.sessions.has(id)) {
      const cols = text.match(/INSERT INTO crm_sessoes \(([\s\S]*?)\)\s*VALUES/i)[1]
        .split(',')
        .map((col) => col.trim())
        .filter(Boolean);
      const row = { criado_em: new Date().toISOString() };
      cols.forEach((col, index) => {
        row[col] = params[index];
      });
      state.sessions.set(id, row);
    }
    return { rows: [] };
  }

  function atualizarSessao(text, params) {
    const row = state.sessions.get(params[0]);
    const coalesce = /(\w+)\s*=\s*COALESCE\(\s*\1\s*,\s*\$(\d+)/gi;
    let match = coalesce.exec(text);
    while (match) {
      const coluna = match[1];
      const valor = params[Number(match[2]) - 1];
      if (row && row[coluna] == null) row[coluna] = valor;
      match = coalesce.exec(text);
    }
    return { rows: [] };
  }

  const client = {
    query,
    release() {},
  };
  return {
    state,
    async connect() {
      return client;
    },
    query,
  };
}

async function comGateway(fn) {
  const anteriorSecret = process.env.CRM_TRACKING_SECRET;
  const anteriorHome = process.env.CRM_LINK_HOME;
  process.env.CRM_TRACKING_SECRET = 'segredo-teste-154';
  process.env.CRM_LINK_HOME = HOME;
  const pool = criarPool();
  const app = express();
  app.use(express.json());
  registerCrmTrackingRoutes(app, pool);
  registerCrmLinksRoutes(app, pool);
  const server = await new Promise((resolve) => {
    const aberto = app.listen(0, '127.0.0.1', () => resolve(aberto));
  });
  const { port } = server.address();
  try {
    await fn({ port, pool });
  } finally {
    await new Promise((resolve, reject) => server.close((err) => (err ? reject(err) : resolve())));
    if (anteriorSecret == null) delete process.env.CRM_TRACKING_SECRET;
    else process.env.CRM_TRACKING_SECRET = anteriorSecret;
    if (anteriorHome == null) delete process.env.CRM_LINK_HOME;
    else process.env.CRM_LINK_HOME = anteriorHome;
  }
}

async function postar(port, caminho, body) {
  const resposta = await fetch(`http://127.0.0.1:${port}${caminho}`, {
    method: 'POST',
    headers: {
      'content-type': 'application/json',
      'x-crm-secret': 'segredo-teste-154',
    },
    body: JSON.stringify(body),
  });
  const json = await resposta.json();
  return { status: resposta.status, json };
}

async function abrir(port, slug, opts = {}) {
  const resposta = await fetch(`http://127.0.0.1:${port}/r/${slug}`, {
    method: opts.method || 'GET',
    headers: opts.headers || {},
    redirect: 'manual',
  });
  await esperarClique(opts.pool, opts.esperados);
  return resposta;
}

async function esperarClique(pool, esperados) {
  if (!pool || esperados == null) {
    await new Promise((resolve) => setImmediate(resolve));
    return;
  }
  for (let i = 0; i < 40; i += 1) {
    const n = pool.state.events.filter((ev) => ev.tipo_evento === 'link_clicado').length;
    if (n >= esperados) return;
    await new Promise((resolve) => setTimeout(resolve, 15));
  }
}

test('clique registrado e UTM anexada ao destino', async () => {
  await comGateway(async ({ port, pool }) => {
    assert.equal((await postar(port, '/api/crm/conteudo', {
      content_id: 'peca154',
      titulo: 'Reel de prova',
      canal: 'instagram',
      formato: 'reel',
    })).status, 201);
    assert.equal((await postar(port, '/api/crm/campanhas', {
      campaign_id: 'camp154',
      nome: 'Prova 154',
    })).status, 201);
    assert.equal((await postar(port, '/api/crm/links', {
      slug: 'peca154',
      destino_url: 'https://lepain.lojadepaes.com.br/pt',
      content_id: 'peca154',
      campaign_id: 'camp154',
      utm_source: 'instagram',
      utm_medium: 'social',
      utm_campaign: 'camp154',
      utm_content: 'peca154',
      utm_term: 'pao',
    })).status, 201);

    const resposta = await abrir(port, 'peca154');
    assert.equal(resposta.status, 302);
    const destino = new URL(resposta.headers.get('location'));
    assert.equal(destino.origin + destino.pathname, 'https://lepain.lojadepaes.com.br/pt');
    assert.equal(destino.searchParams.get('utm_source'), 'instagram');
    assert.equal(destino.searchParams.get('utm_medium'), 'social');
    assert.equal(destino.searchParams.get('utm_campaign'), 'camp154');
    assert.equal(destino.searchParams.get('utm_content'), 'peca154');
    assert.equal(destino.searchParams.get('utm_term'), 'pao');

    const link = pool.state.links.get('peca154');
    assert.equal(link.cliques, 1);
    assert.ok(link.primeiro_clique_em);
    assert.ok(link.ultimo_clique_em);
    const evento = pool.state.events.find((ev) => ev.tipo_evento === 'link_clicado');
    assert.deepEqual(evento.dados, {
      slug: 'peca154',
      content_id: 'peca154',
      campaign_id: 'camp154',
    });
    assert.equal(evento.id_sessao, null);
  });
});

test('slug inválido redireciona sem erro', async () => {
  await comGateway(async ({ port, pool }) => {
    await postar(port, '/api/crm/links', {
      slug: 'inativo154',
      destino_url: 'https://gestao.lojadepaes.com.br/plano?token=nao-entra',
      ativo: false,
    });
    const ausente = await abrir(port, 'nao-existe-154');
    assert.equal(ausente.status, 302);
    assert.equal(ausente.headers.get('location'), HOME);
    const ruim = await abrir(port, '!!');
    assert.equal(ruim.status, 302);
    assert.equal(ruim.headers.get('location'), HOME);
    const inativo = await abrir(port, 'inativo154');
    assert.equal(inativo.status, 302);
    assert.equal(inativo.headers.get('location'), 'https://gestao.lojadepaes.com.br/');
    assert.equal(pool.state.links.get('inativo154').cliques, 0);
    assert.equal(pool.state.events.some((ev) => ev.tipo_evento === 'link_clicado'), false);
  });
});

test('falha de gravação ainda redireciona', async () => {
  await comGateway(async ({ port, pool }) => {
    await postar(port, '/api/crm/links', {
      slug: 'falha154',
      destino_url: 'https://lepain.lojadepaes.com.br/pt',
      utm_source: 'blog',
      utm_medium: 'post',
      utm_content: 'falha154',
    });
    pool.state.failClique = true;
    const original = console.error;
    console.error = () => {};
    try {
      const resposta = await abrir(port, 'falha154');
      assert.equal(resposta.status, 302);
      const destino = new URL(resposta.headers.get('location'));
      assert.equal(destino.searchParams.get('utm_source'), 'blog');
      assert.equal(destino.searchParams.get('utm_content'), 'falha154');
    } finally {
      console.error = original;
    }
    assert.equal(pool.state.links.get('falha154').cliques, 0);
  });
});

test('atribuição de content_id por utm_content', async () => {
  await comGateway(async ({ port, pool }) => {
    pool.state.pieces.set('peca-utm', { content_id: 'peca-utm' });
    pool.state.pieces.set('peca-outra', { content_id: 'peca-outra' });
    const primeiro = await postar(port, '/api/crm/tracking/receber', {
      sistema_origem: 'lepain',
      id_sessao: SESSAO,
      tipo_evento: 'pageview',
      url_pagina: '/pt',
      utm: { source: 'instagram', medium: 'social', content: 'peca-utm', campaign: 'camp-utm' },
      campaign_id: 'camp-utm',
      tracking_link_slug: 'slug-utm',
      referrer_url: '',
    });
    assert.equal(primeiro.status, 201);
    const segundo = await postar(port, '/api/crm/tracking/receber', {
      sistema_origem: 'lepain',
      id_sessao: SESSAO,
      tipo_evento: 'pageview',
      url_pagina: '/pt/insights',
      utm: { content: 'peca-outra' },
      campaign_id: 'camp-outra',
      tracking_link_slug: 'slug-outro',
    });
    assert.equal(segundo.status, 201);
    const sessao = pool.state.sessions.get(SESSAO);
    assert.equal(sessao.content_id, 'peca-utm');
    assert.equal(sessao.utm_content, 'peca-utm');
    assert.equal(sessao.campaign_id, 'camp-utm');
    assert.equal(sessao.tracking_link_slug, 'slug-utm');
  });
});

test('peça sem link não devolve conversão', async () => {
  await comGateway(async ({ port, pool }) => {
    assert.equal((await postar(port, '/api/crm/conteudo', {
      content_id: 'sem-link',
      titulo: 'Post sem link',
      canal: 'blog',
      formato: 'artigo',
    })).status, 201);
    assert.equal((await postar(port, '/api/crm/conteudo', {
      content_id: 'com-link',
      titulo: 'Post com link',
      canal: 'blog',
      formato: 'artigo',
    })).status, 201);
    assert.equal((await postar(port, '/api/crm/links', {
      slug: 'comlink',
      destino_url: 'https://lepain.lojadepaes.com.br/pt',
      content_id: 'com-link',
      utm_content: 'com-link',
    })).status, 201);
    pool.state.events.push({
      tipo_evento: 'pagamento_aprovado',
      content_id: 'sem-link',
      criado_em: new Date().toISOString(),
    });

    const fraca = await fetch('http://127.0.0.1:' + port + '/api/crm/conteudo/sem-link/funil', {
      headers: { 'x-crm-secret': 'segredo-teste-154' },
    });
    const json = await fraca.json();
    assert.equal(fraca.status, 200);
    assert.equal(json.atribuicao, 'fraca');
    assert.equal(typeof json.periodo.desde, 'string');
    assert.equal(typeof json.periodo.ate, 'string');
    assert.equal(Object.hasOwn(json, 'conversoes'), false);
    assert.equal(Object.hasOwn(json, 'cliques'), false);
    assert.equal(Object.hasOwn(json, 'sessoes'), false);

    const rastreada = await fetch('http://127.0.0.1:' + port + '/api/crm/conteudo/com-link/funil', {
      headers: { 'x-crm-secret': 'segredo-teste-154' },
    });
    const cheia = await rastreada.json();
    assert.equal(rastreada.status, 200);
    assert.equal(cheia.atribuicao, 'forte');
    assert.equal(cheia.etapas[0].chave, 'cliques');
    assert.equal(typeof cheia.etapas[0].valor, 'number');
    assert.equal(typeof cheia.etapas.find((etapa) => etapa.chave === 'conversoes').valor, 'number');
  });
});

async function pedir(port, method, caminho, body) {
  const resposta = await fetch(`http://127.0.0.1:${port}${caminho}`, {
    method,
    headers: {
      'content-type': 'application/json',
      'x-crm-secret': 'segredo-teste-154',
    },
    body: body == null ? undefined : JSON.stringify(body),
  });
  const json = await resposta.json();
  return { status: resposta.status, json };
}

test('PATCH parcial não apaga os outros campos', async () => {
  await comGateway(async ({ port }) => {
    assert.equal((await postar(port, '/api/crm/conteudo', {
      content_id: 'parcial164',
      titulo: 'Título original',
      gancho: 'Gancho que fica',
      canal: 'blog',
      formato: 'artigo',
      tema: 'fermentacao',
    })).status, 201);
    const patch = await pedir(port, 'PATCH', '/api/crm/conteudo/parcial164', { titulo: 'Título novo' });
    assert.equal(patch.status, 200);
    assert.equal(patch.json.ok, true);
    assert.equal(patch.json.peca.titulo, 'Título novo');
    assert.equal(patch.json.peca.gancho, 'Gancho que fica');
    assert.equal(patch.json.peca.canal, 'blog');
    assert.equal(patch.json.peca.formato, 'artigo');
    assert.equal(patch.json.peca.tema, 'fermentacao');
    assert.equal(patch.json.peca.estado, 'rascunho');
  });
});

test('PATCH com destino novo atualiza o link', async () => {
  await comGateway(async ({ port, pool }) => {
    assert.equal((await postar(port, '/api/crm/conteudo', {
      content_id: 'destino164',
      titulo: 'Peça com link',
      canal: 'instagram',
      formato: 'reel',
      destino_url: 'https://lepain.lojadepaes.com.br/antes',
      criar_link: true,
    })).status, 201);
    const patch = await pedir(port, 'PATCH', '/api/crm/conteudo/destino164', {
      destino_url: 'https://lepain.lojadepaes.com.br/depois',
    });
    assert.equal(patch.status, 200);
    assert.equal(patch.json.peca.destino_url, 'https://lepain.lojadepaes.com.br/depois');
    assert.equal(patch.json.peca.titulo, 'Peça com link');
    assert.equal(pool.state.links.get('destino164').destino_url, 'https://lepain.lojadepaes.com.br/depois');
    const ficha = await pedir(port, 'GET', '/api/crm/conteudo/destino164');
    assert.equal(ficha.status, 200);
    assert.equal(ficha.json.link.slug, 'destino164');
    assert.equal(ficha.json.link.destino_url, 'https://lepain.lojadepaes.com.br/depois');
  });
});

test('publicado sem data devolve 400', async () => {
  await comGateway(async ({ port }) => {
    assert.equal((await postar(port, '/api/crm/conteudo', {
      content_id: 'semdata164',
      titulo: 'Ainda rascunho',
      canal: 'blog',
      formato: 'post',
    })).status, 201);
    const patch = await pedir(port, 'PATCH', '/api/crm/conteudo/semdata164', { estado: 'publicado' });
    assert.equal(patch.status, 400);
    assert.equal(patch.json.ok, false);
    assert.equal(patch.json.error, 'publicado_em_obrigatorio');
    const ficha = await pedir(port, 'GET', '/api/crm/conteudo/semdata164');
    assert.equal(ficha.json.peca.estado, 'rascunho');
    assert.equal(ficha.json.peca.titulo, 'Ainda rascunho');
  });
});

async function criarLinkRobo(port, slug) {
  assert.equal((await postar(port, '/api/crm/conteudo', {
    content_id: slug,
    titulo: 'Peça de prévia',
    canal: 'blog',
    formato: 'artigo',
  })).status, 201);
  assert.equal((await postar(port, '/api/crm/links', {
    slug,
    destino_url: 'https://lepain.lojadepaes.com.br/pt',
    content_id: slug,
    utm_content: slug,
  })).status, 201);
}

test('User-Agent do Facebook redireciona e não conta', async () => {
  await comGateway(async ({ port, pool }) => {
    await criarLinkRobo(port, 'face168');
    const resposta = await abrir(port, 'face168', {
      pool,
      esperados: 1,
      headers: { 'user-agent': 'facebookexternalhit/1.1' },
    });
    assert.equal(resposta.status, 302);
    assert.match(String(resposta.headers.get('location')), /^https:\/\/lepain\.lojadepaes\.com\.br\/pt/);
    assert.equal(pool.state.links.get('face168').cliques, 0);
    const evento = pool.state.events.find((ev) => ev.tipo_evento === 'link_clicado');
    assert.equal(evento.dados.robo, true);
    assert.equal(evento.dados.ua_familia, 'facebookexternalhit');
    assert.equal(Object.hasOwn(evento.dados, 'user_agent'), false);
  });
});

test('HEAD não conta como clique', async () => {
  await comGateway(async ({ port, pool }) => {
    await criarLinkRobo(port, 'head168');
    const resposta = await abrir(port, 'head168', {
      pool,
      esperados: 1,
      method: 'HEAD',
      headers: { 'user-agent': 'Mozilla/5.0' },
    });
    assert.equal(resposta.status, 302);
    assert.equal(pool.state.links.get('head168').cliques, 0);
    const evento = pool.state.events.find((ev) => ev.tipo_evento === 'link_clicado');
    assert.equal(evento.dados.robo, true);
    assert.equal(evento.dados.ua_familia, 'head');
  });
});

test('sessão antiga com evento no período entra no funil', async () => {
  await comGateway(async ({ port, pool }) => {
    await criarLinkRobo(port, 'volta168');
    const antiga = '33333333-3333-4333-8333-333333333333';
    pool.state.sessions.set(antiga, {
      id_sessao: antiga,
      content_id: 'volta168',
      criado_em: '2026-12-10T13:42:33.000Z',
      sessao_iniciada_em: '2026-12-10T13:42:33.000Z',
    });
    pool.state.events.push({
      tipo_evento: 'pageview',
      id_sessao: antiga,
      content_id: 'volta168',
      criado_em: new Date(Date.now() - 60_000).toISOString(),
      dados: {},
    });
    const funil = await fetch('http://127.0.0.1:' + port + '/api/crm/conteudo/volta168/funil', {
      headers: { 'x-crm-secret': 'segredo-teste-154' },
    });
    const json = await funil.json();
    assert.equal(funil.status, 200);
    assert.equal(json.etapas.find((etapa) => etapa.chave === 'sessoes').valor, 1);
  });
});

test('navegador comum conta o clique', async () => {
  await comGateway(async ({ port, pool }) => {
    await criarLinkRobo(port, 'nav168');
    const resposta = await abrir(port, 'nav168', {
      pool,
      esperados: 1,
      headers: { 'user-agent': 'Mozilla/5.0' },
    });
    assert.equal(resposta.status, 302);
    assert.equal(pool.state.links.get('nav168').cliques, 1);
    const evento = pool.state.events.find((ev) => ev.tipo_evento === 'link_clicado');
    assert.equal(evento.dados.robo, undefined);
    assert.equal(evento.dados.ua_familia, undefined);
  });
});
