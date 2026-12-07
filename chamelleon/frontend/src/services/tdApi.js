import { apiRequest } from './api';

export function getTdPlan() {
  return apiRequest('/td/plan');
}

export function saveTdPlan(payload) {
  return apiRequest('/td/plan', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
}

export function listTdSprints(kanbanStage) {
  const query = kanbanStage
    ? `?kanban_stage=${encodeURIComponent(kanbanStage)}`
    : '';
  return apiRequest(`/td/sprints${query}`);
}

export function fetchTdKanban() {
  return apiRequest('/td/sprints?board=1');
}

export function createTdSprint(payload) {
  return apiRequest('/td/sprints', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
}

export function updateTdSprint(sprintId, payload) {
  return apiRequest(`/td/sprints/${encodeURIComponent(sprintId)}`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
}

export function evaluateTdModulador(sprintId, evidencia) {
  return apiRequest(`/td/sprints/${encodeURIComponent(sprintId)}/modulador`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ evidencia }),
  });
}

export function promoteTdSprintToPlanning(sprintId) {
  return apiRequest(`/td/sprints/${encodeURIComponent(sprintId)}/promote-planning`, {
    method: 'POST',
  });
}

export function generateTdPlan(payload = {}) {
  return apiRequest('/td/plan/generate', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
}

export function getTdReadinessStatus() {
  return apiRequest('/td/readiness-status');
}

export function getTdGenesisStatus() {
  return apiRequest('/td/genesis-status');
}

// ── Capacity Planning ────────────────────────────────────────────────

export function listProfessionals({ activeOnly = false } = {}) {
  const query = activeOnly ? '?active=1' : '';
  return apiRequest(`/td/professionals${query}`);
}

export function listProfessionalRoles() {
  return apiRequest('/td/professional-roles');
}

export function createProfessional(payload) {
  return apiRequest('/td/professionals', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
}

export function updateProfessional(professionalId, payload) {
  return apiRequest(`/td/professionals/${encodeURIComponent(professionalId)}`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
}

export function deleteProfessional(professionalId) {
  return apiRequest(`/td/professionals/${encodeURIComponent(professionalId)}`, {
    method: 'DELETE',
  });
}

export function getTdSprintSquad(sprintId) {
  return apiRequest(`/td/sprints/${encodeURIComponent(sprintId)}/squad`);
}

export function listTdBlocos() {
  return apiRequest('/td/blocos');
}

export function listTdAtividades(sprintId) {
  return apiRequest(`/td/sprints/${encodeURIComponent(sprintId)}/atividades`);
}

export function createTdAtividade(sprintId, payload) {
  return apiRequest(`/td/sprints/${encodeURIComponent(sprintId)}/atividades`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
}

export function updateTdAtividade(atividadeId, payload) {
  return apiRequest(`/td/atividades/${encodeURIComponent(atividadeId)}`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
}

export function listTdAtividadesDoKr(krId) {
  return apiRequest(`/td/key-results/${encodeURIComponent(krId)}/atividades`);
}

export function saveTdSprintSquad(sprintId, payload) {
  return apiRequest(`/td/sprints/${encodeURIComponent(sprintId)}/squad`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
}
