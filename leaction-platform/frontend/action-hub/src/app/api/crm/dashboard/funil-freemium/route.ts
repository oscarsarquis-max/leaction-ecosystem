import { NextResponse } from 'next/server';
import { exigirAdminCrm } from '@/lib/crm-auth';
import { requireHubGatewayInternalUrl } from '@/lib/hub-gateway-internal';

export const runtime = 'nodejs';
export const dynamic = 'force-dynamic';

function gatewayBase(): string {
  return requireHubGatewayInternalUrl();
}

function crmSecret(): string {
  return (process.env.CRM_TRACKING_SECRET || '').trim();
}

/** Proxy server-side do funil freemium — injeta x-crm-secret sem expor no browser. */
export async function GET(request: Request) {
  const negado = await exigirAdminCrm(request);
  if (negado) return negado;
  const { searchParams } = new URL(request.url);
  const sistema = (searchParams.get('sistema') || 'paneldx').trim();
  const secret = crmSecret();
  const headers: Record<string, string> = { Accept: 'application/json' };
  if (secret) headers['x-crm-secret'] = secret;

  try {
    const qs = new URLSearchParams();
    qs.set('sistema', sistema);
    const instituicaoId = (searchParams.get('instituicao_id') || '').trim();
    if (instituicaoId) qs.set('instituicao_id', instituicaoId);
    if ((searchParams.get('incluir_teste') || '').trim() === '1') qs.set('incluir_teste', '1');
    const upstream = await fetch(
      `${gatewayBase()}/api/crm/dashboard/funil-freemium?${qs.toString()}`,
      { headers, cache: 'no-store' }
    );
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
