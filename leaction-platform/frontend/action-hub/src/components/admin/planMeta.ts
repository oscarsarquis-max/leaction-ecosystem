export type EntitlementRow = {
  key: string;
  value: string;
  kind: 'string' | 'number' | 'boolean';
  unlimited?: boolean;
};

const KEY_ALIASES: Record<string, string> = {
  tier: 'nivel',
  credits: 'creditos',
  subscription: 'assinatura',
  entitlements: 'direitos',
};

export function canonicalizeKey(key: string): string {
  const k = key.trim();
  return KEY_ALIASES[k] || k;
}

function isPlain(value: unknown): value is Record<string, unknown> {
  return value != null && typeof value === 'object' && !Array.isArray(value);
}

export function entitlementsFromMeta(
  meta: Record<string, unknown> | null | undefined
): EntitlementRow[] {
  const source = isPlain(meta?.direitos)
    ? meta.direitos
    : isPlain(meta?.entitlements)
      ? meta.entitlements
      : isPlain(meta)
        ? meta
        : {};

  const rows: EntitlementRow[] = [];
  const seen = new Set<string>();
  for (const [rawKey, raw] of Object.entries(source)) {
    if (rawKey === 'entitlements' || rawKey === 'direitos' || rawKey === 'features_bullets') {
      continue;
    }
    const key = canonicalizeKey(rawKey);
    if (seen.has(key)) continue;
    seen.add(key);
    if (raw === null) {
      rows.push({ key, value: '', kind: 'number', unlimited: true });
    } else if (typeof raw === 'boolean') {
      rows.push({ key, value: raw ? 'true' : 'false', kind: 'boolean' });
    } else if (typeof raw === 'number') {
      rows.push({ key, value: String(raw), kind: 'number' });
    } else if (typeof raw !== 'object') {
      rows.push({ key, value: String(raw), kind: 'string' });
    }
  }
  return rows.length ? rows : [{ key: 'creditos', value: '10', kind: 'number' }];
}

/** Número vazio não vira 0. "Sem limite" grava null. */
export function metaFromEntitlements(rows: EntitlementRow[]): Record<string, unknown> {
  const direitos: Record<string, unknown> = {};
  for (const row of rows) {
    const key = canonicalizeKey(row.key);
    if (!key) continue;
    if (row.kind === 'boolean') {
      direitos[key] = ['true', '1', 'yes', 'sim'].includes(row.value.trim().toLowerCase());
    } else if (row.kind === 'number') {
      if (row.unlimited) {
        direitos[key] = null;
      } else if (row.value.trim() === '') {
        throw new Error(`Em "${key}", informe um número ou escolha sem limite.`);
      } else {
        const n = Number(row.value.replace(',', '.'));
        if (!Number.isFinite(n)) {
          throw new Error(`Em "${key}", informe um número ou escolha sem limite.`);
        }
        direitos[key] = n;
      }
    } else if (row.value.trim() !== '') {
      direitos[key] = row.value;
    }
  }
  const out: Record<string, unknown> = { direitos };
  if (Object.prototype.hasOwnProperty.call(direitos, 'creditos')) {
    out.creditos = direitos.creditos;
  }
  return out;
}

export function mergePlanMeta(
  existing: Record<string, unknown> | null | undefined,
  patch: Record<string, unknown>
): Record<string, unknown> {
  const base = isPlain(existing) ? { ...existing } : {};
  const direitosBase = isPlain(base.direitos) ? base.direitos : {};
  const direitosPatch = isPlain(patch.direitos) ? patch.direitos : null;
  const direitos = direitosPatch ? { ...direitosBase, ...direitosPatch } : { ...direitosBase };
  const entBase = isPlain(base.entitlements) ? base.entitlements : {};
  const entPatch = isPlain(patch.entitlements) ? patch.entitlements : null;
  const entitlements = {
    ...entBase,
    ...(entPatch || {}),
    ...(direitosPatch ? direitos : {}),
  };
  const merged: Record<string, unknown> = { ...base, ...patch };
  if (direitosPatch || Object.keys(direitos).length > 0) merged.direitos = direitos;
  if (direitosPatch || entPatch || Object.keys(entitlements).length > 0) {
    merged.entitlements = entitlements;
  }
  if (direitosPatch && Object.prototype.hasOwnProperty.call(direitos, 'creditos')) {
    merged.creditos = direitos.creditos;
  }
  return merged;
}
