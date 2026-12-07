/** Destino após login bem-sucedido. Todos os papéis entram no Chamelleon. */
export function resolvePostLoginTarget() {
  return { type: 'internal', path: '/' };
}

export function applyPostLoginRedirect(_loginData, navigate) {
  const target = resolvePostLoginTarget();
  navigate(target.path, { replace: true });
  return target.type;
}
