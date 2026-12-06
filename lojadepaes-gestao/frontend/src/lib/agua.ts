/**
 * Teor de água: tudo em texto decimal, nunca em número de ponto flutuante.
 * O servidor guarda Numeric(5,2) e recusa a 3ª casa; aqui a tela só valida, normaliza e mostra.
 */

/** 0 a 100, com até 2 casas, vírgula ou ponto. */
const VALIDO = /^(?:100(?:[.,]0{1,2})?|\d{1,2}(?:[.,]\d{1,2})?)$/;

/** "75,6" → "75.6"; inválido (3ª casa, acima de 100, letras) → null. Sem arredondar. */
export function normalizarPct(texto: string): string | null {
  const limpo = texto.trim().replace(/\s*%$/, "");
  if (!VALIDO.test(limpo)) return null;
  return limpo.replace(",", ".");
}

/** "75.60" → "75,6 %"; "100.00" → "100 %"; "0.10" → "0,1 %". Só tira zeros à direita: o valor é o mesmo. */
export function pctTexto(pct: string): string {
  let t = pct.trim();
  if (t.includes(".")) t = t.replace(/0+$/, "").replace(/\.$/, "");
  return `${t.replace(".", ",")} %`;
}

/** Gramas com no máximo 1 casa, para a lista de onde vem a água. */
export function gramas1(valor: number): string {
  return `${new Intl.NumberFormat("pt-BR", { maximumFractionDigits: 1 }).format(valor)} g`;
}

/** "TACO 4ª ed." + 489 → "TACO 4ª ed., nº 489" (o texto que fica no ingrediente). */
export function fonteCompleta(fonte: string, numero: number | null): string {
  return numero == null ? fonte : `${fonte}, nº ${numero}`;
}
