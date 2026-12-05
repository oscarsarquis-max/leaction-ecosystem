import test from 'node:test';
import assert from 'node:assert/strict';
import { mergePlanMeta, metaFromEntitlements, entitlementsFromMeta } from './planMeta.ts';

const existente = {
  checkout_mode: 'subscription',
  periodicidade: 'mensal',
  period_months: 1,
  meses: 1,
  display_order: 20,
  direitos: { nivel: 'site', receitas: 100, usuarios: 5, unidades: 1 },
  entitlements: { nivel: 'site', receitas: 100, usuarios: 5, unidades: 1 },
};

test('criador mantém checkout_mode e periodicidade ao salvar', () => {
  const edited = metaFromEntitlements([
    { key: 'nivel', value: 'site', kind: 'string' },
    { key: 'receitas', value: '100', kind: 'number' },
    { key: 'usuarios', value: '5', kind: 'number' },
    { key: 'unidades', value: '1', kind: 'number' },
  ]);
  const meta = mergePlanMeta(existente, {
    ...edited,
    permite_mensal_avulso: true,
    permite_recorrencia: true,
    display_order: 2,
    recommended: true,
    destaque_texto: 'Para equipes',
    vendavel: true,
  });
  assert.equal(meta.checkout_mode, 'subscription');
  assert.equal(meta.periodicidade, 'mensal');
  assert.equal(meta.period_months, 1);
  assert.equal(meta.display_order, 2);
  assert.equal(meta.permite_recorrencia, true);
});

test('sem limite grava null e o vazio não vira 0', () => {
  const meta = metaFromEntitlements([
    { key: 'receitas', value: '', kind: 'number', unlimited: true },
  ]);
  assert.equal((meta.direitos as { receitas: unknown }).receitas, null);
  assert.throws(
    () => metaFromEntitlements([{ key: 'receitas', value: '', kind: 'number' }]),
    /sem limite/
  );
  const linhas = entitlementsFromMeta({ direitos: { receitas: null } });
  assert.equal(linhas[0].unlimited, true);
});
