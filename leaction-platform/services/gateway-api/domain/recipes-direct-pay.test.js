'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const {
  parseCheckoutPayer,
  resolveSessionRecurrence,
  applyPayerToHubPayload,
  checkoutSessionLogLine,
  oneMonthPixAllowed,
  activationRecurrence,
  brickIdentification,
} = require('./recipes-direct-pay');
const { buildHubBrickCheckoutUrl } = require('./checkout-sessions');
const { resolveEndsAt } = require('./contract-service');

const CPF = '52998224725';
const CNPJ = '11222333000181';
const PAYER = { email: 'pessoa@padaria.com.br', documento_tipo: 'cpf', documento: CPF };

test('a sessão com payer grava no pedido e não aparece na URL nem no log', () => {
  const parsed = parseCheckoutPayer(PAYER);
  assert.equal(parsed.ok, true);
  const payload = applyPayerToHubPayload({ app_id: 'recipes', sku: 'RECIPES_INDIVIDUAL' }, parsed.payer);
  assert.deepEqual(payload.payer, {
    email: 'pessoa@padaria.com.br',
    documento_tipo: 'cpf',
    documento: CPF,
  });

  const url = buildHubBrickCheckoutUrl({
    orderId: '6f1c3c2a-1111-4111-8111-111111111111',
    customerEmail: 'recipes.abc@hub.local',
    appId: 'recipes',
    returnTo: '/gestao/plano?pago=1',
    returnOrigin: 'https://gestao.lojadepaes.com.br',
    checkoutMode: 'hub_brick',
  });
  const line = checkoutSessionLogLine({
    appId: 'recipes',
    sku: 'RECIPES_INDIVIDUAL',
    orderId: '6f1c3c2a-1111-4111-8111-111111111111',
    checkoutUrl: url,
  });
  assert.equal(url.includes(CPF), false);
  assert.equal(url.includes('pessoa@padaria.com.br'), false);
  assert.equal(line.includes(CPF), false);
  assert.equal(line.includes('pessoa@padaria.com.br'), false);
  assert.match(line, /CHECKOUT SESSION/);
});

test('payer inválido dá 422', () => {
  assert.equal(parseCheckoutPayer({ email: 'ruim', documento_tipo: 'cpf', documento: CPF }).status, 422);
  assert.equal(parseCheckoutPayer({ email: PAYER.email, documento_tipo: 'rg', documento: CPF }).status, 422);
  assert.equal(parseCheckoutPayer({ email: PAYER.email, documento_tipo: 'cpf', documento: '123' }).status, 422);
  assert.equal(parseCheckoutPayer({ email: PAYER.email, documento_tipo: 'cpf', documento: '529.982.247-25' }).status, 422);
  assert.equal(parseCheckoutPayer({ email: PAYER.email, documento_tipo: 'cnpj', documento: '11222333000180' }).status, 422);
  assert.equal(parseCheckoutPayer({ email: PAYER.email, documento_tipo: 'cnpj', documento: CNPJ }).ok, true);
});

test('o Brick recebe a identification do pedido e não o nome do titular', () => {
  assert.deepEqual(brickIdentification(parseCheckoutPayer(PAYER).payer), { type: 'CPF', number: CPF });
  assert.deepEqual(
    brickIdentification(parseCheckoutPayer({ ...PAYER, documento_tipo: 'cnpj', documento: CNPJ }).payer),
    { type: 'CNPJ', number: CNPJ }
  );
  const brick = fs.readFileSync(
    path.join(__dirname, '..', '..', '..', 'frontend', 'action-hub', 'src', 'components', 'MercadoPagoSubscriptionBrick.tsx'),
    'utf8'
  );
  assert.match(brick, /identification: \{ type: payerIdentification\.type, number: payerIdentification\.number \}/);
  assert.doesNotMatch(brick, /firstName|cardholderName|cardholder/);
});

test('sem payer, o inove4us continua no pagamento único de antes', () => {
  assert.equal(parseCheckoutPayer(undefined).payer, null);
  assert.deepEqual(applyPayerToHubPayload({ sku: 'inov-1' }, null), { sku: 'inov-1' });
  const inove = resolveSessionRecurrence('inove4us', true);
  assert.equal(inove.recipes, false);
  assert.equal(inove.recorrente, undefined);
  const url = buildHubBrickCheckoutUrl({
    orderId: '6f1c3c2a-1111-4111-8111-111111111111',
    customerEmail: 'ana@escola.com',
    appId: 'inove4us',
    returnTo: '/mesa-do-inovador?paid=1',
    returnOrigin: 'https://inove4us.com.br',
  });
  assert.equal(url.includes('mode=subscription'), false);
  assert.match(url, /client=inove4us/);
});

