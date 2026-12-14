'use client';

/**
 * fetch das telas do Action-Sponge: anexa o JWT da sessão do Hub.
 * As rotas /api/crm/* só respondem a administradores (ver lib/crm-auth.ts).
 */
const HUB_SESSION_KEY = 'actionhub_session';

function tokenDaSessao(): string {
  if (typeof window === 'undefined') return '';
  try {
    const raw = localStorage.getItem(HUB_SESSION_KEY);
    if (!raw) return '';
    const s = JSON.parse(raw) as { token?: string | null };
    return String(s?.token || '').trim();
  } catch {
    return '';
  }
}

export function crmFetch(input: string, init: RequestInit = {}): Promise<Response> {
  const headers = new Headers(init.headers || {});
  const token = tokenDaSessao();
  if (token && !headers.has('Authorization')) headers.set('Authorization', `Bearer ${token}`);
  return fetch(input, { ...init, headers });
}
