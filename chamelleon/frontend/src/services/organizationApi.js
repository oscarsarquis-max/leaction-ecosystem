import { apiRequest } from './api';

export function fetchOrganizationPortfolio() {
  return apiRequest('/sysadmin/organization-portfolio');
}

export function fetchOrganizationPortfolioDetail(tenantId) {
  return apiRequest(`/sysadmin/organization-portfolio/${encodeURIComponent(tenantId)}`);
}

export function connectSchoolToInove(siteId, inoveInstituicaoId) {
  return apiRequest(`/sysadmin/sites/${encodeURIComponent(siteId)}/inove`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ inove_instituicao_id: inoveInstituicaoId }),
  });
}

export function listOrganizationalUnits() {
  return apiRequest('/organization/units');
}

export function createOrganizationalUnit(payload) {
  return apiRequest('/organization/units', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function updateOrganizationalUnit(unitId, payload) {
  return apiRequest(`/organization/units/${encodeURIComponent(unitId)}`, {
    method: 'PUT',
    body: JSON.stringify(payload),
  });
}

export function deleteOrganizationalUnit(unitId) {
  return apiRequest(`/organization/units/${encodeURIComponent(unitId)}`, {
    method: 'DELETE',
  });
}
