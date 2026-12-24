import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import { formatDecimal, formatMeasure, formatPath } from './managerText.js';

const files = [
  '../pages/TransformationTeam.jsx',
  '../pages/Desafios.jsx',
  '../pages/TrajetoriaIniciativa.jsx',
  '../pages/TdPlanManager.jsx',
  '../components/DexterLauncher.jsx',
  '../components/td/TdSprintSquadSection.jsx',
];

const banned = /\b(desafios?|squads?|sprints?)\b/i;

function visible(source) {
  const strings = [...source.matchAll(/(['"`])(?:\\.|(?!\1).)*\1/g)].map((match) => match[0]);
  const jsx = [...source.matchAll(/>([^<>{]+)</g)].map((match) => match[1]);
  return [...strings, ...jsx]
    .join('\n')
    .replace(/\/td\/desafios[^\s'"`]*/g, '')
    .replace(/squad_member/g, '')
    .replace(/'sprint'/g, '')
    .replace(/"sprint"/g, '');
}

test('textos do gestor sem desafio, squad ou sprint', () => {
  const found = [];
  for (const file of files) {
    const source = visible(readFileSync(new URL(file, import.meta.url), 'utf8'));
    source.split('\n').forEach((line, index) => {
      if (banned.test(line)) found.push(`${file}:${index + 1}:${line.trim()}`);
    });
  }
  assert.deepEqual(found, []);
});

test('números do gestor usam vírgula', () => {
  assert.equal(formatDecimal(1.5), '1,5');
  assert.equal(formatMeasure(2.28, 'nota'), '2,28 nota');
  assert.equal(formatPath(2.28, 3, 76), '2,28 de 3,0 (76% do caminho)');
});
