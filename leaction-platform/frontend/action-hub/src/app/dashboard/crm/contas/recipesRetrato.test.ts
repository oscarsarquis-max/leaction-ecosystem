import test from 'node:test';
import assert from 'node:assert/strict';
import { nomeSistema, pertoDoLimite, usoReceitas, type RecipesRetrato } from './recipesRetrato.ts';

const base: RecipesRetrato = {
  plano: 'individual',
  plano_pago: true,
  receitas_ativas: 16,
  limite_receitas: 20,
  usuarios: 1,
  limite_usuarios: 1,
  data_ref: '2026-12-08',
};

test('uso de receitas e aviso de limite (80% ou mais)', () => {
  assert.equal(usoReceitas(base), '16/20 receitas');
  assert.equal(pertoDoLimite(base), true);
  assert.equal(pertoDoLimite({ ...base, receitas_ativas: 15 }), false);
  assert.equal(usoReceitas({ ...base, plano: 'rede', limite_receitas: null, receitas_ativas: 230 }), '230 receitas');
  assert.equal(pertoDoLimite({ ...base, limite_receitas: null }), false);
  assert.equal(pertoDoLimite(null), false);
  assert.equal(usoReceitas({ ...base, receitas_ativas: null }), null);
});

test('nomes dos sistemas', () => {
  assert.equal(nomeSistema('recipes'), 'Recipes');
  assert.equal(nomeSistema('recipo'), 'Recipo');
  assert.equal(nomeSistema('inove4us-school'), 'School');
  assert.equal(nomeSistema('novo'), 'novo');
});
