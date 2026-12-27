import { NextResponse } from 'next/server';

export const runtime = 'nodejs';
export const dynamic = 'force-dynamic';

/*
 * Proxy das rotas de acessos do Chamelleon (prompt 174) para o gateway.
 * Repassa o Bearer do administrador; o gateway confere (requireAdmin).
 * Caminhos aceitos: empresas · acessos · acessos/<usuario_id> · acessos/<usuario_id>/convite
 */
const PERMITIDO = /^(empresas|acessos(\/[0-9a-f-]{36}(\/convite)?)?)$/;

type Ctx = { params: Promise<{ caminho: string[] }> };

async function repassar(method: string, request: Request, ctx: Ctx) {
  const base = (process.env.HUB_GATEWAY_INTERNAL_URL || '').trim().replace(/\/$/, '');
  if (!base) return NextResponse.json({ ok: false, erro: 'gateway_nao_configurado' }, { status: 500 });
  const { caminho } = await ctx.params;
  const rota = (caminho || []).join('/');
  if (!PERMITIDO.test(rota)) return NextResponse.json({ ok: false, erro: 'rota' }, { status: 404 });
  const auth = request.headers.get('authorization') || '';
  if (!auth) return NextResponse.json({ ok: false, erro: 'nao_autorizado' }, { status: 401 });
  try {
    const upstream = await fetch(`${base}/api/identidade/chamelleon/${rota}`, {
      method,
      headers: { Authorization: auth, Accept: 'application/json', 'Content-Type': 'application/json' },
      body: method === 'GET' || method === 'DELETE' ? undefined : await request.text(),
      cache: 'no-store',
    });
    return new NextResponse(await upstream.text(), {
      status: upstream.status,
      headers: { 'Content-Type': upstream.headers.get('Content-Type') || 'application/json' },
    });
  } catch (err) {
    return NextResponse.json({ ok: false, erro: err instanceof Error ? err.message : 'gateway' }, { status: 502 });
  }
}

export async function GET(request: Request, ctx: Ctx) {
  return repassar('GET', request, ctx);
}
export async function PUT(request: Request, ctx: Ctx) {
  return repassar('PUT', request, ctx);
}
export async function POST(request: Request, ctx: Ctx) {
  return repassar('POST', request, ctx);
}
export async function DELETE(request: Request, ctx: Ctx) {
  return repassar('DELETE', request, ctx);
}
