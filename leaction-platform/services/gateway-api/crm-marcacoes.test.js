'use strict';

const { describe, it } = require('node:test');
const assert = require('node:assert/strict');
const {
  SEED_INSTITUICOES_TESTE,
  SEED_USUARIOS_TESTE,
  SEED_HOMOLOGACAO,
  parseIncluirTeste,
  resolveCategoria,
  filterContasInstituicao,
  injectSessaoCategoriaFilter,
  annotateCategoria,
} = require('./crm-marcacoes');

const HELENITA = 'e9aeac41-55aa-4eab-b223-f9f03be2fea0';
const ESCOLA_TESTE = '3fa7aff7-4bd1-4e7f-ae64-76d5eb781e50';
const ESCOLA_UNLOCK = '736c53fc-2f3a-41aa-9a6b-fd642da6d1dc';
const HORIZONTE = 'a1111111-1111-4111-8111-111111111111';

function indexFromSeed() {
  const instituicoes = new Map();
  const usuarios = new Map();
  for (const row of SEED_INSTITUICOES_TESTE) {
    const payload = { categoria: 'teste', motivo: row.motivo, sistema_origem: 'inove4us-school' };
    instituicoes.set(row.ref.toLowerCase(), payload);
  }
  for (const row of SEED_USUARIOS_TESTE) {
    usuarios.set(`inove4us:${row.ref}`, {
      categoria: 'teste',
      motivo: row.motivo,
      sistema_origem: 'inove4us',
    });
  }
  for (const row of SEED_HOMOLOGACAO) {
    usuarios.set(`${row.sistema_origem}:${row.ref}`, {
      categoria: 'homologacao',
      motivo: row.motivo,
      sistema_origem: row.sistema_origem,
    });
  }
  return { instituicoes, usuarios };
}

describe('crm-marcacoes', () => {
  it('parseIncluirTeste', () => {
    assert.equal(parseIncluirTeste('1'), true);
    assert.equal(parseIncluirTeste('true'), true);
    assert.equal(parseIncluirTeste(undefined), false);
    assert.equal(parseIncluirTeste('0'), false);
  });

  it('com o seed, Helenita aparece no Pós-venda e as 3 escolas de teste não', () => {
    const index = indexFromSeed();
    const contas = [
      { instituicao_id: HELENITA, nome: 'Helenita' },
      { instituicao_id: ESCOLA_TESTE, nome: 'Escola Teste' },
      { instituicao_id: ESCOLA_UNLOCK, nome: 'Unlock' },
      { instituicao_id: HORIZONTE, nome: 'Horizonte' },
    ];
    const { contas: out, testeHidden } = filterContasInstituicao(contas, index, {
      incluirTeste: false,
    });
    assert.equal(out.length, 1);
    assert.equal(out[0].instituicao_id, HELENITA);
    assert.equal(out[0].categoria, 'real');
    assert.equal(testeHidden.length, 3);
  });

  it('incluir_teste=1 traz as 4', () => {
    const index = indexFromSeed();
    const contas = [
      { instituicao_id: HELENITA, nome: 'Helenita' },
      { instituicao_id: ESCOLA_TESTE, nome: 'Escola Teste' },
      { instituicao_id: ESCOLA_UNLOCK, nome: 'Unlock' },
      { instituicao_id: HORIZONTE, nome: 'Horizonte' },
    ];
    const { contas: out } = filterContasInstituicao(contas, index, { incluirTeste: true });
    assert.equal(out.length, 4);
    assert.equal(out.filter((c) => c.categoria === 'teste').length, 3);
    assert.equal(out.filter((c) => c.categoria === 'real').length, 1);
  });

  it('funil exclui eventos de teste via injectSessaoCategoriaFilter', () => {
    const sql = `WHERE s.sistema_origem = $1 AND ($2::uuid IS NULL OR s.instituicao_id = $2::uuid)`;
    const filtered = injectSessaoCategoriaFilter(sql, { incluirTeste: false });
    assert.match(filtered, /crm_marcacoes/);
    assert.match(filtered, /\) = 'real'/);
    assert.doesNotMatch(filtered, /IN \('real', 'teste'\)/);
    const withTeste = injectSessaoCategoriaFilter(sql, { incluirTeste: true });
    assert.match(withTeste, /IN \('real', 'teste'\)/);
  });

  it('eventos do homologador são homologacao mesmo dentro da Escola Teste', () => {
    const index = indexFromSeed();
    const cat = resolveCategoria(
      {
        sistemaOrigem: 'inove4us',
        instituicaoId: ESCOLA_TESTE,
        usuarioOrigemRef: '21',
      },
      index
    );
    assert.equal(cat, 'homologacao');
    const item = annotateCategoria(
      {
        sistema_origem: 'inove4us',
        instituicao_id: ESCOLA_TESTE,
        usuario_origem_ref: '21',
        tipo_evento: 'pageview',
      },
      index
    );
    assert.equal(item.categoria, 'homologacao');
  });

  it('sessão anônima sem instituição nem usuário conta como real', () => {
    const index = indexFromSeed();
    assert.equal(
      resolveCategoria(
        { sistemaOrigem: 'inove4us', instituicaoId: null, usuarioOrigemRef: null },
        index
      ),
      'real'
    );
  });

  it('usuário de teste vence instituição real', () => {
    const index = indexFromSeed();
    assert.equal(
      resolveCategoria(
        {
          sistemaOrigem: 'inove4us',
          instituicaoId: HELENITA,
          usuarioOrigemRef: '13',
        },
        index
      ),
      'teste'
    );
  });
});
