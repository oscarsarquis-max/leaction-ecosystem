import { NextResponse } from 'next/server';
import { exigirAdminCrm } from '@/lib/crm-auth';
import { requireHubGatewayInternalUrl } from '@/lib/hub-gateway-internal';

export const runtime = 'nodejs';
export const dynamic = 'force-dynamic';

function gatewayBase(): string {
  return requireHubGatewayInternalUrl();
}

function crmHeaders(): Record<string, string> {
  const headers: Record<string, string> = { Accept: 'application/json', 'Content-Type': 'application/json' };
  const secret = (process.env.CRM_TRACKING_SECRET || '').trim();
  if (secret) headers['x-crm-secret'] = secret;
  return headers;
}

type Ctx = { params: Promise<{ content_id: string }> };

async function repassar(method: 'GET' | 'PATCH', request: Request, ctx: Ctx) {
  const negado = await exigirAdminCrm(request);
  if (negado) return negado;
  const { content_id } = await ctx.params;
  try {
    const upstream = await fetch(`${gatewayBase()}/api/crm/conteudo/${encodeURIComponent(content_id)}`, {
      method,
      headers: crmHeaders(),
      body: method === 'PATCH' ? await request.text() : undefined,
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

/** Proxy GET /api/crm/conteudo/:content_id — ficha completa da peça. */
export async function GET(request: Request, ctx: Ctx) {
  return repassar('GET', request, ctx);
}

/** Proxy PATCH /api/crm/conteudo/:content_id — atualiza só os campos enviados. */
export async function PATCH(request: Request, ctx: Ctx) {
  return repassar('PATCH', request, ctx);
}
