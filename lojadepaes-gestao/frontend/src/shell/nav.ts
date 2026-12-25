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
  const novo = FICHA05_ITENS.find((i) => i.id === id);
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

/** Telas do FICHA-05 que continuam abrindo pelo endereço (fora do menu). */
const FICHA05_ITENS = [
  { id: "itens", label: "Itens" },
  { id: "unidades", label: "Unidades e conversões" },
  { id: "clientes", label: "Clientes" },
  { id: "fornecedores", label: "Fornecedores" },
];

export const PERGUNTAS: Record<string, string> = Object.fromEntries(ETAPAS_BASE.map((e) => [e.id, e.pergunta]));

/**
 * RECIPO-12 — menu novo (chave "menu_novo"): Hoje e 6 grupos, na ordem pedida
 * (Cadastro, Produtos, Operação, Custos e preços, Administrativo, Relatórios). A ajuda é o Gigio, fora do menu.
 * Grupo com `href` e sem itens é um link só (Produtos, Relatórios). `ponto` liga a bolinha da etapa com o mesmo id.
 * As telas antigas continuam nos mesmos endereços; o menu só muda onde elas aparecem.
 */
export type ItemMenu = GestaoItem & { dica?: string; ponto?: string };
export type GrupoMenu = { id: string; nome: string; icone: string; href?: string; pontos?: string[]; itens: ItemMenu[] };

export const MENU_NOVO: GrupoMenu[] = [
  { id: "hoje", nome: "Hoje", icone: "M3 11l9-7 9 7v9a1 1 0 0 1-1 1h-5v-6H9v6H4a1 1 0 0 1-1-1z", href: "/", itens: [] },
  {
    id: "cadastro",
    nome: "Cadastro",
    icone: "M16 20v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2M9 10a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM22 20v-2a4 4 0 0 0-3-3.9M16 2.1a4 4 0 0 1 0 7.8",
    itens: [{ id: "parceiros", label: "Clientes e fornecedores", href: "/parceiros", dica: "quem compra e quem vende" }],
  },
  {
    id: "produtos",
    nome: "Produtos",
    icone: "M4 7l8-4 8 4-8 4zM4 7v10l8 4 8-4V7M12 11v10",
    href: "/produtos",
    pontos: ["produtos", "receitas"],
    itens: [],
  },
  {
    id: "operacao",
    nome: "Operação",
    icone: "M4 20V9l5 3V9l5 3V5l6 3v12zM8 16h1M12 16h1M16 16h1",
    itens: [
      { id: "producao", label: "Produção", href: "/producao", dica: "ordens, turnos e comanda", ponto: "producao" },
      { id: "estoque", label: "Estoque", href: "/ingredientes", dica: "saldo, lotes, validade e entradas", ponto: "ingredientes" },
      { id: "vendas", label: "Vendas do dia", href: "/vendas", dica: "o que saiu no fechamento" },
    ],
  },
  {
    id: "financeiro",
    nome: "Custos e preços",
    icone: "M12 2v20M17 6H9.5a3.5 3.5 0 0 0 0 7h5a3.5 3.5 0 0 1 0 7H6",
    itens: [
      { id: "margens", label: "Custos e margens", href: "/financeiro/margens", dica: "resultado de cada produto", permissao: "ver_estoque" },
      { id: "regras", label: "Custos fixos e regras", href: "/financeiro/regras", dica: "aluguel, salários, markup", permissao: "ver_estoque" },
    ],
  },
  {
    id: "admin",
    nome: "Administrativo",
    icone: "M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM4 12h2M18 12h2M12 4v2M12 18v2M6.3 6.3l1.4 1.4M16.3 16.3l1.4 1.4M6.3 17.7l1.4-1.4M16.3 7.7l1.4-1.4",
    itens: [
      { id: "usuarios", label: "Usuários", href: "/gestao/usuarios", dica: "equipe e papéis", permissao: "gerenciar_usuarios" },
      { id: "locais", label: "Locais", href: "/gestao/locais", dica: "despensa, câmara, freezer" },
      { id: "padroes", label: "Padrões da casa", href: "/gestao/padroes", dica: "perdas e turnos" },
      { id: "plano", label: "Plano", href: "/gestao/plano", dica: "assinatura e dados", permissao: "gerenciar_usuarios" },
    ],
  },
  { id: "relatorios", nome: "Relatórios", icone: "M4 20V10M10 20V4M16 20v-7M22 20H2", href: "/relatorios", itens: [] },
];

/** Em que item do menu novo a tela está (o grupo sem itens usa o próprio id). */
export function activeMenuNovo(path: string): string {
  if (path === "/parceiros" || path === "/clientes" || path === "/fornecedores") return "parceiros";
  if (
    path.startsWith("/produtos") ||
    path.startsWith("/receitas") ||
    path === "/ficha" ||
    path.startsWith("/ficha/") ||
    path === "/itens" ||
    path === "/unidades"
  )
    return "produtos";
  if (path.startsWith("/producao")) return "producao";
  if (path.startsWith("/ingredientes") || path.startsWith("/entradas")) return "estoque";
  if (path === "/vendas") return "vendas";
  if (path === "/financeiro/margens" || path.startsWith("/gestao/custos")) return "margens";
  if (path === "/financeiro/regras") return "regras";
  if (path.startsWith("/gestao/usuarios")) return "usuarios";
  if (path.startsWith("/gestao/locais")) return "locais";
  if (path.startsWith("/gestao/padroes")) return "padroes";
  if (path.startsWith("/gestao/plano")) return "plano";
  if (path === "/relatorios" || path.startsWith("/relatorios/")) return "relatorios";
  return "hoje";
}

/** Trilha da barra de cima no menu novo. */
export function trailMenuNovo(path: string): { group: string | null; page: string; secao: string } {
  const id = activeMenuNovo(path);
  const grupo = MENU_NOVO.find((g) => g.id === id || g.itens.some((i) => i.id === id));
  const item = grupo?.itens.find((i) => i.id === id);
  const secao = item ? item.label : (grupo?.nome ?? "Hoje");
  if (/^\/produtos\/[^/]+$/.test(path) || path.startsWith("/receitas/") || path.startsWith("/ficha/")) return { group: "Produtos", page: "Produto", secao: "Produtos" };
  if (path.startsWith("/entradas/nova") || path.startsWith("/entradas/sem-nota")) return { group: "Estoque", page: "Nova entrada", secao };
  if (path === "/entradas") return { group: "Estoque", page: "Entradas", secao };
  if (path.startsWith("/producao/dia")) return { group: "Produção", page: "Dia", secao };
  if (path.startsWith("/producao/programacoes")) return { group: "Produção", page: "Programações", secao };
  if (path === "/relatorios/resumo") return { group: "Relatórios", page: "Resumo do dia", secao };
  if (path === "/relatorios/novo") return { group: "Relatórios", page: "Novo relatório", secao };
  if (path.startsWith("/relatorios/")) return { group: "Relatórios", page: path.endsWith("/editar") ? "Editar relatório" : "Relatório", secao };
  return { group: null, page: secao, secao };
}
