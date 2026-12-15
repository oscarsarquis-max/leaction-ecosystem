'use client';

import { RecipesFamilyCheckout } from '@/components/RecipesFamilyCheckout';

/** A vitrine do Recipo só aceita volta para recipo.com.br. */
export default function CheckoutRecipoPage() {
  return (
    <RecipesFamilyCheckout
      appId="recipo"
      allowedReturnOrigin="https://recipo.com.br"
      titulo="Planos do Recipo"
      texto="Fichas técnicas, custos, estoque e produção sob controle. Escolha o plano que combina com o tamanho da sua cozinha. Na próxima tela você conclui o pagamento com segurança."
    />
  );
}
