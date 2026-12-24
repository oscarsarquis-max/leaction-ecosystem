import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';

const app = readFileSync(new URL('../App.jsx', import.meta.url), 'utf8');
const nav = readFileSync(new URL('./journeyState.js', import.meta.url), 'utf8');

test('rotas antigas voltam para a trajetória', () => {
  assert.match(app, /path="td\/kanban" element=\{<Navigate to="\/trajetoria"/);
  assert.match(app, /path="desafios" element=\{<Navigate to="\/trajetoria"/);
  assert.match(app, /path="desafios\/:id" element=\{<LegacyChallengeRedirect/);
  assert.equal(app.includes('<TdKanban'), false);
});

test('menu da trajetória sem execução das sprints', () => {
  assert.match(nav, /label: 'Trajetória'/);
  assert.match(nav, /Plano da trajetória/);
  assert.match(nav, /Time da transformação/);
  assert.equal(nav.includes('Execução das sprints'), false);
  assert.equal(nav.includes("label: 'Desafios'"), false);
});
