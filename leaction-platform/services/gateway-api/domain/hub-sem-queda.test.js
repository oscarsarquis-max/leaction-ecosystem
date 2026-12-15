'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('fs');
const path = require('path');

const server = fs.readFileSync(path.join(__dirname, '..', 'server.js'), 'utf8');
const ecosystem = fs.readFileSync(path.join(__dirname, '..', '..', '..', 'ecosystem.config.js'), 'utf8');

test('o gateway avisa o pm2 e encerra o servidor e o banco', () => {
  assert.match(server, /process\.send\('ready'\)/);
  assert.match(server, /if \(portaExplicita\) process\.env\.GATEWAY_PORT = portaExplicita/);
  assert.match(server, /server\.close\(/);
  assert.match(server, /pool\.end\(/);
  assert.match(server, /SIGINT/);
  assert.match(server, /SIGTERM/);
  assert.match(server, /10_000/);
});

test('as tarefas de fundo só sobem na instância 0', () => {
  assert.match(server, /NODE_APP_INSTANCE/);
  for (const chamada of [
    'startCrmLeituraRetencao(pool)',
    'startOutboxWorker(pool)',
    'startSugestoesScheduler(pool',
    'startEnqueteScheduler(pool)',
    'startReceitasScheduler(pool)',
    'startStatusWatcher(pool)',
    'startCrmColetaWatcher(pool)',
  ]) {
    const em = server.indexOf(chamada);
    assert.ok(em > 0, chamada);
    assert.ok(server.lastIndexOf('instanciaDeFundo()', em) > em - 400, chamada);
  }
});

test('o ecosystem sobe gateway e action-hub em cluster', () => {
  assert.match(ecosystem, /exec_mode: 'cluster'/);
  assert.match(ecosystem, /wait_ready: true/);
  assert.match(ecosystem, /listen_timeout: 10000/);
  assert.match(ecosystem, /kill_timeout: 12000/);
  assert.match(ecosystem, /next\/dist\/bin\/next/);
  assert.match(ecosystem, /start -p 4002/);
  assert.match(ecosystem, /GATEWAY_PORT: 4011/);
  assert.equal(ecosystem.match(/instances: 2/g).length, 2);
  assert.match(ecosystem, /instances: 1/);
});
