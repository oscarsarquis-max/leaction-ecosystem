import { NextRequest, NextResponse } from 'next/server';

import { hubGatewayInternalUrl } from '@/lib/hub-gateway-internal';

const GK_BYPASS_COOKIE = 'ah_gk_bypass';

const EXEMPT_EXACT = new Set([
  '/manutencao',
  '/api/health',
  // Monitor do Hub (start-hub /dashboard/monitor) — mesmo com site trancado
  '/api/sys/status',
  '/favicon.ico',
]);

const EXEMPT_PREFIXES = [
  '/_next/',
  '/gatekeeper/',
  '/dashboard',
  '/hub-api/webhooks/',
  '/hub-api/gatekeeper/',
  '/webhooks/',
  // Checkout satélite (inove4us → vitrine/Brick) mesmo com site em manutenção
  '/checkout/',
  '/hub-api/v1/catalog/',
  '/hub-api/v1/checkout/',
  '/hub-api/config/payments',
  '/hub-api/payments/',
  '/hub-api/orders/',
  // Action-Sponge: sensores S2S (inove4us/PanelDX) mesmo com site em manutenção
  '/hub-api/api/crm/tracking/',
  // Headless CMS: leitura pública para satélites (S2S / home)
  '/hub-api/api/cms/posts',
  '/hub-api/api/cms/assistente-chat',
  // Micro-CMS site (estrutura PanelDX migrada)
  '/hub-api/api/public/cms',
  // Marketplace (vitrine, offers, proxy de imagem CDN)
  '/marketplace-api/',
  '/marketplace/',
  // Micro-CMS imagens (rewrite → gateway); satélites e preview do admin
  '/images/',
  // Página de bio pública do Instagram (Action-Sponge)
  '/bio/',
  // Login único do Hub (OpenID Connect) e convite para definir senha
  '/entrar/',
  '/hub-api/oidc/',
  '/hub-api/conta/',
];

function isExempt(pathname: string, searchParams: URLSearchParams): boolean {
  if (EXEMPT_EXACT.has(pathname)) return true;
  if (pathname === '/checkout' || pathname.startsWith('/checkout/')) return true;
  if (pathname === '/ecossistema' || pathname.startsWith('/ecossistema/')) return true;
  if (pathname === '/comeco' || pathname.startsWith('/comeco/')) return true;
  if (pathname === '/panne' || pathname.startsWith('/panne/')) return true;
  if (pathname === '/loja' || pathname.startsWith('/loja/')) return true;
  // Brick white-label: /dashboard?checkout=<orderId>
  if (pathname === '/dashboard' && searchParams.has('checkout')) return true;
  return EXEMPT_PREFIXES.some((p) => pathname === p.slice(0, -1) || pathname.startsWith(p));
}

async function isLocked(req: NextRequest): Promise<boolean> {
  const internal = hubGatewayInternalUrl();
  try {
    const res = await fetch(`${internal}/gatekeeper/status`, {
      headers: { Accept: 'application/json' },
      cache: 'no-store',
    });
    if (!res.ok) {
      return process.env.NODE_ENV === 'production';
    }
    const data = (await res.json()) as { locked?: boolean };
    return !!data.locked;
  } catch {
    // Em produção, falha de status = fail-closed (manutenção)
    return process.env.NODE_ENV === 'production';
  }
}

export async function middleware(req: NextRequest) {
  const { pathname, searchParams } = req.nextUrl;
  if (isExempt(pathname, searchParams)) return NextResponse.next();

  // Assets estáticos comuns
  if (/\.(png|jpg|jpeg|gif|svg|ico|webp|css|js|woff2?)$/i.test(pathname)) {
    return NextResponse.next();
  }

  const locked = await isLocked(req);
  if (!locked) return NextResponse.next();

  const bypass = req.cookies.get(GK_BYPASS_COOKIE)?.value;
  // Cookie válido é qualquer valor não-vazio setado pela rota /gatekeeper/bypass
  // (hash do master key). Sem comparação aqui no edge para não exigir crypto.
  if (bypass && bypass.length >= 16) {
    return NextResponse.next();
  }

  if (pathname.startsWith('/hub-api/') || pathname.startsWith('/api/')) {
    return NextResponse.json(
      { error: 'Sistema em preparação para lançamento.', maintenance: true },
      { status: 503 }
    );
  }

  const url = req.nextUrl.clone();
  url.pathname = '/manutencao';
  url.search = '';
  return NextResponse.redirect(url);
}

export const config = {
  matcher: ['/((?!_next/static|_next/image).*)'],
};
