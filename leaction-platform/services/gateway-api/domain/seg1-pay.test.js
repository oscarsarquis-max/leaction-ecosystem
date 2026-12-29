'use strict';

const { test } = require('node:test');
const assert = require('node:assert/strict');
const crypto = require('crypto');
const {
  verifyMercadoPagoWebhookSignature,
} = require('./mp-webhooks');
const { corsOptions, allowedOrigins, rateLimit, resetPayGuardForTests } = require('../lib/pay-guard');

function signedReq(secret, ts) {
  const req = {
    method: 'POST',
    query: { 'data.id': '999' },
    body: { data: { id: '999' } },
    headers: { 'x-request-id': 'req-1' },
    get(name) {
      return this.headers[String(name).toLowerCase()];
    },
  };
  const manifest = `id:999;request-id:req-1;ts:${ts};`;
  req.headers['x-signature'] =
    `ts=${ts},v1=` + crypto.createHmac('sha256', secret).update(manifest).digest('hex');
  return req;
}

test('sem segredo o webhook continua em secret_absent e registra alerta', () => {
  const result = verifyMercadoPagoWebhookSignature({ method: 'POST', headers: {}, get() { return undefined; } }, '');
  assert.equal(result.ok, true);
  assert.equal(result.mode, 'secret_absent');
});

test('assinatura com ts fora de 10 minutos é recusada', () => {
  const secret = 'webhook-secret-test';
  const old = signedReq(secret, 1704908010);
  const result = verifyMercadoPagoWebhookSignature(old, secret);
  assert.equal(result.ok, false);
  assert.equal(result.mode, 'signature_expired');
});

test('assinatura com ts atual continua válida', () => {
  const secret = 'webhook-secret-test';
  const fresh = signedReq(secret, Math.floor(Date.now() / 1000));
  const result = verifyMercadoPagoWebhookSignature(fresh, secret);
  assert.equal(result.ok, true);
  assert.equal(result.mode, 'hmac_sha256');
});

test('CORS aceita origem da Loja e recusa origem estranha', async () => {
  process.env.ALLOWED_ORIGINS = 'https://lojadepaes.com.br,https://actionhub.com.br';
  const options = corsOptions();
  const decide = (origin) =>
    new Promise((resolve) => {
      options.origin(origin, (_err, allow) => resolve(allow));
    });
  assert.equal(await decide('https://lojadepaes.com.br'), true);
  assert.equal(await decide(undefined), true);
  assert.equal(await decide('https://evil.example'), false);
  assert.equal(allowedOrigins().has('https://actionhub.com.br'), true);
});

test('limite de login responde 429 depois de 5 tentativas', () => {
  resetPayGuardForTests();
  const middleware = rateLimit('login', 5, 15 * 60 * 1000);
  const req = { headers: {}, ip: '203.0.113.9', socket: {} };
  let status = 200;
  const res = {
    status(code) {
      status = code;
      return this;
    },
    json() {
      return this;
    },
  };
  for (let i = 0; i < 5; i += 1) {
    middleware(req, res, () => {});
    assert.equal(status, 200);
  }
  middleware(req, res, () => {});
  assert.equal(status, 429);
});
