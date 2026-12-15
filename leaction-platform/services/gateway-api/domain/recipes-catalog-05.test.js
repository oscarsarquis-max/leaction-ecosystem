'use strict';

/**
 * HUB-RECIPES-05 — criador preserva a recorrência, sem limite, Gratuito e vitrine.
 * node --test services/gateway-api/domain/recipes-catalog-05.test.js
 */
const test = require('node:test');
const assert = require('node:assert/strict');
const http = require('node:http');
const express = require('express');

const { mergePlanMeta, erroDireitoVazio, recusaNaoVendavel } = require('./plan-meta');
const { serializePublicPlan, registerCatalogPublicRoutes } = require('./catalog-public');
const { registerCheckoutSessionsRoutes } = require('./checkout-sessions');
const { registerAdminPlansRoutes } = require('../admin/plans');
const { RECIPES_PLANS, RECIPES_GRATUITO } = require('../../../scripts/apply-recipes-registration');
const { applyRecipesCatalog05, PATCH_SQL } = require('../../../scripts/apply-recipes-catalog-05');

function listen(app) {
  return new Promise((resolve) => {
    const server = http.createServer(app);
    server.listen(0, '127.0.0.1', () => resolve(server));
  });
}

async function call(base, method, path, body, headers) {
  const res = await fetch(`${base}${path}`, {
    method,
    headers: { 'content-type': 'application/json', ...(headers || {}) },
    body: body == null ? undefined : JSON.stringify(body),
  });
  const data = await res.json().catch(() => ({}));
  return { status: res.status, data };
}

const recorrente = {
  id: '11111111-1111-4111-8111-111111111111',
  app_id: 'recipes',
  name: 'Site',
  type: 'plan',
  sku: 'RECIPES_SITE',
  price: 139.9,
  currency: 'BRL',
  features: ['100 receitas de produtos ativos', '5 usuários', '1 unidade', 'Suporte prioritário'],
  active: true,
  meta_json: {
    checkout_mode: 'subscription',
    periodicidade: 'mensal',
    period_months: 1,
    meses: 1,
    display_order: 20,
    recommended: true,
    direitos: { nivel: 'site', receitas: 100, usuarios: 5, unidades: 1 },
    entitlements: { nivel: 'site', receitas: 100, usuarios: 5, unidades: 1 },
  },
};

test('salvar um plano recorrente pelo criador mantém checkout_mode e periodicidade', async () => {
  const patch = {
    direitos: { nivel: 'site', receitas: 100, usuarios: 5, unidades: 1 },
    creditos: undefined,
    permite_mensal_avulso: true,
    permite_recorrencia: true,
    display_order: 2,
    recommended: true,
    destaque_texto: 'Para equipes',
    vendavel: true,
  };
  const merged = mergePlanMeta(recorrente.meta_json, patch);
  assert.equal(merged.checkout_mode, 'subscription');
  assert.equal(merged.periodicidade, 'mensal');
  assert.equal(merged.period_months, 1);
  assert.equal(merged.permite_recorrencia, true);
  assert.equal(merged.destaque_texto, 'Para equipes');

  let gravado = null;
  const pool = {
    query: async (sql, params) => {
      if (String(sql).includes('SELECT')) return { rows: [{ ...recorrente }] };
      gravado = JSON.parse(params[7]);
      return { rows: [{ ...recorrente, meta_json: gravado }] };
    },
  };
  const app = express();
  app.use(express.json());
  registerAdminPlansRoutes(app, pool, { requireAdmin: (_req, _res, next) => next() });
  const server = await listen(app);
  try {
    const base = `http://127.0.0.1:${server.address().port}`;
    const res = await call(base, 'PUT', `/admin/plans/${recorrente.id}`, {
      meta_json: patch,
    });
    assert.equal(res.status, 200);
    assert.equal(gravado.checkout_mode, 'subscription');
    assert.equal(gravado.periodicidade, 'mensal');
    assert.equal(res.data.plan.meta_json.checkout_mode, 'subscription');
  } finally {
    server.close();
  }
});

