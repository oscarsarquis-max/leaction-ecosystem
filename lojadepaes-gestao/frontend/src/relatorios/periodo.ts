/** Datas em texto ISO (AAAA-MM-DD), sem fuso: o "hoje" vem do servidor, no fuso da padaria. */

function aData(iso: string): Date {
  const [a, m, d] = iso.split("-").map(Number);
  return new Date(Date.UTC(a, m - 1, d));
}

function aIso(data: Date): string {
  return data.toISOString().slice(0, 10);
}

export function somarDias(iso: string, dias: number): string {
  const d = aData(iso);
  d.setUTCDate(d.getUTCDate() + dias);
  return aIso(d);
}

export type Atalho = "ontem" | "hoje" | "7dias" | "mes";

export const ATALHOS: { id: Atalho; rotulo: string }[] = [
  { id: "ontem", rotulo: "Ontem" },
  { id: "hoje", rotulo: "Hoje" },
  { id: "7dias", rotulo: "Últimos 7 dias" },
  { id: "mes", rotulo: "Este mês" },
];

/** "Últimos 7 dias" conta só dias fechados: termina ontem. */
export function intervaloDo(atalho: Atalho, hoje: string): { de: string; ate: string } {
  if (atalho === "hoje") return { de: hoje, ate: hoje };
  if (atalho === "ontem") {
    const ontem = somarDias(hoje, -1);
    return { de: ontem, ate: ontem };
  }
  if (atalho === "7dias") return { de: somarDias(hoje, -7), ate: somarDias(hoje, -1) };
  return { de: `${hoje.slice(0, 8)}01`, ate: hoje };
}

export function atalhoDe(de: string, ate: string, hoje: string): Atalho | null {
  return ATALHOS.find((a) => {
    const i = intervaloDo(a.id, hoje);
    return i.de === de && i.ate === ate;
  })?.id ?? null;
}

export function diasEntre(de: string, ate: string): number {
  return Math.round((aData(ate).getTime() - aData(de).getTime()) / 86_400_000) + 1;
}

const MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro"];
const SEMANA = ["domingo", "segunda", "terça", "quarta", "quinta", "sexta", "sábado"];

/** "terça, 15 de dezembro" · "1 a 15 de dezembro" · "28 de novembro a 4 de dezembro". */
export function tituloPeriodo(de: string, ate: string): string {
  const a = aData(de);
  const b = aData(ate);
  const dia = (d: Date) => d.getUTCDate();
  const mes = (d: Date) => MESES[d.getUTCMonth()];
  if (de === ate) return `${SEMANA[a.getUTCDay()]}, ${dia(a)} de ${mes(a)}`;
  const ano = a.getUTCFullYear() !== b.getUTCFullYear() ? ` de ${a.getUTCFullYear()}` : "";
  if (a.getUTCMonth() === b.getUTCMonth() && !ano) return `${dia(a)} a ${dia(b)} de ${mes(b)}`;
  return `${dia(a)} de ${mes(a)}${ano} a ${dia(b)} de ${mes(b)}`;
}

/** Segunda-feira da semana de `iso`. */
export function segunda(iso: string): string {
  const d = aData(iso);
  const dia = d.getUTCDay();
  return somarDias(iso, dia === 0 ? -6 : 1 - dia);
}

export function ultimoDiaDoMes(iso: string): string {
  const [a, m] = iso.split("-").map(Number);
  return aIso(new Date(Date.UTC(a, m, 0)));
}

export function somarMeses(iso: string, meses: number): string {
  const [a, m] = iso.split("-").map(Number);
  const d = new Date(Date.UTC(a, m - 1 + meses, 1));
  return aIso(d);
}

/** O último período fechado de cada periodicidade: ontem, a semana passada, o mês passado, os últimos 7 dias. */
export function periodoPadrao(periodicidade: "diaria" | "semanal" | "mensal" | "livre", hoje: string): { de: string; ate: string } {
  if (periodicidade === "diaria") {
    const o = somarDias(hoje, -1);
    return { de: o, ate: o };
  }
  if (periodicidade === "semanal") {
    const s = somarDias(segunda(hoje), -7);
    return { de: s, ate: somarDias(s, 6) };
  }
  if (periodicidade === "mensal") {
    const ini = somarMeses(`${hoje.slice(0, 8)}01`, -1);
    return { de: ini, ate: ultimoDiaDoMes(ini) };
  }
  return { de: somarDias(hoje, -7), ate: somarDias(hoje, -1) };
}

export function nomeMes(iso: string): string {
  const [a, m] = iso.split("-").map(Number);
  const nome = MESES[m - 1];
  return `${nome.charAt(0).toUpperCase()}${nome.slice(1)} de ${a}`;
}

export function diaCurto(iso: string): string {
  const d = aData(iso);
  return `${SEMANA[d.getUTCDay()].slice(0, 3)} ${String(d.getUTCDate()).padStart(2, "0")}/${String(d.getUTCMonth() + 1).padStart(2, "0")}`;
}
