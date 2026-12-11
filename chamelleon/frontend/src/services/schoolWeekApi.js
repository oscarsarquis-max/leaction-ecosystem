import { apiRequest } from './api';

export function getSchoolWeek({ week, siteId } = {}) {
  const params = new URLSearchParams();
  if (week) params.set('week', week);
  if (siteId) params.set('site_id', siteId);
  const query = params.toString() ? `?${params.toString()}` : '';
  return apiRequest(`/client/school-week${query}`);
}

export function createSchoolChallenge(cause) {
  return apiRequest('/client/school-week/challenge', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ cause }),
  });
}
