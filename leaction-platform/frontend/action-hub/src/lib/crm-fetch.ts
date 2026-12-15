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
  return fetch(input, { ...init, headers }).then((resp) => {
    // Sessão do Hub expirada ou trocada: volta ao login em vez de mostrar "nao_autorizado" na tela.
    if (resp.status === 401 && typeof window !== 'undefined') {
      const next = encodeURIComponent(window.location.pathname + window.location.search);
      const motivo = encodeURIComponent('Sua sessão expirou. Entre de novo para continuar no Action-Sponge.');
      window.location.assign(`/?next=${next}&login_reason=${motivo}#actionhub-login`);
    }
    return resp;
  });
}
