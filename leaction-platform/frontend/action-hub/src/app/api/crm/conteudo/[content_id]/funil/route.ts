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

/**
 * Proxy GET /api/crm/conteudo/:content_id/funil — funil da peça.
 * Peça sem link rastreado volta com atribuicao: 'fraca' e sem conversão;
 * a tela respeita isso e não mostra número atribuído.
 */
export async function GET(
  request: Request,
  { params }: { params: Promise<{ content_id: string }> }
) {
  const negado = await exigirAdminCrm(request);
  if (negado) return negado;
  const { content_id } = await params;
  const id = String(content_id || '').trim();
  if (!id) {
    return NextResponse.json({ ok: false, error: 'content_id obrigatório' }, { status: 400 });
  }

  const { searchParams } = new URL(request.url);
  const qs = new URLSearchParams();
  for (const key of ['desde', 'ate', 'janela']) {
    const v = (searchParams.get(key) || '').trim();
    if (v) qs.set(key, v);
  }
  const suffix = qs.toString() ? `?${qs.toString()}` : '';

  try {
    const upstream = await fetch(
      `${gatewayBase()}/api/crm/conteudo/${encodeURIComponent(id)}/funil${suffix}`,
      { headers: crmHeaders(), cache: 'no-store' }
    );
    const body = await upstream.text();
    return new NextResponse(body, {
      status: upstream.status,
      headers: {
        'Content-Type': upstream.headers.get('Content-Type') || 'application/json',
      },
    });
  } catch (err) {
    const message = err instanceof Error ? err.message : 'gateway_unavailable';
    return NextResponse.json({ ok: false, error: message }, { status: 502 });
  }
}
