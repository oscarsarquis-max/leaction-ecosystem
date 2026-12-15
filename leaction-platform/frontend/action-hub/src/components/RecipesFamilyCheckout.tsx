'use client';

import { Suspense, useCallback, useEffect, useMemo, useState } from 'react';
import { useSearchParams } from 'next/navigation';
import axios from 'axios';
import { AlertCircle, Loader2 } from 'lucide-react';
import { CatalogPricingCards } from '@/components/CatalogPricingCards';
import { CheckoutChrome } from '@/components/CheckoutChrome';
import { CheckoutPayerEmailField } from '@/components/CheckoutPayerEmailField';
import { resolveClientBrand } from '@/lib/client-branding';
import {
  fetchCatalogPlans,
  startCatalogCheckout,
  type CatalogPlanPublic,
} from '@/lib/catalog-api';
import { parseReturnOrigin, parseReturnTo } from '@/lib/hub-api';

const DEFAULT_RETURN_TO = '/gestao/plano?pago=1';

export type RecipesFamilyCheckoutProps = {
  /** App do Hub: `recipes` (Gestão da Loja) ou `recipo` (produto). */
  appId: 'recipes' | 'recipo';
  /** A vitrine só aceita volta para o endereço do próprio app. */
  allowedReturnOrigin: string;
  titulo: string;
  texto: string;
};

function Conteudo({ appId: APP_ID, allowedReturnOrigin: ALLOWED_RETURN_ORIGIN, titulo, texto }: RecipesFamilyCheckoutProps) {
  const BRAND = useMemo(() => resolveClientBrand(APP_ID)!, [APP_ID]);
  const searchParams = useSearchParams();

  const emailFromUrl = useMemo(() => (searchParams.get('email') || '').trim(), [searchParams]);
  const preselectedSku = useMemo(() => (searchParams.get('sku') || '').trim(), [searchParams]);
  const returnOrigin = useMemo(() => {
    const parsed = parseReturnOrigin(searchParams.get('return_origin'));
    return parsed === ALLOWED_RETURN_ORIGIN ? parsed : '';
  }, [searchParams, ALLOWED_RETURN_ORIGIN]);
  const returnTo = useMemo(() => parseReturnTo(searchParams.get('return_to')), [searchParams]);

  const [payerEmail, setPayerEmail] = useState(emailFromUrl);
  const [plans, setPlans] = useState<CatalogPlanPublic[]>([]);
  const [loadingPlans, setLoadingPlans] = useState(true);
  const [loadError, setLoadError] = useState('');
  const [selectedSku, setSelectedSku] = useState<string | null>(null);
  const [processingSku, setProcessingSku] = useState<string | null>(null);
  const [checkoutError, setCheckoutError] = useState('');

  // Pedidos com ?checkout= vão ao dashboard (Brick)
  useEffect(() => {
    const checkoutId = (searchParams.get('checkout') || '').trim();
    if (!checkoutId) return;
    const params = new URLSearchParams(searchParams.toString());
    params.set('client', APP_ID);
    window.location.replace(`/dashboard?${params.toString()}`);
  }, [searchParams, APP_ID]);

  useEffect(() => {
    if (emailFromUrl) setPayerEmail(emailFromUrl);
  }, [emailFromUrl]);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      setLoadingPlans(true);
      setLoadError('');
      try {
        const items = await fetchCatalogPlans(APP_ID);
        if (cancelled) return;
        if (!items.length) {
          setLoadError(
            'Não há planos disponíveis no momento. Tente novamente em alguns minutos ou fale com o suporte.'
          );
        }
        setPlans(items);
        if (preselectedSku) {
          const match = items.find((p) => p.sku === preselectedSku);
          if (match) setSelectedSku(match.sku);
        }
      } catch (err) {
        if (!cancelled) {
          setLoadError(
            'Não foi possível carregar os planos agora. Verifique sua conexão e tente novamente.'
          );
        }
      } finally {
        if (!cancelled) setLoadingPlans(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [preselectedSku, APP_ID]);

  const iniciarPagamento = useCallback(
    async (plan: CatalogPlanPublic) => {
      const email = payerEmail.trim().toLowerCase();
      if (!email.includes('@')) {
        setCheckoutError('Informe um e-mail válido antes de continuar.');
        return;
      }

      setProcessingSku(plan.sku);
      setCheckoutError('');
      setSelectedSku(plan.sku);

      try {
        const checkoutUrl = await startCatalogCheckout({
          app_id: APP_ID,
          sku: plan.sku,
          subject_id: email,
          return_origin: returnOrigin || undefined,
          return_to: returnTo || DEFAULT_RETURN_TO,
        });
        window.location.assign(checkoutUrl);
      } catch (err) {
        console.error(`[checkout/${APP_ID}]`, err);
        const msg =
          axios.isAxiosError(err) && err.response?.data?.error
            ? String(err.response.data.error)
            : 'Não foi possível iniciar o pagamento.';
        setCheckoutError(msg);
        setProcessingSku(null);
      }
    },
    [payerEmail, returnOrigin, returnTo, APP_ID]
  );

  return (
    <CheckoutChrome brand={BRAND} subtitle="Escolha o plano e continue para o pagamento">
      <main className="mx-auto max-w-6xl px-4 py-6 pb-16 md:px-6 md:py-10">
        <div className="mb-10 text-center md:text-left">
          <h2 className="text-3xl font-extrabold tracking-tight text-slate-900 md:text-4xl">
            {titulo}
          </h2>
          <p className="mt-3 max-w-2xl text-slate-600">{texto}</p>
        </div>

        <CheckoutPayerEmailField
          value={payerEmail}
          onChange={setPayerEmail}
          disabled={!!processingSku}
        />

        {loadingPlans ? (
          <div className="flex items-center justify-center gap-3 py-20 text-slate-600">
            <Loader2 className="size-6 animate-spin" aria-hidden />
            Carregando planos…
          </div>
        ) : loadError ? (
          <div
            className="flex items-start gap-3 rounded-xl border border-red-200 bg-red-50 p-4 text-red-800"
            role="alert"
          >
            <AlertCircle className="mt-0.5 size-5 shrink-0" aria-hidden />
            <p>{loadError}</p>
          </div>
        ) : (
          <CatalogPricingCards
            plans={plans}
            brand={BRAND}
            selectedSku={selectedSku}
            loadingSku={processingSku}
            onSelect={(plan) => void iniciarPagamento(plan)}
          />
        )}

        {checkoutError ? (
          <p className="mt-6 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">
            {checkoutError}
          </p>
        ) : null}
      </main>
    </CheckoutChrome>
  );
}

/** Vitrine de planos do Recipes e do Recipo: mesma tela, marca e catálogo de cada app. */
export function RecipesFamilyCheckout(props: RecipesFamilyCheckoutProps) {
  return (
    <Suspense
      fallback={
        <div className="flex min-h-screen items-center justify-center bg-slate-100 text-slate-600">
          <Loader2 className="size-8 animate-spin" aria-hidden />
        </div>
      }
    >
      <Conteudo {...props} />
    </Suspense>
  );
}
