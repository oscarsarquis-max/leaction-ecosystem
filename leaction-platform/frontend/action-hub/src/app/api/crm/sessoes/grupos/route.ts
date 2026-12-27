import { NextResponse } from 'next/server';
import { exigirAdminCrm } from '@/lib/crm-auth';
import { requireHubGatewayInternalUrl } from '@/lib/hub-gateway-internal';

export const runtime = 'nodejs';
export const dynamic = 'force-dynamic';

function gatewayBase(): string {
  return requireHubGatewayInternalUrl();
}

function crmHeaders(): Record<string, string> {
  const headers: Record<string, string> = { Accept: 'application/json' };
  const secret = (process.env.CRM_TRACKING_SECRET || '').trim();
  if (secret) headers['x-crm-secret'] = secret;
  return headers;
}

const PARAMS = ['dim', 'desde', 'ate', 'sistema', 'canal', 'ferramenta', 'instituicao', 'trafego', 'incluir_interno'];

/** Proxy GET /api/crm/sessoes/grupos — injeta x-crm-secret como as demais rotas de CRM. */
export async function GET(request: Request) {
  const negado = await exigirAdminCrm(request);
  if (negado) return negado;
  const { searchParams } = new URL(request.url);
  const qs = new URLSearchParams();
  for (const key of PARAMS) {
    const v = (searchParams.get(key) || '').trim();
    if (v) qs.set(key, v);
  }
  const suffix = qs.toString() ? `?${qs.toString()}` : '';
  try {
    const upstream = await fetch(`${gatewayBase()}/api/crm/sessoes/grupos${suffix}`, {
      headers: crmHeaders(),
      cache: 'no-store',
    });
    const body = await upstream.text();
    return new NextResponse(body, {
      status: upstream.status,
      headers: { 'Content-Type': upstream.headers.get('Content-Type') || 'application/json' },
    });
  } catch (err) {
    const message = err instanceof Error ? err.message : 'gateway_unavailable';
    return NextResponse.json({ ok: false, error: message }, { status: 502 });
  }
}
