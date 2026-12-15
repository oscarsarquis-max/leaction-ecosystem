/**
 * FICHA — números da ficha técnica chegam do servidor como texto decimal ("2.145024").
 * Aqui só se arredonda para mostrar, meia para cima, sem passar por ponto flutuante.
 */

const DECIMAL = /^(-?)(\d+)(?:\.(\d+))?$/;

/** "2.145024", 2 → "2.15"; "439.2192", 1 → "439.2"; "-0.005", 2 → "-0.01". Texto inválido → null. */
export function arredondar(valor: string, casas: number): string | null {
  const m = DECIMAL.exec(valor.trim());
  if (!m) return null;
  const [, sinal, inteira, frac = ""] = m;
  const cheia = (frac + "0".repeat(casas + 1)).slice(0, casas + 1);
  let n = BigInt(inteira + cheia.slice(0, casas));
  if (Number(cheia[casas]) >= 5) n += 1n;
  let txt = n.toString().padStart(casas + 1, "0");
  const ip = casas > 0 ? txt.slice(0, -casas) : txt;
  const fp = casas > 0 ? txt.slice(-casas) : "";
  txt = fp ? `${ip}.${fp}` : ip;
  const zero = /^0(?:\.0+)?$/.test(txt);
  return (sinal && !zero ? "-" : "") + txt;
}

/** "5376.0" → "5.376,0" (milhar com ponto, decimal com vírgula). */
function br(texto: string): string {
  const [sinal, resto] = texto.startsWith("-") ? ["-", texto.slice(1)] : ["", texto];
  const [ip, fp] = resto.split(".");
  const milhar = ip.replace(/\B(?=(\d{3})+(?!\d))/g, ".");
  return sinal + (fp !== undefined ? `${milhar},${fp}` : milhar);
}

/** Número com casas fixas no formato brasileiro; null/"" → "—". */
export function numero(valor: string | null | undefined, casas: number): string {
  if (valor == null || valor === "") return "—";
  const r = arredondar(valor, casas);
  return r == null ? "—" : br(r);
}

export function reais(v: string | null | undefined): string {
  if (v == null || v === "") return "—";
  const n = numero(v, 2);
  return n.startsWith("-") ? `−R$ ${n.slice(1)}` : `R$ ${n}`;
}
export const gramas = (v: string | null | undefined) => (v == null || v === "" ? "—" : `${numero(v, 1)} g`);
export const pct = (v: string | null | undefined) => (v == null || v === "" ? "—" : `${numero(v, 1)} %`);
/** Percentual sem o símbolo, para colunas cujo título já diz "%". */
export const pct1 = (v: string | null | undefined) => numero(v, 1);
export const fator = (v: string | null | undefined) => numero(v, 2);
/** "3" → "3,0"; "60" → "60" — valor de regra (markup ou margem), sem perder casas. */
export function valorRegra(v: string): string {
  const limpo = v.includes(".") ? v.replace(/0+$/, "").replace(/\.$/, "") : v;
  return br(limpo.includes(".") ? limpo : `${limpo}.0`);
}
