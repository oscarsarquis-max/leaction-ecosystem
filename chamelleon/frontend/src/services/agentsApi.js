import { apiRequest } from './api';

export function fetchAgentsUsage(days = 30) {
  return apiRequest(`/sysadmin/agents-usage?days=${encodeURIComponent(days)}`);
}
