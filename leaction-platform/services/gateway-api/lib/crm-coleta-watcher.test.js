'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const { classificarColeta, transicaoColeta } = require('./crm-coleta-watcher');

const agora = new Date('2026-12-14T17:00:00Z');
const antigo = new Date('2026-09-16T13:16:00Z');

test('origem ativa sem evento não alerta', () => {
  const cls = classificarColeta(true, null, agora, 48);
  assert.equal(cls.estado, 'aguardando_primeira_coleta');
  assert.equal(cls.dispararia, false);
  assert.equal(cls.horas, null);
  assert.equal(transicaoColeta(null, cls.estado), null);
  assert.equal(transicaoColeta('parada', cls.estado), null);
});

test('origem ativa com evento antigo alerta', () => {
  const cls = classificarColeta(true, antigo, agora, 48);
  assert.equal(cls.estado, 'parada');
  assert.equal(cls.dispararia, true);
  assert.ok(cls.horas > 48);
  assert.equal(transicaoColeta(null, 'parada'), 'parada');
  assert.equal(transicaoColeta('ok', 'parada'), 'parada');
  assert.equal(transicaoColeta('aguardando_primeira_coleta', 'parada'), 'parada');
  assert.equal(transicaoColeta('parada', 'parada'), null);
});

test('origem inativa não alerta', () => {
  const semEvento = classificarColeta(false, null, agora, 48);
  assert.equal(semEvento.estado, 'inativo');
  assert.equal(semEvento.dispararia, false);
  const comEvento = classificarColeta(false, antigo, agora, 48);
  assert.equal(comEvento.estado, 'inativo');
  assert.equal(comEvento.dispararia, false);
});
