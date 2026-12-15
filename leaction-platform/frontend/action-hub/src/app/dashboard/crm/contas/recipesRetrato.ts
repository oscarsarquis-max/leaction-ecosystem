/** SPG2 — padarias do Recipes na tela Contas do Sponge. */

export type RecipesRetrato = {
  plano: string | null;
  plano_pago: boolean;
  receitas_ativas: number | null;
  limite_receitas: number | null;
  usuarios: number | null;
  limite_usuarios: number | null;
  data_ref: string | null;
};

const NOMES_SISTEMA: Record<string, string> = {
  inove4us: 'Inove',
  'inove4us-school': 'School',
  recipes: 'Recipes',
  recipo: 'Recipo',
  lojadepaes: 'Loja de Pães',
  lepain: 'LePain',
  centraldopadeiro: 'Central do Padeiro',
  paneldx: 'PanelDX',
};

export function nomeSistema(slug: string): string {
  return NOMES_SISTEMA[slug] || slug;
}

export const NOMES_PLANO_RECIPES: Record<string, string> = {
  gratuito: 'Gratuito',
  individual: 'Individual',
  site: 'Site',
  rede: 'Rede',
};

/** "12/20 receitas"; sem limite (Rede) mostra só o total. */
export function usoReceitas(r: RecipesRetrato): string | null {
  if (r.receitas_ativas == null) return null;
  if (r.limite_receitas == null || r.limite_receitas <= 0) return `${r.receitas_ativas} receitas`;
  return `${r.receitas_ativas}/${r.limite_receitas} receitas`;
}

/** Perto do limite = 80% ou mais das receitas do plano: hora de oferecer o plano acima. */
export function pertoDoLimite(r: RecipesRetrato | null | undefined): boolean {
  if (!r || r.receitas_ativas == null || !r.limite_receitas || r.limite_receitas <= 0) return false;
  return r.receitas_ativas / r.limite_receitas >= 0.8;
}
