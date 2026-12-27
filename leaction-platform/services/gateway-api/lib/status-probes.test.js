'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const { probePlanManagement, frontendHubApiHealthUrl, probeHubApiProxy } = require('./status-probes');
const { shouldNotify } = require('./status-watcher');

function semQueda(status) {
  const agora = Date.now();
  assert.equal(shouldNotify(null, status, 0, agora, 0), false);
  assert.equal(shouldNotify('UP', status, 0, agora, 0), false);
  assert.equal(shouldNotify('DOWN', status, 0, agora, 0), false);
}

test('sem JWT devolve SEM_CREDENCIAL e não gera e-mail de queda', async () => {
  const anterior = process.env.STATUS_ALERT_PROBE_JWT;
  delete process.env.STATUS_ALERT_PROBE_JWT;
  try {
    const item = await probePlanManagement();
    assert.equal(item.status, 'SEM_CREDENCIAL');
    assert.match(item.detail, /STATUS_ALERT_PROBE_JWT ausente/);
    semQueda(item.status);
  } finally {
    if (anterior == null) delete process.env.STATUS_ALERT_PROBE_JWT;
    else process.env.STATUS_ALERT_PROBE_JWT = anterior;
  }
});

test('com JWT e serviço respondendo devolve UP', async () => {
  const anteriorJwt = process.env.STATUS_ALERT_PROBE_JWT;
  const anteriorIds = process.env.STATUS_PROBE_APP_IDS;
  const fetchOriginal = global.fetch;
  process.env.STATUS_ALERT_PROBE_JWT = 'token-teste';
  process.env.STATUS_PROBE_APP_IDS = 'inove4us';
  let authorization = null;
  global.fetch = async (_url, opts) => {
    authorization = opts.headers.Authorization;
    return {
      ok: true,
      status: 200,
      json: async () => ({ plans: [] }),
    };
  };
  try {
    const item = await probePlanManagement();
    assert.equal(authorization, 'Bearer token-teste');
    assert.equal(item.status, 'UP');
    assert.equal(item.name, 'Gestão de Planos');
  } finally {
    global.fetch = fetchOriginal;
    if (anteriorJwt == null) delete process.env.STATUS_ALERT_PROBE_JWT;
    else process.env.STATUS_ALERT_PROBE_JWT = anteriorJwt;
    if (anteriorIds == null) delete process.env.STATUS_PROBE_APP_IDS;
    else process.env.STATUS_PROBE_APP_IDS = anteriorIds;
  }
});

test('sonda /hub-api/health pelo caminho público do frontend', () => {
  const anterior = process.env.ACTION_HUB_PUBLIC_URL;
  process.env.ACTION_HUB_PUBLIC_URL = 'https://actionhub.com.br';
  try {
    assert.equal(frontendHubApiHealthUrl(), 'https://actionhub.com.br/hub-api/health');
  } finally {
    if (anterior == null) delete process.env.ACTION_HUB_PUBLIC_URL;
    else process.env.ACTION_HUB_PUBLIC_URL = anterior;
  }
});

test('proxy /hub-api DOWN quando o frontend devolve 500', async () => {
  const fetchOriginal = global.fetch;
  global.fetch = async () => ({
    ok: false,
    status: 500,
    json: async () => ({ ok: false }),
  });
  try {
    const item = await probeHubApiProxy();
    assert.equal(item.name, 'Proxy /hub-api');
    assert.equal(item.status, 'DOWN');
  } finally {
    global.fetch = fetchOriginal;
  }
});
