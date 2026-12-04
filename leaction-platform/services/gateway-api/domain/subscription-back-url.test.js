'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const axios = require('axios');

const { resolveSubscriptionBackUrl, CONFIGURATION_MESSAGE, isMercadoPagoConfigurationError } = require('./subscription-back-url');
const { buildPreapprovalPayload, createPreapprovalSubscription } = require('../mercadopago');

const RECIPES_BACK = 'https://gestao.lojadepaes.com.br/gestao/plano?pago=1';
const INOVE_BACK = 'https://inove4us.com.br/mesa-do-inovador?paid=1';

function payloadOf(backUrl) {
  return buildPreapprovalPayload({
    payerEmail: 'dev@leaction.com.br',
    cardTokenId: 'tok_teste',
    externalReference: 'pedido',
    amount: 29.9,
    reason: 'Catálogo Hub (bridge)',
    backUrl,
  }).payload;
}

test('preapproval de recipes e inove4us leva back_url HTTPS', () => {
  const recipes = resolveSubscriptionBackUrl({
    appId: 'recipes',
    payload: {},
    returnOrigins: ['https://gestao.lojadepaes.com.br'],
  });
  const inove = resolveSubscriptionBackUrl({
    appId: 'inove4us',
    payload: {
      return_origin: 'https://inove4us.com.br',
      return_to: '/mesa-do-inovador?paid=1',
    },
    returnOrigins: ['https://inove4us.com.br', 'http://localhost:5174'],
  });
  assert.equal(recipes.backUrl, RECIPES_BACK);
  assert.equal(inove.backUrl, INOVE_BACK);
  assert.equal(payloadOf(recipes.backUrl).back_url, RECIPES_BACK);
  assert.equal(payloadOf(inove.backUrl).back_url, INOVE_BACK);
  assert.match(payloadOf(recipes.backUrl).back_url, /^https:\/\//);
});

test('sem origem HTTPS válida o Mercado Pago não é chamado', async () => {
  const missing = resolveSubscriptionBackUrl({
    appId: 'recipes',
    payload: { return_origin: 'https://evil.example', return_to: '/gestao/plano' },
    returnOrigins: ['https://gestao.lojadepaes.com.br'],
  });
  const onlyHttp = resolveSubscriptionBackUrl({
    appId: 'inove4us',
    payload: {},
    returnOrigins: ['http://localhost:5174'],
  });
  assert.equal(missing.ok, false);
  assert.equal(onlyHttp.ok, false);

  const server = fs.readFileSync(path.join(__dirname, '..', 'server.js'), 'utf8');
  const guard = server.indexOf('if (!back.ok)');
  const call = server.indexOf('createPreapprovalSubscription({');
  assert.ok(guard > 0 && call > guard);

  let posted = false;
  const original = axios.post;
  axios.post = async () => {
    posted = true;
    throw new Error('Mercado Pago não deveria ser chamado');
  };
  try {
    await assert.rejects(
      () => createPreapprovalSubscription({
        payerEmail: 'dev@leaction.com.br',
        cardTokenId: 'tok_teste',
        amount: 29.9,
        backUrl: 'http://localhost:5174/mesa',
      }),
      (err) => err.configuration === true && err.statusCode === 422
    );
  } finally {
    axios.post = original;
  }
  assert.equal(posted, false);
});

test('400 de configuração vira a mensagem nova, sem Pix', () => {
  const copy = fs.readFileSync(
    path.join(__dirname, '..', '..', '..', 'frontend', 'action-hub', 'src', 'lib', 'recipes-checkout-copy.ts'),
    'utf8'
  );
  const dashboard = fs.readFileSync(
    path.join(__dirname, '..', '..', '..', 'frontend', 'action-hub', 'src', 'app', 'dashboard', 'page.tsx'),
    'utf8'
  );
  const brick = fs.readFileSync(
    path.join(__dirname, '..', '..', '..', 'frontend', 'action-hub', 'src', 'components', 'MercadoPagoSubscriptionBrick.tsx'),
    'utf8'
  );
  assert.match(copy, /Nenhuma cobrança foi feita/);
  assert.equal(copy.includes(CONFIGURATION_MESSAGE), true);
  assert.doesNotMatch(CONFIGURATION_MESSAGE, /Pix/);
  assert.equal(
    isMercadoPagoConfigurationError({ statusCode: 400, message: 'back_url is required' }),
    true
  );
  assert.match(
    brick,
    /body\.configuration\s*\)\s*\{\s*return\s*\{\s*message:\s*SUBSCRIPTION_CONFIGURATION/,
  );
  assert.match(dashboard, /RECIPES_CYCLE_NOTICE/);
  assert.match(dashboard, /recipesPlanTitle\(checkoutPlanLabel\)/);
  assert.match(copy, /Assinar o plano \$\{name\}/);
});

test('recusa real do cartão continua no mapa cc_rejected', () => {
  const refusal = fs.readFileSync(
    path.join(__dirname, '..', '..', '..', 'frontend', 'action-hub', 'src', 'lib', 'card-refusal.js'),
    'utf8'
  );
  assert.match(refusal, /cc_rejected_insufficient_amount/);
  assert.match(refusal, /status === 402 \|\| code\.startsWith\('cc_rejected'\)/);
  assert.match(refusal, /Tente outro cartão ou pague com Pix/);
  assert.equal(isMercadoPagoConfigurationError({
    statusCode: 402,
    message: 'cc_rejected_insufficient_amount',
  }), false);
});

test('a vitrine do Recipes mostra o plano e o logo inteiro', () => {
  const header = fs.readFileSync(
    path.join(__dirname, '..', '..', '..', 'frontend', 'action-hub', 'src', 'components', 'ClientCheckoutHeader.tsx'),
    'utf8'
  );
  assert.match(header, /brand\.id === 'recipes'/);
  assert.match(header, /object-contain/);
  const dashboard = fs.readFileSync(
    path.join(__dirname, '..', '..', '..', 'frontend', 'action-hub', 'src', 'app', 'dashboard', 'page.tsx'),
    'utf8'
  );
  assert.match(dashboard, /recipesChromeTitle \|\| checkoutPlanLabel/);
  assert.match(dashboard, /checkoutBrand\?\.id === 'recipes' && mpCheckoutMode === 'subscription'/);
});
