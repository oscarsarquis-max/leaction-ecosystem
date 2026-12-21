/**
 * Endereço digitado sem "https://" (ex.: inove4us.com.br) vira https://inove4us.com.br.
 * Devolve '' para vazio e null para algo que não forma um endereço web.
 */
export function normalizarUrl(valor: string): string | null {
  const v = valor.trim();
  if (!v) return '';
  const comEsquema = /^[a-z][a-z0-9+.-]*:\/\//i.test(v) ? v : `https://${v.replace(/^\/+/, '')}`;
  try {
    const u = new URL(comEsquema);
    if (u.protocol !== 'https:' && u.protocol !== 'http:') return null;
    if (!u.hostname.includes('.')) return null;
    return u.toString();
  } catch {
    return null;
  }
}
