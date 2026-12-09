'use strict';

const { describe, it } = require('node:test');
const assert = require('node:assert/strict');
const { mapContaRow, nomeDaConta, shapeRecipes } = require('./crm-contas');

const ESCOLA = 'e9aeac41-55aa-4eab-b223-f9f03be2fea0';
const PADARIA = '11111111-1111-4111-8111-111111111111';

describe('crm-contas recipes', () => {
  it('escola com contrato mantém o nome e não ganha retrato do Recipes', () => {
    const row = mapContaRow({
      instituicao_id: ESCOLA,
      meta_json: { razao_social: 'Escola Helenita' },
      order_payload: null,
      ident_nome: 'Nome que não deve vencer o contrato',
      snap_school: { licencas: { em_uso: 12, total_assentos: 40 } },
      snap_recipes: null,
      sistemas: ['inove4us-school'],
      contract_id: 'c1',
      contrato_status: 'active',
      plano: 'SCHOOL_PRO',
    });
    assert.equal(row.nome, 'Escola Helenita');
    assert.equal(row.plano, 'SCHOOL_PRO');
    assert.equal(row.contrato_status, 'active');
    assert.equal(row.tem_contrato, true);
    assert.equal(row.assentos, '12/40');
    assert.equal(row.recipes, null);
  });

  it('padaria sem contrato usa o nome da identidade e o último retrato', () => {
    const row = mapContaRow({
      instituicao_id: PADARIA,
      meta_json: null,
      order_payload: null,
      ident_nome: 'Padaria do Bairro',
      snap_recipes: {
        plano: 'individual',
        plano_pago: true,
        receitas_ativas: 16,
        limite_receitas: 20,
        usuarios: 1,
        limite_usuarios: 1,
        data_ref: '2026-12-09',
        nome_receita: 'não pode aparecer',
        custo: 12.5,
      },
      sistemas: ['recipes'],
    });
    assert.equal(row.nome, 'Padaria do Bairro');
    assert.equal(row.tem_contrato, false);
    assert.deepEqual(row.recipes, {
      plano: 'individual',
      plano_pago: true,
      receitas_ativas: 16,
      limite_receitas: 20,
      usuarios: 1,
      limite_usuarios: 1,
      data_ref: '2026-12-09',
    });
    assert.equal('nome_receita' in row.recipes, false);
    assert.equal('custo' in row.recipes, false);
  });

  it('sem contrato e sem identidade, o nome continua o id', () => {
    assert.equal(nomeDaConta(null, null, null, PADARIA), PADARIA);
    assert.equal(shapeRecipes(null), null);
    assert.equal(shapeRecipes({ plano: 'rede', receitas_ativas: 230 }).limite_receitas, null);
  });
});
