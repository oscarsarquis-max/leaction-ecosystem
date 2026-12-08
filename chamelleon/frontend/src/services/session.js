const SESSION_KEY = 'chamelleon_session';

export function getSession() {
  try {
    const raw = localStorage.getItem(SESSION_KEY);
    return raw ? JSON.parse(raw) : null;
  } catch {
    return null;
  }
}

export function saveSession(session) {
  localStorage.setItem(SESSION_KEY, JSON.stringify(session));
}

export function clearSession() {
  localStorage.removeItem(SESSION_KEY);
}

export function isAuthenticated() {
  const session = getSession();
  return Boolean(session?.userId && (session?.tenantId || session?.systemRole === 'sysadmin'));
}

export function sessionTenantHeader(session = getSession()) {
  return session?.activeTenantId || session?.tenantId || null;
}
