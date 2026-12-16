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
