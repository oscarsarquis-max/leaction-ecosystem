export const RECIPES_CYCLE_NOTICE =
  'O plano muda no Recipes assim que o pagamento for confirmado. A cobrança se repete todo mês; você pode cancelar quando quiser.';

export const SUBSCRIPTION_CONFIGURATION =
  'Não foi possível iniciar a assinatura agora, por um problema do nosso lado. Nenhuma cobrança foi feita. Tente de novo mais tarde.';

export function recipesPlanTitle(planName?: string | null): string {
  const name = String(planName || '').trim();
  return name ? `Recipes · ${name}` : 'Recipes';
}
