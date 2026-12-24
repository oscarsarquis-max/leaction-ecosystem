import assert from 'node:assert/strict';
import test from 'node:test';

import { contextFieldsFor, sectorContext } from './businessContext.js';
import { genesisPhaseSentence, plainLabel, plainPair } from './managerText.js';

test('rótulos de contexto saem do setor', () => {
  const school = sectorContext('Educacao', 'educacao-v1');
  const schoolFields = contextFieldsFor('Educacao', 'educacao-v1');
  assert.equal(school.title, 'Contexto da escola');
  assert.equal(schoolFields[0].label, 'Estudantes e famílias');
  assert.match(schoolFields[0].placeholder, /620 estudantes/);

  const telecom = sectorContext('Telecom', 'telecom-v1');
  const telecomFields = contextFieldsFor('Telecom', 'telecom-v1');
  assert.equal(telecomFields[0].label, 'Clientes');
  assert.match(telecomFields[0].placeholder, /telecom/);

  const work = sectorContext('Construcao Civil', 'construcao-v1');
  const workFields = contextFieldsFor('Construcao Civil', 'construcao-v1');
  assert.equal(work.title, 'Contexto da obra');
  assert.equal(workFields[0].label, 'Contratantes e usuários');
  assert.notEqual(workFields[0].placeholder, telecomFields[0].placeholder);
});

test('a frase da fase aparece uma vez', () => {
  const raw = 'A DeXter está montando a trajetória…';
  const sentence = genesisPhaseSentence(raw, 'PROCESSANDO');
  assert.equal(sentence, 'Escrevendo as iniciativas…');
  assert.equal(sentence.includes('A DeXter está montando a trajetória'), false);
});

test('cartão sem sigla nem prefixo de domínio', () => {
  const pair = plainPair('CORAÇÃO E CONEXÃO (HC)', 'PLATAFORMAS DIGITAIS (DP)');
  assert.equal(pair, 'Coração e Conexão · Plataformas Digitais');
  assert.equal(/\([A-Z]{1,8}\)/.test(pair), false);
  for (const prefix of ['dg · ', 'ds · ', 'dc · ', 'dm · ']) {
    assert.equal(plainLabel(`${prefix}Aulas sem interrupção`), 'Aulas sem interrupção');
  }
});