test('recorrente false gera pagamento único de um mês e true gera o preapproval', () => {
  const month = resolveSessionRecurrence('recipes', false);
  const sub = resolveSessionRecurrence('recipes', true);
  assert.equal(month.checkoutMode, 'hub_brick');
  assert.equal(month.periodMonths, 1);
  assert.equal(month.recorrente, false);
  assert.equal(sub.checkoutMode, 'subscription');
  assert.equal(sub.recorrente, true);
  assert.equal(resolveSessionRecurrence('recipes', 'sim').status, 422);

  const payload = applyPayerToHubPayload({
    app_id: 'recipes',
    source: 'catalog_checkout',
    recorrente: false,
    checkout_mode: 'hub_brick',
    period_months: month.periodMonths,
    plano_nome: 'Individual',
  }, null);
  const ends = new Date(resolveEndsAt(payload, 'HUB_CATALOG')).getTime();
  const deltaDays = (ends - Date.now()) / 86400000;
  assert.ok(deltaDays > 27 && deltaDays < 32, `valid_until em ${deltaDays} dias`);
  assert.equal(oneMonthPixAllowed(payload).ok, true);
  assert.equal(oneMonthPixAllowed({ ...payload, recorrente: true, checkout_mode: 'subscription' }).ok, false);
  assert.equal(oneMonthPixAllowed({ ...payload, app_id: 'lojadepaes' }).ok, false);

  const mesRecipo = resolveSessionRecurrence('recipo', false);
  const assinaturaRecipo = resolveSessionRecurrence('recipo', true);
  assert.equal(mesRecipo.checkoutMode, 'hub_brick');
  assert.equal(mesRecipo.periodMonths, 1);
  assert.equal(mesRecipo.recorrente, false);
  assert.equal(assinaturaRecipo.checkoutMode, 'subscription');
  assert.equal(assinaturaRecipo.recorrente, true);
  const pixRecipo = { ...payload, app_id: 'recipo' };
  assert.equal(oneMonthPixAllowed(pixRecipo).ok, true);

  const server = fs.readFileSync(path.join(__dirname, '..', 'server.js'), 'utf8');
  const pix = server.indexOf("app.post('/payments/catalog-pix'");
  const card = server.indexOf("app.post('/payments/card'");
  const preapproval = server.indexOf("app.post('/subscriptions/preapproval'");
  assert.ok(card > 0 && pix > card && preapproval > 0);
  assert.match(server.slice(pix, pix + 1800), /createPixPayment\(/);
  assert.doesNotMatch(server.slice(pix, pix + 1800), /createPreapprovalSubscription\(/);

  const brick = fs.readFileSync(
    path.join(__dirname, '..', '..', '..', 'frontend', 'action-hub', 'src', 'components', 'MercadoPagoSubscriptionBrick.tsx'),
    'utf8'
  );
  assert.match(brick, /bankTransfer: 'all'/);
  assert.match(brick, /offerPixAndCard \? \(/);
  assert.match(brick, /subscriptionCardMessage/);
});

test('o CONTRACT_ACTIVATED leva recorrente só quando a sessão decidiu', () => {
  assert.deepEqual(activationRecurrence({ recorrente: false }), { recorrente: false });
  assert.deepEqual(activationRecurrence({ recorrente: true }), { recorrente: true });
  assert.deepEqual(activationRecurrence({ sku: 'inov-1' }), {});
  const source = fs.readFileSync(path.join(__dirname, 'contract-service.js'), 'utf8');
  assert.match(source, /valid_until: endsAt,\s*\.\.\.activationRecurrence\(hubPayload\)/);
});

test('o tema recipes usa as cores do Gestão e as outras marcas ficam', () => {
  const branding = fs.readFileSync(
    path.join(__dirname, '..', '..', '..', 'frontend', 'action-hub', 'src', 'lib', 'client-branding.ts'),
    'utf8'
  );
  const header = fs.readFileSync(
    path.join(__dirname, '..', '..', '..', 'frontend', 'action-hub', 'src', 'components', 'ClientCheckoutHeader.tsx'),
    'utf8'
  );
  const recipes = branding.slice(branding.indexOf('const RECIPES_BRAND'), branding.indexOf('const BRAND_REGISTRY'));
  assert.match(recipes, /pageBg: '#f4f6f3'/);
  assert.match(recipes, /headerBg: '#ffffff'/);
  assert.match(recipes, /cardBorder: '#dde3dc'/);
  assert.match(recipes, /textOnHeader: '#17201b'/);
  assert.match(recipes, /textMutedOnHeader: '#4a574f'/);
  assert.match(recipes, /accent: '#2f5d4b'/);
  assert.match(recipes, /accentHover: '#254c3d'/);
  assert.match(recipes, /accentMuted: '#e0eee6'/);
  assert.match(recipes, /infoText: '#1d4636'/);
  assert.doesNotMatch(recipes, /#fffaf2|#7f1d1d|#faf6ee/);
  assert.match(branding, /id: 'lojadepaes'[\s\S]*accent: '#98533c'/);
  assert.match(branding, /id: 'inove4us'[\s\S]*accent: '#7f1d1d'/);
  assert.match(branding, /id: 'paneldx'[\s\S]*accent: '#f97316'/);
  assert.match(header, /Pagamento seguro · \$\{brand\.displayName\}/);
  assert.match(header, /Voltar ao \{brand\.displayName\}/);
  assert.match(header, /isRecipesFamily\(brand\.id\)/);
  assert.match(header, /object-contain/);
  assert.match(header, /h-10 w-auto/);
  assert.match(header, /brand\.id === 'lojadepaes'/);
  assert.match(header, /Voltar ao inove4us/);
  assert.match(header, /Voltar à Loja de Pães/);
});
