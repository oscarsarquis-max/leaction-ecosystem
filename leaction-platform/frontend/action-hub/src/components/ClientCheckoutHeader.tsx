'use client';

import Image from 'next/image';
import { useSearchParams } from 'next/navigation';
import { isRecipesFamily, type ClientBrandTheme } from '@/lib/client-branding';
import { BackToHubHome } from '@/components/BackToHubHome';
import { buildClientReturnUrl } from '@/lib/hub-api';
import { lojaReturnHref } from '@/lib/loja-return';

type ClientCheckoutHeaderProps = {
  brand: ClientBrandTheme;
  title?: string;
  subtitle?: string;
};

const LOJA_CHIP_CLASS =
  'rounded-full border border-stone-200 bg-white px-3 py-1.5 text-xs font-semibold text-stone-700 transition hover:border-stone-300';

function CheckoutBrandLogo({ brand }: { brand: ClientBrandTheme }) {
  if (brand.id === 'lojadepaes') {
    const logoSrc = typeof brand.logo === 'string' ? brand.logo : brand.logo.src;
    return (
      <span
        className="relative block h-10 w-[128px] shrink-0 overflow-hidden"
        aria-hidden="false"
      >
        <img
          src={logoSrc}
          alt={brand.logoAlt}
          width={232}
          height={232}
          className="absolute max-w-none"
          style={{ left: -58, top: -87 }}
        />
      </span>
    );
  }
  if (isRecipesFamily(brand.id)) {
    const logoSrc = typeof brand.logo === 'string' ? brand.logo : brand.logo.src;
    return (
      <img
        src={logoSrc}
        alt={brand.logoAlt}
        className="h-10 w-auto max-w-[220px] shrink-0 bg-white object-contain"
      />
    );
  }
  return (
    <Image
      src={brand.logo}
      alt={brand.logoAlt}
      width={40}
      height={40}
      priority
      className="h-10 w-10 shrink-0 rounded-xl bg-white object-cover shadow-sm ring-1 ring-stone-200/80"
    />
  );
}

function LojaReturnChip() {
  const searchParams = useSearchParams();
  const href = lojaReturnHref(searchParams.get('return_origin'), searchParams.get('return_to'));
  return (
    <a href={href} className={LOJA_CHIP_CLASS}>
      Voltar à Loja de Pães
    </a>
  );
}

/** Sem return_origin na URL, cada app volta ao seu endereço. */
const RECIPES_FAMILY_HOME: Record<string, string> = {
  recipes: 'https://gestao.lojadepaes.com.br',
  recipo: 'https://recipo.com.br',
};

function RecipesReturnLink({ brand }: { brand: ClientBrandTheme }) {
  const searchParams = useSearchParams();
  const origin = searchParams.get('return_origin');
  const path = searchParams.get('return_to') || '/gestao/plano?pago=1';
  const href = origin
    ? buildClientReturnUrl(origin, path)
    : `${RECIPES_FAMILY_HOME[brand.id] || RECIPES_FAMILY_HOME.recipes}${path.startsWith('/') ? path : '/gestao/plano?pago=1'}`;
  return (
    <a
      href={href}
      className="rounded-full border px-3 py-1.5 text-xs font-semibold transition"
      style={{
        borderColor: brand.colors.cardBorder,
        color: brand.colors.textOnHeader,
        backgroundColor: brand.colors.headerBg,
      }}
    >
      Voltar ao {brand.displayName}
    </a>
  );
}

/**
 * Cabeçalho de checkout — padrão ActionHub (logo inline, sem suspensão).
 * White-label só nos textos/cores do parceiro.
 */
export function ClientCheckoutHeader({ brand, title, subtitle }: ClientCheckoutHeaderProps) {
  const recipes = isRecipesFamily(brand.id);
  return (
    <header
      className={
        recipes
          ? 'fixed left-0 top-0 z-[60] min-h-[60px] w-full border-b bg-white shadow-sm'
          : 'fixed left-0 top-0 z-[60] h-[60px] w-full border-b border-stone-200/80 bg-white/95 shadow-sm backdrop-blur-md'
      }
      style={
        recipes
          ? {
              backgroundColor: brand.colors.headerBg,
              borderColor: brand.colors.cardBorder,
            }
          : undefined
      }
    >
      <div
        className={
          recipes
            ? 'mx-auto flex min-h-[60px] w-full max-w-6xl items-center justify-between gap-3 px-4 py-2 md:px-5'
            : 'mx-auto flex h-[60px] w-full max-w-6xl items-center justify-between gap-4 px-4 md:px-5'
        }
      >
        <div className="flex min-w-0 items-center gap-3">
          <CheckoutBrandLogo brand={brand} />
          <div className="min-w-0">
            <p
              className="truncate text-[11px] font-semibold uppercase tracking-[0.14em] text-stone-400"
              style={recipes ? { color: brand.colors.textMutedOnHeader } : undefined}
            >
              {`Pagamento seguro · ${brand.displayName}`}
            </p>
            <h1
              className={
                recipes
                  ? 'text-base font-bold leading-tight tracking-tight md:text-lg'
                  : brand.id === 'lojadepaes'
                    ? 'truncate text-base font-bold tracking-tight md:text-lg'
                    : 'truncate text-base font-bold tracking-tight text-emerald-950 md:text-lg'
              }
              style={
                brand.id === 'lojadepaes' || recipes
                  ? { color: brand.colors.textOnHeader }
                  : undefined
              }
            >
              {title || brand.checkoutTitle}
            </h1>
            {(subtitle || brand.productLabel) && (
              <p className="hidden truncate text-xs text-stone-500 sm:block">
                {subtitle || brand.productLabel}
              </p>
            )}
          </div>
        </div>
        <div className="flex shrink-0 items-center gap-2">
          {brand.id === 'inove4us' ? (
            <a
              href={process.env.NEXT_PUBLIC_INOVE4US_URL || 'https://inove4us.com.br'}
              className={LOJA_CHIP_CLASS}
            >
              Voltar ao inove4us
            </a>
          ) : brand.id === 'lojadepaes' ? (
            <LojaReturnChip />
          ) : recipes ? (
            <RecipesReturnLink brand={brand} />
          ) : (
            <BackToHubHome variant="chip" label="Início" />
          )}
          <span
            className="hidden rounded-full px-3 py-1 text-xs font-semibold sm:inline-flex"
            style={{
              backgroundColor: brand.colors.accentMuted || '#fff7ed',
              color: recipes ? brand.colors.infoText : brand.colors.accent || '#c2410c',
            }}
          >
            {brand.displayName}
          </span>
        </div>
      </div>
    </header>
  );
}
