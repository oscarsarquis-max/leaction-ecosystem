'use strict';

const { test } = require('node:test');
const assert = require('node:assert/strict');
const crypto = require('crypto');
const {
  verifyMercadoPagoWebhookSignature,
} = require('./mp-webhooks');
const express = require('express');
const {
  corsOptions,
  allowedOrigins,
  rateLimit,
  resetPayGuardForTests,
  DEFAULT_ORIGINS,
  clientIp,
} = require('../lib/pay-guard');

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

test('padrões de CORS incluem as origens do ecossistema', () => {
  for (const origin of [
    'https://gestao.lojadepaes.com.br',
    'https://lepain.lojadepaes.com.br',
    'https://centraldopadeiro.com.br',
    'https://school.inove4us.com.br',
    'https://chamelleon.com.br',
    'https://inove4us.com.br',
  ]) {
    assert.equal(DEFAULT_ORIGINS.includes(origin), true);
  }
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

test('X-Forwarded-For forjado não zera o limite por rede', async () => {
  resetPayGuardForTests();
  const app = express();
  app.set('trust proxy', 1);
  app.use(rateLimit('login-forjado', 5, 15 * 60 * 1000));
  app.post('/auth/login', (_req, res) => {
    res.status(200).json({ ok: true });
  });
  const server = await new Promise((resolve) => {
    const started = app.listen(0, '127.0.0.1', () => resolve(started));
  });
  const { port } = server.address();
  try {
    const statuses = [];
    for (let i = 0; i < 6; i += 1) {
      const response = await fetch(`http://127.0.0.1:${port}/auth/login`, {
        method: 'POST',
        headers: { 'X-Forwarded-For': `198.51.100.${i + 1}, 203.0.113.9` },
      });
      statuses.push(response.status);
    }
    assert.deepEqual(statuses, [200, 200, 200, 200, 200, 429]);
    const probe = {
      ip: '203.0.113.9',
      headers: { 'x-forwarded-for': '198.51.100.1, 203.0.113.9' },
      socket: { remoteAddress: '127.0.0.1' },
    };
    assert.equal(clientIp(probe), '203.0.113.9');
  } finally {
    await new Promise((resolve, reject) => server.close((err) => (err ? reject(err) : resolve())));
  }
});