test('sem limite grava null e o catálogo devolve null', () => {
  const merged = mergePlanMeta(recorrente.meta_json, {
    direitos: { nivel: 'rede', receitas: null, usuarios: null, unidades: null },
  });
  assert.equal(merged.direitos.receitas, null);
  assert.equal(merged.checkout_mode, 'subscription');
  const pub = serializePublicPlan({
    ...recorrente,
    sku: 'RECIPES_REDE',
    meta_json: merged,
  });
  assert.equal(pub.meta_json.direitos.receitas, null);
  assert.equal(pub.meta_json.direitos.usuarios, null);
  assert.equal(pub.features.length, recorrente.features.length);
});

test('campo vazio não vira 0', () => {
  const erro = erroDireitoVazio({ direitos: { receitas: '' } });
  assert.match(erro, /sem limite/);
  const merged = mergePlanMeta(
    { checkout_mode: 'subscription', direitos: { receitas: 20 } },
    { direitos: { receitas: '' } }
  );
  assert.equal(merged.direitos.receitas, '');
  assert.equal(erroDireitoVazio(merged) != null, true);
  assert.notEqual(merged.direitos.receitas, 0);
});

test('plano não vendável aparece no catálogo e não pode ser pago', async () => {
  const plan = {
    ...recorrente,
    sku: 'RECIPES_GRATUITO',
    name: 'Gratuito',
    price: 0,
    features: ['Até 5 receitas', '1 usuário', 'Sem prazo'],
    meta_json: {
      ...RECIPES_GRATUITO.meta_json,
      checkout_mode: 'hub_brick',
    },
  };
  const pub = serializePublicPlan(plan);
  assert.equal(pub.meta_json.vendavel, false);
  assert.equal(pub.meta_json.display_order, 0);
  assert.deepEqual(pub.features, ['Até 5 receitas', '1 usuário', 'Sem prazo']);
  assert.equal(recusaNaoVendavel(plan).status, 422);

  const previous = process.env.MP_ACCESS_TOKEN;
  process.env.MP_ACCESS_TOKEN = 'test-token-não-usado';
  const pool = {
    query: async (sql) => {
      const text = String(sql);
      if (text.includes('INSERT') || text.includes('UPDATE')) {
        throw new Error('pedido não deveria ser criado');
      }
      if (text.includes('app_registry')) {
        return {
          rows: [
            {
              app_id: 'recipes',
              name: 'Loja de Pães · RECIPES',
              active: true,
              webhook_secret: 'segredo-teste',
            },
          ],
        };
      }
      if (text.includes('catalog_plans')) return { rows: [plan] };
      return { rows: [] };
    },
  };
  const app = express();
  app.use(express.json());
  registerCatalogPublicRoutes(app, pool);
  registerCheckoutSessionsRoutes(app, pool);
  const server = await listen(app);
  try {
    const base = `http://127.0.0.1:${server.address().port}`;
    const catalogo = await call(base, 'GET', '/v1/catalog/recipes');
    assert.equal(catalogo.status, 200);
    assert.equal(catalogo.data.plans[0].meta_json.vendavel, false);
    const vitrine = await call(base, 'POST', '/v1/checkout/catalog', {
      app_id: 'recipes',
      sku: 'RECIPES_GRATUITO',
      subject_id: 'pessoa@example.com',
    });
    assert.equal(vitrine.status, 422);
    assert.match(vitrine.data.error, /não está à venda/);
    const sessao = await call(
      base,
      'POST',
      '/v1/checkout/sessions',
      { app_id: 'recipes', sku: 'RECIPES_GRATUITO', subject_id: 'pessoa@example.com' },
      { 'x-app-secret': 'segredo-teste' }
    );
    assert.equal(sessao.status, 422);
    assert.match(sessao.data.error, /não está à venda/);
  } finally {
    server.close();
    if (previous == null) delete process.env.MP_ACCESS_TOKEN;
    else process.env.MP_ACCESS_TOKEN = previous;
  }
});

