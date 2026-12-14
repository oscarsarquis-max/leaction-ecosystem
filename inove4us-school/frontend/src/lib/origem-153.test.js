import test from 'node:test'
import assert from 'node:assert/strict'
import { capturarOrigemSessao, QA_MAX_AGE } from './origem-sessao.js'

function memoria(extra) {
  return Object.assign({ origem: null, cookie: '', cookieGravado: '' }, extra)
}

const HOST = 'https://school.inove4us.com.br'

test('a UTM da primeira página sobrevive à navegação na sessão', () => {
  const guarda = memoria()
  const primeira = capturarOrigemSessao(guarda, {
    href: `${HOST}/mesa?utm_source=teste&utm_medium=verificacao&utm_campaign=p153&token=segredo`,
    referrer: 'https://news.example/a?email=pessoa%40padaria.com&ok=1',
  })
  const seguinte = capturarOrigemSessao(guarda, {
    href: `${HOST}/desafio`,
    referrer: `${HOST}/mesa`,
  })
  assert.equal(seguinte.utm.source, 'teste')
  assert.equal(seguinte.utm.medium, 'verificacao')
  assert.equal(seguinte.utm.campaign, 'p153')
  assert.equal(seguinte.landing_page, primeira.landing_page)
  assert.equal(seguinte.landing_page.includes('token'), false)
  assert.equal(seguinte.referrer_url, 'https://news.example/a?ok=1')
})

test('sem UTM e sem referrer as três chaves ainda saem', () => {
  const bloco = capturarOrigemSessao(memoria(), {
    href: `${HOST}/`,
    referrer: '',
  })
  assert.deepEqual(bloco.utm, {
    source: '',
    medium: '',
    campaign: '',
    content: '',
    term: '',
  })
  assert.equal(bloco.referrer_url, '')
  assert.equal(bloco.landing_page, `${HOST}/`)
  assert.equal(Object.prototype.hasOwnProperty.call(bloco, 'utm'), true)
  assert.equal(Object.prototype.hasOwnProperty.call(bloco, 'referrer_url'), true)
  assert.equal(Object.prototype.hasOwnProperty.call(bloco, 'landing_page'), true)
})

test('qa=1 marca a sessão e grava o cookie por 30 dias', () => {
  const guarda = memoria()
  const bloco = capturarOrigemSessao(guarda, {
    href: `${HOST}/?qa=1`,
    referrer: '',
  })
  assert.equal(bloco.qa, true)
  assert.match(guarda.cookieGravado, new RegExp(`qa=1; Max-Age=${QA_MAX_AGE}`))
  const depois = capturarOrigemSessao(memoria({ cookie: 'qa=1' }), {
    href: `${HOST}/desafio`,
    referrer: '',
  })
  assert.equal(depois.qa, true)
})
