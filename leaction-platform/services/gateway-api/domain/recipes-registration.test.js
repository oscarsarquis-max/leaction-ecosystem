'use strict';

/**
 * HUB-RECIPES-01 — app `recipes`, 3 planos, vitrine e outbox (sem Postgres).
 * node --test services/gateway-api/domain/recipes-registration.test.js
 */
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const {
  APP_ID,
  WEBHOOK_URL,
  RETURN_ORIGINS,
  RECIPES_PLANS,
  SPONGE_ORIGEM,
} = require('../../../scripts/apply-recipes-registration');
const { isRecurringCatalogPlan, recurringReady } = require('./catalog-subscription');
const { serializePublicPlan } = require('./catalog-public');
const { resolveWebhookUrl, isLojaPlansEvent } = require('./outbox-worker');
const { resolveFunil } = require('../crm-funis');
const { classificarEvento } = require('../crm-funcionalidades');

const PATCH_SQL = fs.readFileSync(
  path.join(
    __dirname,
    '..',
    '..',
    '..',
    'shared',
    'database',
    'patch_recipes_app_registry_plans.sql'
  ),
  'utf8'
);

test('registro: patch SQL cadastra o app recipes sem segredo no git', () => {
  assert.equal(APP_ID, 'recipes');
  assert.match(PATCH_SQL, /INSERT INTO app_registry/);
  assert.match(PATCH_SQL, /'recipes'/);
  assert.match(PATCH_SQL, /gestao\.lojadepaes\.com\.br\/api\/v1\/hub\/webhook/);
  assert.match(PATCH_SQL, /:'webhook_secret'/);
  assert.doesNotMatch(PATCH_SQL, /[0-9a-f]{64}/);
  assert.equal(WEBHOOK_URL, 'https://gestao.lojadepaes.com.br/api/v1/hub/webhook');
  assert.deepEqual(RETURN_ORIGINS, ['https://gestao.lojadepaes.com.br']);
});

test('planos: os 3 SKUs mensais com preços e direitos do desenho', () => {
  assert.deepEqual(
    RECIPES_PLANS.map((p) => [p.sku, p.price]),
    [
      ['RECIPES_INDIVIDUAL', 29.9],
      ['RECIPES_SITE', 139.9],
      ['RECIPES_REDE', 329.0],
    ]
  );
  const direitos = Object.fromEntries(RECIPES_PLANS.map((p) => [p.sku, p.meta_json.direitos]));
  assert.deepEqual(direitos.RECIPES_INDIVIDUAL, {
    nivel: 'individual',
    receitas: 20,
    usuarios: 1,
    unidades: 1,
  });
  assert.deepEqual(direitos.RECIPES_SITE, {
    nivel: 'site',
    receitas: 100,
    usuarios: 5,
    unidades: 1,
  });
  assert.deepEqual(direitos.RECIPES_REDE, {
    nivel: 'rede',
    receitas: null,
    usuarios: null,
    unidades: null,
  });
  for (const sku of ['RECIPES_INDIVIDUAL', 'RECIPES_SITE', 'RECIPES_REDE']) {
    assert.match(PATCH_SQL, new RegExp(sku));
  }
  assert.match(PATCH_SQL, /29\.90/);
  assert.match(PATCH_SQL, /139\.90/);
  assert.match(PATCH_SQL, /329\.00/);
});

test('planos: recorrência mensal pronta (subscription) sem tocar nos demais apps', () => {
  for (const plan of RECIPES_PLANS) {
    const row = { sku: plan.sku, type: plan.type, price: plan.price, meta_json: plan.meta_json };
    assert.equal(isRecurringCatalogPlan(row), true, plan.sku);
    assert.equal(recurringReady(row), true, plan.sku);
  }
});

test('vitrine: serializePublicPlan expõe direitos e modo subscription do Recipes', () => {
  for (const plan of RECIPES_PLANS) {
    const pub = serializePublicPlan({
      id: '00000000-0000-4000-8000-000000000001',
      app_id: 'recipes',
      sku: plan.sku,
      name: plan.name,
      type: plan.type,
      price: plan.price,
      currency: 'BRL',
      features: plan.features,
      meta_json: plan.meta_json,
      active: true,
    });
    assert.equal(pub.app_id, 'recipes');
    assert.equal(pub.sku, plan.sku);
    assert.equal(pub.price, plan.price);
    assert.deepEqual(pub.meta_json.direitos, plan.meta_json.direitos);
    assert.equal(pub.meta_json.checkout_mode, 'subscription');
    assert.equal(pub.meta_json.recurring, true);
  }
  const rede = RECIPES_PLANS.find((p) => p.sku === 'RECIPES_REDE');
  assert.ok(rede.features.some((f) => /várias unidades em breve/i.test(f)));
});

test('outbox: eventos do recipes usam o webhook do app (não o de planos da Loja)', () => {
  delete process.env.APP_WEBHOOK_URL_RECIPES;
  delete process.env.APP_PLANS_WEBHOOK_URL_LOJADEPAES;
  delete process.env.LOJADEPAES_PLANS_WEBHOOK_URL;
  assert.equal(isLojaPlansEvent('recipes', 'CONTRACT_ACTIVATED'), false);
  assert.equal(resolveWebhookUrl('recipes', WEBHOOK_URL, 'CONTRACT_ACTIVATED'), WEBHOOK_URL);
});

test('sponge: origem recipes com os mesmos eventos de funil do inove4us', () => {
  assert.equal(SPONGE_ORIGEM.slug, 'recipes');
  assert.match(PATCH_SQL, /INSERT INTO crm_origens/);
  const funil = resolveFunil('recipes');
  assert.equal(funil.fallbackDe, null);
  assert.equal(funil.modelo, 'recipes_assinatura');
  assert.match(funil.funilSql, /s\.sistema_origem = \$1/);
  assert.match(funil.funilSql, /checkout_iniciar/);
  assert.match(funil.funilSql, /pagamento_aprovado/);
  assert.deepEqual(
    funil.etapas.map((e) => e.rotulo),
    ['Acesso', 'Cadastro', 'Início de checkout', 'Assinatura ativa']
  );

  const cls = (tipo, url) =>
    classificarEvento({ sistema_origem: 'recipes', tipo_evento: tipo, url_pagina: url });
  assert.equal(cls('cadastro_concluir', '/cadastro').chave, 'acesso');
  assert.equal(cls('checkout_iniciar', '/gestao/plano').chave, 'comercial');
  assert.equal(cls('pagamento_aprovado', '/gestao/plano').chave, 'comercial');
  assert.equal(cls('receita_criar', '/gestao/receitas').chave, 'receitas');
});
