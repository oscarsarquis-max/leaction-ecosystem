import type { Etapa } from "../lib/api";

// O fluxo da padaria: 5 etapas, cada uma responde uma pergunta.
// O estado (ponto e frase) vem do servidor (GET /fluxo); isto é só o que vale antes dele chegar.
export const ETAPAS_BASE: Etapa[] = [
  { id: "entradas", nome: "Entradas", pergunta: "O que chegou?", estado: null, frase: "", href: "/entradas" },
  { id: "ingredientes", nome: "Ingredientes", pergunta: "O que eu tenho?", estado: null, frase: "", href: "/ingredientes" },
  { id: "produtos", nome: "Produtos", pergunta: "O que eu vendo?", estado: null, frase: "", href: "/produtos" },
  { id: "receitas", nome: "Receitas", pergunta: "Como eu faço?", estado: null, frase: "", href: "/receitas" },
  { id: "producao", nome: "Produção", pergunta: "O que faço hoje?", estado: null, frase: "", href: "/producao" },
];

export type GestaoItem = { id: string; label: string; href?: string; permissao?: string; /** só aparece com esta função ligada */ funcao?: string };

export const GESTAO_ITENS: GestaoItem[] = [
  { id: "ficha", label: "Ficha técnica", href: "/ficha", funcao: "ficha_tecnica" },
  { id: "relatorios", label: "Relatórios", href: "/relatorios" },
  { id: "custos", label: "Custos", href: "/gestao/custos" },
  { id: "padroes", label: "Padrões", href: "/gestao/padroes" },
  { id: "locais", label: "Locais", href: "/gestao/locais" },
  { id: "usuarios", label: "Usuários", href: "/gestao/usuarios", permissao: "gerenciar_usuarios" },
  { id: "plano", label: "Plano", href: "/gestao/plano", permissao: "gerenciar_usuarios" },
];

export function activeNavId(path: string): string {
  if (path.startsWith("/entradas")) return "entradas";
  if (path.startsWith("/ingredientes")) return "ingredientes";
  if (path.startsWith("/produtos")) return "produtos";
  if (path.startsWith("/receitas")) return "receitas";
  if (path.startsWith("/producao")) return "producao";
  if (path === "/ficha" || path.startsWith("/ficha/")) return "ficha";
  if (path === "/itens") return "itens";
  if (path === "/unidades") return "unidades";
  if (path === "/clientes") return "clientes";
  if (path === "/fornecedores") return "fornecedores";
  if (path === "/relatorios" || path.startsWith("/relatorios/")) return "relatorios";
  if (path.startsWith("/gestao/custos")) return "custos";
  if (path.startsWith("/gestao/padroes")) return "padroes";
  if (path.startsWith("/gestao/locais")) return "locais";
  if (path.startsWith("/gestao/usuarios")) return "usuarios";
  if (path.startsWith("/gestao/plano")) return "plano";
  return "hoje";
}

/**
 * O que a barra de cima mostra.
 * - `secao`: o item do menu em que a pessoa está (o celular mostra este nome).
 * - `page`: o título da tela.
 * - `group`: só existe em telas de segundo nível (ex.: "Entradas / Entrada sem nota").
 *   Tela de primeiro nível mostra só o título, sem trilha.
 */
export function trailFor(path: string): { group: string | null; page: string; secao: string } {
  const id = activeNavId(path);
  const etapa = ETAPAS_BASE.find((e) => e.id === id);
  const gestao = GESTAO_ITENS.find((g) => g.id === id);
  const novo = MENU_NOVO.flatMap((g) => g.itens).find((i) => i.id === id);
  const secao = etapa ? etapa.nome : gestao ? gestao.label : novo ? novo.label : "Hoje";
  if (path.startsWith("/entradas/nova") || path.startsWith("/entradas/sem-nota")) return { group: "Entradas", page: "Nova entrada", secao };
  if (path.startsWith("/receitas/")) return { group: "Receitas", page: "Receita", secao: "Receitas" };
  if (path.startsWith("/ficha/")) return { group: "Ficha técnica", page: "Ficha", secao: "Ficha técnica" };
  if (path.startsWith("/producao/dia")) return { group: "Produção", page: "Dia", secao: "Produção" };
  if (path === "/relatorios/resumo") return { group: "Relatórios", page: "Resumo do dia", secao: "Relatórios" };
  if (path === "/relatorios/novo") return { group: "Relatórios", page: "Novo relatório", secao: "Relatórios" };
  if (path.startsWith("/relatorios/")) return { group: "Relatórios", page: path.endsWith("/editar") ? "Editar relatório" : "Relatório", secao: "Relatórios" };
  if (path.startsWith("/producao/programacoes")) return { group: "Produção", page: "Programações", secao: "Produção" };
  return { group: null, page: secao, secao };
}

export const PERGUNTAS: Record<string, string> = Object.fromEntries(ETAPAS_BASE.map((e) => [e.id, e.pergunta]));

/**
 * FICHA-05 — menu novo (chave "menu_novo"): a ordem do trabalho. As telas de hoje continuam nos mesmos endereços;
 * o menu só muda onde elas aparecem. `ponto` liga a bolinha da etapa de hoje com o mesmo id.
 */
export type GrupoMenu = { nome: string | null; itens: (GestaoItem & { ponto?: string; novo?: boolean })[] };

export const MENU_NOVO: GrupoMenu[] = [
  { nome: null, itens: [{ id: "hoje", label: "Hoje", href: "/" }] },
  {
    nome: "Cadastros",
    itens: [
      { id: "clientes", label: "Clientes", href: "/clientes", novo: true },
      { id: "fornecedores", label: "Fornecedores", href: "/fornecedores", novo: true },
      { id: "itens", label: "Itens", href: "/itens", novo: true },
      { id: "unidades", label: "Unidades e conversões", href: "/unidades", novo: true },
    ],
  },
  {
    nome: "Ficha técnica",
    itens: [
      { id: "ficha", label: "Fichas", href: "/ficha", funcao: "ficha_tecnica" },
      { id: "receitas", label: "Receitas", href: "/receitas", ponto: "receitas" },
    ],
  },
  {
    nome: "Operação",
    itens: [
      { id: "entradas", label: "Entradas", href: "/entradas", ponto: "entradas" },
      { id: "ingredientes", label: "Estoque", href: "/ingredientes", ponto: "ingredientes" },
      { id: "producao", label: "Produção", href: "/producao", ponto: "producao" },
      { id: "locais", label: "Locais", href: "/gestao/locais" },
    ],
  },
  {
    nome: "Gestão",
    itens: [
      { id: "relatorios", label: "Relatórios", href: "/relatorios", novo: true },
      { id: "produtos", label: "Produtos", href: "/produtos", ponto: "produtos" },
      { id: "custos", label: "Custos e preço", href: "/gestao/custos" },
      { id: "padroes", label: "Padrões", href: "/gestao/padroes" },
      { id: "usuarios", label: "Usuários", href: "/gestao/usuarios", permissao: "gerenciar_usuarios" },
      { id: "plano", label: "Plano", href: "/gestao/plano", permissao: "gerenciar_usuarios" },
    ],
  },
];
