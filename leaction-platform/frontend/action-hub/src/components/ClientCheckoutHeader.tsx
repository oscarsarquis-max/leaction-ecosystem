'use client';

import Image from 'next/image';
import { useSearchParams } from 'next/navigation';
import type { ClientBrandTheme } from '@/lib/client-branding';
import { BackToHubHome } from '@/components/BackToHubHome';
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
  if (brand.id === 'recipes') {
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

/**
 * Cabeçalho de checkout — padrão ActionHub (logo inline, sem suspensão).
 * White-label só nos textos/cores do parceiro.
 */
export function ClientCheckoutHeader({ brand, title, subtitle }: ClientCheckoutHeaderProps) {
  return (
    <header
      className="fixed left-0 top-0 z-[60] h-[60px] w-full border-b border-stone-200/80 bg-white/95 shadow-sm backdrop-blur-md"
    >
      <div className="mx-auto flex h-[60px] w-full max-w-6xl items-center justify-between gap-4 px-4 md:px-5">
        <div className="flex min-w-0 items-center gap-3">
          <CheckoutBrandLogo brand={brand} />
          <div className="min-w-0">
            <p
              className="truncate text-[11px] font-semibold uppercase tracking-[0.14em] text-stone-400"
            >
              {`Pagamento seguro · ${brand.displayName}`}
            </p>
            <h1
              className={
                brand.id === 'lojadepaes'
                  ? 'truncate text-base font-bold tracking-tight md:text-lg'
                  : 'truncate text-base font-bold tracking-tight text-emerald-950 md:text-lg'
              }
              style={brand.id === 'lojadepaes' ? { color: brand.colors.textOnHeader } : undefined}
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
          ) : (
            <BackToHubHome variant="chip" label="Início" />
          )}
          <span
            className="hidden rounded-full px-3 py-1 text-xs font-semibold sm:inline-flex"
            style={{
              backgroundColor: brand.colors.accentMuted || '#fff7ed',
              color: brand.colors.accent || '#c2410c',
            }}
          >
            {brand.displayName}
          </span>
        </div>
      </div>
    </header>
  );
}
