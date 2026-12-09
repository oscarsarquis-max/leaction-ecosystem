'use strict';

/** SPG1 — mapa de funcionalidades da Loja, do LePain e da Central do Padeiro. */
const test = require('node:test');
const assert = require('node:assert/strict');
const { classificarEvento } = require('./crm-funcionalidades');
const { sanitizarIngestaoLoja } = require('./crm-tracking');

const cls = (sistema, tipo, url) =>
  classificarEvento({ sistema_origem: sistema, tipo_evento: tipo, url_pagina: url }).chave;

test('Loja: a página decide a funcionalidade (não é mais tudo Vitrine)', () => {
  assert.equal(cls('lojadepaes', 'pageview', '/'), 'vitrine');
  assert.equal(cls('lojadepaes', 'pageview', '/paes/pao-rustico'), 'vitrine');
  assert.equal(cls('lojadepaes', 'pageview', '/pedido/novo'), 'pedido');
  assert.equal(cls('lojadepaes', 'pageview', '/pedido'), 'pedido');
  assert.equal(cls('lojadepaes', 'pageview', '/acompanhar'), 'pedido');
  assert.equal(cls('lojadepaes', 'pageview', '/biblioteca/calculadora'), 'biblioteca');
  assert.equal(cls('lojadepaes', 'pageview', '/receitas/focaccia'), 'biblioteca');
  assert.equal(cls('lojadepaes', 'pageview', '/combo/abc'), 'combos');
  assert.equal(cls('lojadepaes', 'pageview', '/parceiros/queijaria'), 'combos');
  assert.equal(cls('lojadepaes', 'pageview', '/b2b'), 'b2b');
});

test('Loja: eventos novos caem na funcionalidade certa', () => {
  assert.equal(cls('lojadepaes', 'carrinho_adicionar', '/'), 'pedido');
  assert.equal(cls('lojadepaes', 'criar_pao_iniciar', '/'), 'crie_seu_pao');
  assert.equal(cls('lojadepaes', 'criar_pao_adicionar', '/'), 'crie_seu_pao');
  assert.equal(cls('lojadepaes', 'entrar_codigo_pedir', '/pedido/novo'), 'fidelidade');
  assert.equal(cls('lojadepaes', 'entrar_codigo_sucesso', '/'), 'fidelidade');
  assert.equal(cls('lojadepaes', 'fidelidade_cadastrar', '/'), 'fidelidade');
  assert.equal(cls('lojadepaes', 'gigio_perguntar', '/biblioteca/x'), 'gigio');
  assert.equal(cls('lojadepaes', 'b2b_interesse_enviar', '/b2b'), 'b2b');
  assert.equal(cls('lojadepaes', 'pagamento_registrar', '/'), 'financeiro');
});

test('LePain: seções pelo endereço; a capa não engole as outras', () => {
  assert.equal(cls('lepain', 'pageview', '/pt'), 'inicio');
  assert.equal(cls('lepain', 'pageview', '/en'), 'inicio');
  assert.equal(cls('lepain', 'pageview', '/pt/insights/o-miolo'), 'insights');
  assert.equal(cls('lepain', 'pageview', '/en/right-now'), 'right_now');
  assert.equal(cls('lepain', 'enquete_votar', '/pt/right-now'), 'right_now');
  assert.equal(cls('lepain', 'rn_quero', '/pt/right-now/x'), 'right_now');
  assert.equal(cls('lepain', 'cta_loja', '/pt'), 'saidas');
});

test('Central: visita e cliques por destino', () => {
  assert.equal(cls('centraldopadeiro', 'pageview', '/'), 'visita');
  assert.equal(cls('centraldopadeiro', 'cta_recipes', '/'), 'recipes');
  assert.equal(cls('centraldopadeiro', 'cta_loja', '/'), 'loja');
  assert.equal(cls('centraldopadeiro', 'cta_lepain', '/'), 'lepain');
  assert.equal(cls('centraldopadeiro', 'cta_parceiro', '/'), 'parceiros');
  assert.equal(cls('centraldopadeiro', 'gigio_perguntar', '/'), 'gigio');
  assert.equal(cls('centraldopadeiro', 'cta_whatsapp', '/'), 'contato');
});

test('Inove e School seguem iguais', () => {
  assert.equal(cls('inove4us', 'aula_gerar', '/'), 'dia_a_dia');
  assert.equal(cls('inove4us-school', 'turma_criar', '/'), 'secretaria');
});

test('LePain e Central não gravam instituição nem dado pessoal, como a Loja', () => {
  for (const origem of ['lepain', 'centraldopadeiro']) {
    const out = sanitizarIngestaoLoja(origem, {
      usuario: { ref: 'ana@exemplo.com', intId: null },
      instituicaoId: '7f0c1c1e-0000-4000-8000-000000000001',
      usuarioNome: 'Ana',
      instituicaoNome: 'Escola',
      dados: { rotulo: 'Assinar o Site' },
    });
    assert.equal(out.usuario.ref, null);
    assert.equal(out.instituicaoId, null);
    assert.equal(out.usuarioNome, null);
    assert.equal(out.instituicaoNome, null);
  }
  const school = sanitizarIngestaoLoja('inove4us-school', {
    usuario: { ref: '12', intId: 12 },
    instituicaoId: 'x',
    usuarioNome: 'Prof',
    instituicaoNome: 'Escola',
    dados: null,
  });
  assert.equal(school.instituicaoNome, 'Escola');
});

test('Recipes (SPG1-C): telas e ações caem na funcionalidade certa; o acesso segue igual', () => {
  assert.equal(cls('recipes', 'tela_hoje', '/'), 'hoje');
  assert.equal(cls('recipes', 'tela_entradas', '/entradas'), 'entradas');
  assert.equal(cls('recipes', 'entrada_lancar', '/entradas/nova'), 'entradas');
  assert.equal(cls('recipes', 'tela_receitas', '/receitas/x'), 'receitas');
  assert.equal(cls('recipes', 'receita_salvar', '/receitas/x'), 'receitas');
  assert.equal(cls('recipes', 'gigio_sugerir', '/receitas/x'), 'gigio');
  assert.equal(cls('recipes', 'producao_programar', '/producao'), 'producao');
  assert.equal(cls('recipes', 'tela_custos', '/gestao/custos'), 'custos');
  assert.equal(cls('recipes', 'tela_configuracoes', '/gestao/usuarios'), 'configuracoes');
  assert.equal(cls('recipes', 'tela_plano', '/gestao/plano'), 'comercial');
  assert.equal(cls('recipes', 'checkout_iniciar', '/gestao/plano'), 'comercial');
  assert.equal(cls('recipes', 'cadastro_concluir', '/'), 'acesso');
  assert.equal(cls('recipes', 'pageview', '/'), 'acesso');
  assert.equal(cls('recipes', 'pageview', '/gestao/plano'), 'comercial');
});

