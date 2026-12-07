'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const http = require('node:http');
const express = require('express');
const { registerCatalogPublicRoutes } = require('./catalog-public');

function listen(app) {
  return new Promise((resolve) => {
    const server = http.createServer(app);
    server.listen(0, '127.0.0.1', () => resolve(server));
  });
}

function pool() {
  return {
    query: async (sql) => {
      const text = String(sql);
      if (text.includes('app_registry')) {
        return { rows: [{ app_id: 'inove4us', name: 'inove4us', active: true }] };
      }
      if (text.includes('catalog_plans')) return { rows: [] };
      return { rows: [] };
    },
  };
}

test('o catálogo libera só o portal mudaedu, e o checkout não', async () => {
  const app = express();
  app.use(express.json());
  registerCatalogPublicRoutes(app, pool());
  const server = await listen(app);
  const base = `http://127.0.0.1:${server.address().port}`;
  try {
    const ok = await fetch(`${base}/v1/catalog/inove4us`, {
      headers: { Origin: 'https://mudaedu.com.br', Accept: 'application/json' },
    });
    assert.equal(ok.status, 200);
    assert.equal(ok.headers.get('access-control-allow-origin'), 'https://mudaedu.com.br');
    assert.equal(ok.headers.get('access-control-allow-credentials'), null);

    const www = await fetch(`${base}/v1/catalog/inove4us`, {
      headers: { Origin: 'https://www.mudaedu.com.br' },
    });
    assert.equal(www.headers.get('access-control-allow-origin'), 'https://www.mudaedu.com.br');

    const outra = await fetch(`${base}/v1/catalog/inove4us`, {
      headers: { Origin: 'https://paneldx.com.br' },
    });
    assert.equal(outra.headers.get('access-control-allow-origin'), null);

    const preflight = await fetch(`${base}/v1/catalog/inove4us`, {
      method: 'OPTIONS',
      headers: { Origin: 'https://mudaedu.com.br' },
    });
    assert.equal(preflight.status, 204);
    assert.equal(preflight.headers.get('access-control-allow-origin'), 'https://mudaedu.com.br');

    const checkout = await fetch(`${base}/v1/checkout/catalog`, {
      method: 'POST',
      headers: { Origin: 'https://mudaedu.com.br', 'content-type': 'application/json' },
      body: '{}',
    });
    assert.equal(checkout.status, 400);
    assert.equal(checkout.headers.get('access-control-allow-origin'), null);
  } finally {
    server.close();
  }
});
