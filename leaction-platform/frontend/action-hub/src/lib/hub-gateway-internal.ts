/**
 * Destino interno do gateway. Única fonte: HUB_GATEWAY_INTERNAL_URL.
 * Sem porta fixa — local e produção definem o valor no ambiente.
 */
export function hubGatewayInternalUrl(): string {
  return String(process.env.HUB_GATEWAY_INTERNAL_URL || '')
    .trim()
    .replace(/\/$/, '');
}

export function requireHubGatewayInternalUrl(): string {
  const url = hubGatewayInternalUrl();
  if (!url) {
    throw new Error('HUB_GATEWAY_INTERNAL_URL ausente');
  }
  return url;
}
