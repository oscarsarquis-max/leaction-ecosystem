/**
 * RECIPO-09 · relatórios personalizados (o gerador).
 * Um modelo guarda título, periodicidade, campos em ordem, agrupamento, gráfico e os papéis que veem.
 * As linhas são sempre os dias; o total do período vem por último. Números como string decimal, sem arredondar.
 */

export type Periodicidade = "diaria" | "semanal" | "mensal" | "livre";
export type Agrupar = "nenhum" | "familia" | "produto" | "fornada" | "loja";
export type TipoGrafico = "barras" | "linha";
export type Papel = "dono" | "operador" | "somente_leitura";

export type CampoId =
  | "produzido"
  | "planejado"
  | "diferenca"
  | "custo_ingredientes"
  | "vendido_valor"
  | "vendido_un"
  | "sobra"
  | "compras";

export type CampoCatalogo = {
  id: CampoId;
  rotulo: string;
  /** "R$" soma em dinheiro; "un" soma unidades de produto. */
  unidade: "R$" | "un";
  assunto: "Produção" | "Vendas" | "Compras";
  /** Agrupamentos em que o campo faz sentido. "nenhum" vale para todos. */
  agrupa: Agrupar[];
};

export const CATALOGO: CampoCatalogo[] = [
  { id: "produzido", rotulo: "Produzido", unidade: "un", assunto: "Produção", agrupa: ["nenhum", "familia", "produto", "fornada"] },
  { id: "planejado", rotulo: "Planejado", unidade: "un", assunto: "Produção", agrupa: ["nenhum", "familia", "produto", "fornada"] },
  { id: "diferenca", rotulo: "Diferença", unidade: "un", assunto: "Produção", agrupa: ["nenhum", "familia", "produto", "fornada"] },
  { id: "custo_ingredientes", rotulo: "Custo dos ingredientes", unidade: "R$", assunto: "Produção", agrupa: ["nenhum", "familia", "produto", "fornada"] },
  { id: "vendido_valor", rotulo: "Vendido", unidade: "R$", assunto: "Vendas", agrupa: ["nenhum", "familia", "produto"] },
  { id: "vendido_un", rotulo: "Vendido", unidade: "un", assunto: "Vendas", agrupa: ["nenhum", "familia", "produto"] },
  { id: "sobra", rotulo: "Sobra", unidade: "un", assunto: "Vendas", agrupa: ["nenhum", "familia", "produto"] },
  { id: "compras", rotulo: "Compras", unidade: "R$", assunto: "Compras", agrupa: ["nenhum"] },
];

export const CAMPO = Object.fromEntries(CATALOGO.map((c) => [c.id, c])) as Record<CampoId, CampoCatalogo>;

export const ASSUNTOS: CampoCatalogo["assunto"][] = ["Produção", "Vendas", "Compras"];

export function rotuloCampo(id: CampoId): string {
  const c = CAMPO[id];
  return `${c.rotulo} (${c.unidade})`;
}

export const PERIODICIDADES: { id: Periodicidade; rotulo: string; ajuda: string }[] = [
  { id: "diaria", rotulo: "Diária", ajuda: "Ao abrir, escolhe um dia" },
  { id: "semanal", rotulo: "Semanal", ajuda: "Escolhe uma semana, de segunda a domingo" },
  { id: "mensal", rotulo: "Mensal", ajuda: "Escolhe um mês" },
  { id: "livre", rotulo: "Intervalo livre", ajuda: "Escolhe de quando até quando" },
];

export const AGRUPAMENTOS: { id: Agrupar; rotulo: string; disponivel: boolean }[] = [
  { id: "nenhum", rotulo: "Sem agrupar", disponivel: true },
  { id: "familia", rotulo: "Família de produto", disponivel: true },
  { id: "produto", rotulo: "Produto", disponivel: true },
  { id: "fornada", rotulo: "Fornada", disponivel: true },
  { id: "loja", rotulo: "Loja", disponivel: false },
];

export const PAPEIS: { id: Papel; rotulo: string }[] = [
  { id: "dono", rotulo: "Dono" },
  { id: "operador", rotulo: "Operador" },
  { id: "somente_leitura", rotulo: "Somente leitura" },
];

export type CampoDoModelo = { id: CampoId; grafico: boolean };

export type Modelo = {
  titulo: string;
  periodicidade: Periodicidade;
  campos: CampoDoModelo[];
  agrupar: Agrupar;
  grafico: TipoGrafico;
  papeis: Papel[];
};

export type ModeloSalvo = Modelo & {
  id: string;
  criado_por: string;
  criado_em: string;
  atualizado_em: string;
  /** A pessoa pode editar e apagar (hoje: só o dono). */
  editavel: boolean;
};

export type ValoresDia = Partial<Record<CampoId, string | null>>;

export type DadosModelo = {
  modelo: Modelo & { id?: string };
  de: string;
  ate: string;
  hoje: string;
  dia_aberto: boolean;
  grupos: { chave: string; nome: string; linhas: { data: string; valores: ValoresDia }[]; total: ValoresDia }[];
  total: ValoresDia;
  /** Soma de todos os grupos por dia, só dos campos marcados para o gráfico. */
  grafico: { data: string; valores: ValoresDia }[];
  avisos: string[];
};

export const MODELO_VAZIO: Modelo = {
  titulo: "",
  periodicidade: "semanal",
  campos: [
    { id: "produzido", grafico: false },
    { id: "custo_ingredientes", grafico: true },
    { id: "vendido_valor", grafico: true },
  ],
  agrupar: "nenhum",
  grafico: "barras",
  papeis: ["dono"],
};

/** O gráfico junta só campos da mesma unidade (nunca dois eixos). */
export function unidadeDoGrafico(campos: CampoDoModelo[]): "R$" | "un" | null {
  const primeiro = campos.find((c) => c.grafico);
  return primeiro ? CAMPO[primeiro.id].unidade : null;
}

export function compativel(campo: CampoId, agrupar: Agrupar): boolean {
  return CAMPO[campo].agrupa.includes(agrupar);
}

/** O que falta para salvar, em frases para a tela. Vazio = pode salvar. */
export function problemas(m: Modelo): string[] {
  const p: string[] = [];
  if (!m.titulo.trim()) p.push("Dê um título.");
  if (m.titulo.trim().length > 80) p.push("O título vai até 80 letras.");
  if (m.campos.length === 0) p.push("Marque ao menos um campo.");
  if (m.campos.length > 10) p.push("Use até 10 campos.");
  if (m.papeis.length === 0) p.push("Escolha quem vê.");
  const fora = m.campos.filter((c) => !compativel(c.id, m.agrupar));
  if (fora.length) p.push(`${fora.map((c) => rotuloCampo(c.id)).join(", ")} não se separa por ${AGRUPAMENTOS.find((a) => a.id === m.agrupar)?.rotulo.toLowerCase()}.`);
  const un = unidadeDoGrafico(m.campos);
  if (un && m.campos.some((c) => c.grafico && CAMPO[c.id].unidade !== un)) p.push("O gráfico junta só campos da mesma unidade.");
  return p;
}

export function mover<T>(lista: T[], de: number, para: number): T[] {
  if (para < 0 || para >= lista.length || de === para) return lista;
  const nova = lista.slice();
  const [item] = nova.splice(de, 1);
  nova.splice(para, 0, item);
  return nova;
}
