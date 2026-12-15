'use client';

import { RecipesFamilyCheckout } from '@/components/RecipesFamilyCheckout';

/** A vitrine do Recipes só aceita volta para o Gestão. */
export default function CheckoutRecipesPage() {
  return (
    <RecipesFamilyCheckout
      appId="recipes"
      allowedReturnOrigin="https://gestao.lojadepaes.com.br"
      titulo="Planos para a sua padaria"
      texto="Receitas, custos e produção sob controle. Escolha o plano que combina com o tamanho da sua padaria. Na próxima tela você conclui o pagamento com segurança."
    />
  );
}
