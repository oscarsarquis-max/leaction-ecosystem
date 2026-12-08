/** Destino após login bem-sucedido. Todos os papéis entram no Chamelleon. */
export function resolvePostLoginTarget() {
  return { type: 'internal', path: '/' };
}

export function applyPostLoginRedirect(loginData, navigate) {
  const path = loginData?.redirect || resolvePostLoginTarget().path;
  navigate(path, { replace: true });
  return 'internal';
}