test('seed do RECIPES_GRATUITO é idempotente e não mexe no preço dos pagos', () => {
  const antes = RECIPES_PLANS.map((p) => ({
    sku: p.sku,
    price: p.price,
    features: p.features,
    meta_json: {
      checkout_mode: p.meta_json.checkout_mode,
      periodicidade: p.meta_json.periodicidade,
      display_order: 10,
      direitos: p.meta_json.direitos,
    },
  }));
  const uma = applyRecipesCatalog05(antes);
  const duas = applyRecipesCatalog05(uma);
  assert.deepEqual(duas, uma);
  const gratuito = duas.find((p) => p.sku === 'RECIPES_GRATUITO');
  assert.equal(gratuito.price, 0);
  assert.equal(gratuito.meta_json.vendavel, false);
  assert.deepEqual(gratuito.meta_json.direitos, {
    nivel: 'gratuito',
    receitas: 5,
    usuarios: 1,
    unidades: 1,
  });
  assert.deepEqual(gratuito.features, ['Até 5 receitas', '1 usuário', 'Sem prazo']);
  for (const sku of ['RECIPES_INDIVIDUAL', 'RECIPES_SITE', 'RECIPES_REDE']) {
    const original = antes.find((p) => p.sku === sku);
    const atual = duas.find((p) => p.sku === sku);
    assert.equal(atual.price, original.price);
    assert.deepEqual(atual.features, original.features);
    assert.deepEqual(atual.meta_json.direitos, original.meta_json.direitos);
    assert.equal(atual.meta_json.checkout_mode, 'subscription');
    assert.equal(atual.meta_json.permite_mensal_avulso, true);
    assert.equal(atual.meta_json.permite_recorrencia, true);
  }
  assert.equal(duas.find((p) => p.sku === 'RECIPES_SITE').meta_json.destaque_texto, 'Para equipes');
  assert.match(PATCH_SQL, /RECIPES_GRATUITO/);
  assert.match(PATCH_SQL, /ON CONFLICT \(app_id, sku\)/);
  assert.doesNotMatch(PATCH_SQL, /inove4us/);
  assert.doesNotMatch(PATCH_SQL, /paneldx/);
});

test('os planos do inove4us não mudam', () => {
  const inove = {
    checkout_mode: 'hub_brick',
    creditos: 100,
    direitos: { creditos: 100 },
  };
  const merged = mergePlanMeta(inove, {
    direitos: { creditos: 100 },
    permite_mensal_avulso: false,
    permite_recorrencia: false,
  });
  assert.equal(merged.checkout_mode, 'hub_brick');
  assert.equal(merged.creditos, 100);
  assert.equal(merged.periodicidade, undefined);
  const pub = serializePublicPlan({
    id: '22222222-2222-4222-8222-222222222222',
    app_id: 'inove4us',
    sku: 'INOVE4US_CREDITOS_100',
    name: 'Pacote 100',
    type: 'credit_pack',
    price: 99,
    currency: 'BRL',
    features: [],
    meta_json: inove,
    active: true,
  });
  assert.equal(pub.meta_json.checkout_mode, 'hub_brick');
  assert.equal(pub.meta_json.creditos, 100);
  assert.equal(pub.meta_json.permite_recorrencia, false);
});

test('a vitrine recusa origem fora da lista e não cria pedido', async () => {
  const previous = process.env.MP_ACCESS_TOKEN;
  process.env.MP_ACCESS_TOKEN = 'test-token-não-usado';
  const pool = {
    query: async (sql) => {
      const text = String(sql);
      if (text.includes('INSERT') || text.includes('UPDATE')) {
        throw new Error('pedido não deveria ser criado');
      }
      if (text.includes('app_registry')) {
        return {
          rows: [{
            app_id: 'recipes',
            active: true,
            return_origins: ['https://gestao.lojadepaes.com.br'],
          }],
        };
      }
      return { rows: [] };
    },
  };
  const app = express();
  app.use(express.json());
  registerCatalogPublicRoutes(app, pool);
  const server = await listen(app);
  try {
    const base = `http://127.0.0.1:${server.address().port}`;
    const fora = await call(base, 'POST', '/v1/checkout/catalog', {
      app_id: 'recipes',
      sku: 'RECIPES_INDIVIDUAL',
      subject_id: 'pessoa@example.com',
      return_origin: 'https://recipo.com.br',
    });
    assert.equal(fora.status, 422);
    assert.match(fora.data.error, /não autorizado/);
  } finally {
    server.close();
    if (previous == null) delete process.env.MP_ACCESS_TOKEN;
    else process.env.MP_ACCESS_TOKEN = previous;
  }
});
