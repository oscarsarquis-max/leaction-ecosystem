'use client';

import { Suspense } from 'react';
import { usePathname, useSearchParams } from 'next/navigation';
import { Header } from '@/components/Header';
import { parseClientId } from '@/lib/client-branding';
import { parseCheckoutOrderId } from '@/lib/hub-api';

function SiteHeaderInner() {
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const checkoutId = parseCheckoutOrderId(searchParams.get('checkout'));
  const clientId = parseClientId(searchParams.get('client'));

  // Home SaaS tem shell próprio (sidebar + action center) — sem barra global.
  if (pathname === '/') {
    return null;
  }

  // Área logada / Action-Pay / admin / CMS / curadoria — menu lateral já traz logo e nav.
  if (
    pathname.startsWith('/dashboard/admin') ||
    pathname.startsWith('/dashboard/cms') ||
    pathname.startsWith('/dashboard/identidade') ||
    pathname.startsWith('/dashboard/vault') ||
    pathname.startsWith('/dashboard/marketplace/curadoria') ||
    pathname.startsWith('/dashboard/crm')
  ) {
    return null;
  }

  // Action-Pay do cliente (sem checkout white-label) usa LoggedAreaFrame.
  if (pathname === '/dashboard' && checkoutId.length === 0 && clientId.length === 0) {
    return null;
  }

  // Checkout white-label: chrome do parceiro assume o header.
  if (pathname === '/dashboard' && (checkoutId.length > 0 || clientId.length > 0)) {
    return null;
  }

  if (pathname.startsWith('/checkout/')) {
    return null;
  }

  if (pathname === '/ecossistema' || pathname.startsWith('/ecossistema/')) {
    return null;
  }

  if (pathname === '/comeco' || pathname.startsWith('/comeco/')) {
    return null;
  }

  // Página de bio do Instagram: página própria, sem a barra do Hub.
  if (pathname.startsWith('/bio/')) {
    return null;
  }

  // Login único do Hub e convite: tela própria, sem a barra do Hub.
  if (pathname.startsWith('/entrar/')) {
    return null;
  }

  if (pathname === '/panne' || pathname.startsWith('/panne/')) {
    return null;
  }

  if (pathname === '/loja' || pathname.startsWith('/loja/')) {
    return null;
  }

  return <Header />;
}

/** Oculta o header padrão do ActionHub durante checkout white-label do parceiro. */
export function SiteHeader() {
  return (
    <Suspense fallback={null}>
      <SiteHeaderInner />
    </Suspense>
  );
}
