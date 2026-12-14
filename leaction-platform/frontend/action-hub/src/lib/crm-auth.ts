import { NextResponse } from 'next/server';

import { resolveHubAdminFromRequest } from '@/lib/hub-admin-jwt';

/**
 * Guarda das rotas /api/crm/*: só administrador do Hub (JWT + allowlist).
 * Uso: const negado = await exigirAdminCrm(request); if (negado) return negado;
 */
export async function exigirAdminCrm(request: Request): Promise<NextResponse | null> {
  const admin = await resolveHubAdminFromRequest(request);
  if (admin) return null;
  return NextResponse.json({ ok: false, error: 'nao_autorizado' }, { status: 401 });
}
