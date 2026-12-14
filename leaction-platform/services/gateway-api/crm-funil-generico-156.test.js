'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const { FUNIS, FALLBACK_SISTEMA, resolveFunil } = require('./crm-funis');

test('sistema sem funil próprio devolve generico com fallbackDe preenchido', () => {
  assert.equal(FALLBACK_SISTEMA, 'generico');
  for (const slug of ['lepain', 'centraldopadeiro', 'chamelleon', 'origem-que-nao-existe']) {
    const funil = resolveFunil(slug);
    assert.equal(funil.fallbackDe, 'generico');
    assert.equal(funil.sistema, 'generico');
    assert.equal(funil.modelo, 'generico');
    assert.equal(funil.solicitado, slug);
    assert.equal(funil.funilSql, FUNIS.generico.funilSql);
    assert.deepEqual(
      funil.etapas.map((etapa) => etapa.chave),
      ['visita', 'acesso', 'uso']
    );
  }
  assert.match(FUNIS.generico.funilSql, /tipo_evento = 'pageview'/);
  assert.match(FUNIS.generico.funilSql, /login_sucesso/);
  assert.match(FUNIS.generico.funilSql, /tipo_evento <> 'pageview'/);
  assert.match(FUNIS.generico.funilSql, /conta_snapshot/);
});

test('sistema com funil próprio não cai no generico', () => {
  for (const slug of ['inove4us', 'inove4us-school', 'paneldx', 'lojadepaes', 'recipes']) {
    const funil = resolveFunil(slug);
    assert.equal(funil.fallbackDe, null);
    assert.equal(funil.sistema, slug);
    assert.equal(funil.modelo, FUNIS[slug].modelo);
    assert.equal(funil.funilSql, FUNIS[slug].funilSql);
    assert.notEqual(funil.modelo, 'generico');
  }
  assert.equal(FUNIS.paneldx.modelo, 'paneldx_freemium');
  assert.equal(FUNIS.recipes.modelo, 'recipes_assinatura');
});
