'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const { capturarOrigemSessao, QA_MAX_AGE } = require('../app/static/origem-sessao');

function memoria(extra) {
  return Object.assign({ origem: null, cookie: '', cookieGravado: '' }, extra);
}

test('a UTM da primeira página sobrevive à navegação na sessão', () => {
  const guarda = memoria();
  const primeira = capturarOrigemSessao(guarda, {
    href: 'https://lepain.lojadepaes.com.br/pt?utm_source=teste&utm_medium=verificacao&utm_campaign=p153&token=segredo',
    referrer: 'https://news.example/a?email=pessoa%40padaria.com&ok=1',
  });
  const seguinte = capturarOrigemSessao(guarda, {
    href: 'https://lepain.lojadepaes.com.br/pt/insights/massa',
    referrer: 'https://lepain.lojadepaes.com.br/pt',
  });
  assert.equal(seguinte.utm.source, 'teste');
  assert.equal(seguinte.utm.medium, 'verificacao');
  assert.equal(seguinte.utm.campaign, 'p153');
  assert.equal(seguinte.landing_page, primeira.landing_page);
  assert.equal(seguinte.landing_page.includes('token'), false);
  assert.equal(seguinte.referrer_url, 'https://news.example/a?ok=1');
});

test('sem UTM e sem referrer as três chaves ainda saem', () => {
  const bloco = capturarOrigemSessao(memoria(), {
    href: 'https://lepain.lojadepaes.com.br/pt',
    referrer: '',
  });
  assert.deepEqual(bloco.utm, {
    source: '',
    medium: '',
    campaign: '',
    content: '',
    term: '',
  });
  assert.equal(bloco.referrer_url, '');
  assert.equal(bloco.landing_page, 'https://lepain.lojadepaes.com.br/pt');
  assert.equal(Object.prototype.hasOwnProperty.call(bloco, 'utm'), true);
  assert.equal(Object.prototype.hasOwnProperty.call(bloco, 'referrer_url'), true);
  assert.equal(Object.prototype.hasOwnProperty.call(bloco, 'landing_page'), true);
});

test('qa=1 marca a sessão e grava o cookie por 30 dias', () => {
  const guarda = memoria();
  const bloco = capturarOrigemSessao(guarda, {
    href: 'https://lepain.lojadepaes.com.br/pt?qa=1',
    referrer: '',
  });
  assert.equal(bloco.qa, true);
  assert.match(guarda.cookieGravado, new RegExp('qa=1; Max-Age=' + QA_MAX_AGE));
  const depois = capturarOrigemSessao(memoria({ cookie: 'qa=1' }), {
    href: 'https://lepain.lojadepaes.com.br/pt/insights',
    referrer: '',
  });
  assert.equal(depois.qa, true);
});
