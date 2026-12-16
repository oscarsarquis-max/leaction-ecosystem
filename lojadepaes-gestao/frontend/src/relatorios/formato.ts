import { arredondar, numero } from "../lib/decimal";

/** Quantidade da unidade base para leitura: 25707,05 g → "25,707 kg"; 490 g → "490 g"; 12 un → "12 un". */
export function quantidade(valor: string | null | undefined, base: string): string {
  if (valor == null || valor === "") return "—";
  const negativo = valor.trim().startsWith("-");
  const abs = negativo ? valor.trim().slice(1) : valor.trim();
  const mil = arredondar(abs, 0);
  const grande = mil !== null && mil.length >= 4;
  if ((base === "g" || base === "ml") && grande) {
    const [ip, fp = ""] = abs.split(".");
    const pad = ip.padStart(4, "0");
    const deslocado = `${pad.slice(0, -3)}.${pad.slice(-3)}${fp}`;
    return `${negativo ? "-" : ""}${numero(deslocado, 3)} ${base === "g" ? "kg" : "L"}`;
  }
  const casas = base === "un" ? 0 : 1;
  const texto = numero(abs, casas).replace(/,0$/, "");
  return `${negativo ? "-" : ""}${texto} ${base}`;
}

export function inteiro(n: number): string {
  return new Intl.NumberFormat("pt-BR").format(n);
}

export function sinal(n: number): string {
  if (n === 0) return "0";
  return n > 0 ? `+${inteiro(n)}` : `−${inteiro(-n)}`;
}

/** Texto digitado → string decimal ("9,50" → "9.50"; "1.250,5" → "1250.5"; "12" → "12"). Inválido → null. */
export function decimalDigitado(texto: string): string | null {
  let t = texto.trim();
  if (t.includes(",")) t = t.replace(/\./g, "").replace(",", ".");
  return /^\d+(\.\d+)?$/.test(t) ? t : null;
}

/** "9.5" → "9,50" para preencher o campo. */
export function paraCampo(valor: string | null | undefined, casas: number): string {
  if (valor == null || valor === "") return "";
  return numero(valor, casas).replace(/\./g, "");
}
