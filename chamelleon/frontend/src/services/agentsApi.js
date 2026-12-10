import { apiRequest } from './api';

export function fetchAgentsUsage(days = 30) {
  return apiRequest(`/sysadmin/agents-usage?days=${encodeURIComponent(days)}`);
}

export function fetchDexterSuggestions() {
  return apiRequest('/sysadmin/dexter-suggestions');
}
