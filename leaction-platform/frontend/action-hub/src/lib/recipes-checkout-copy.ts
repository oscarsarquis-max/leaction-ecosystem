/** Aviso da assinatura recorrente, com o nome do app (Recipes ou Recipo). */
export function cycleNotice(appName: string): string {
  return `O plano muda no ${appName} assim que o pagamento for confirmado. A cobrança se repete todo mês; você pode cancelar quando quiser.`;
}

export const RECIPES_CYCLE_NOTICE = cycleNotice('Recipes');

export const RECIPES_MONTH_NOTICE =
  'Este pagamento cobre um mês. Ele não se repete; para continuar, pague outro mês.';

export const SUBSCRIPTION_CONFIGURATION =
  'Não foi possível iniciar a assinatura agora, por um problema do nosso lado. Nenhuma cobrança foi feita. Tente de novo mais tarde.';

export function recipesPlanTitle(planName?: string | null): string {
  const name = String(planName || '').trim();
  return name ? `Assinar o plano ${name}` : 'Assinar o plano';
}

/** A assinatura é só cartão: a frase de Pix do pagamento avulso não entra aqui. */
export function subscriptionCardMessage(message: string): string {
  return String(message || '')
    .replace(/\s*ou pague com Pix\.?/gi, '')
    .replace(/\s{2,}/g, ' ')
    .trim();
}
