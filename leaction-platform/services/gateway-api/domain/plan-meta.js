'use strict';

/**
 * Meta do catálogo: o criador edita direitos, o espelho de créditos e os
 * campos de vitrine. O restante (checkout_mode, periodicidade, etc.) fica.
 */

function isPlainObject(value) {
  return value != null && typeof value === 'object' && !Array.isArray(value);
}

function normalizeMeta(value) {
  if (value == null) return {};
  if (isPlainObject(value)) return value;
  if (typeof value === 'string') {
    try {
      const parsed = JSON.parse(value);
      if (isPlainObject(parsed)) return parsed;
    } catch {
      /* ignore */
    }
  }
  return {};
}

/**
 * Mescla o meta já gravado com o que o formulário mandou.
 * Chaves ausentes no patch permanecem. `direitos` é mesclado chave a chave
 * (null = sem limite, e substitui um número antigo).
 */
function mergePlanMeta(current, incoming) {
  const base = { ...normalizeMeta(current) };
  const patch = normalizeMeta(incoming);
  const direitosBase = isPlainObject(base.direitos) ? base.direitos : {};
  const direitosPatch = isPlainObject(patch.direitos) ? patch.direitos : null;
  const direitos = direitosPatch ? { ...direitosBase, ...direitosPatch } : { ...direitosBase };

  const entBase = isPlainObject(base.entitlements) ? base.entitlements : {};
  const entPatch = isPlainObject(patch.entitlements) ? patch.entitlements : null;
  const entitlements = {
    ...entBase,
    ...(entPatch || {}),
    ...(direitosPatch ? direitos : {}),
  };

  const merged = { ...base, ...patch };
  if (direitosPatch || Object.keys(direitos).length > 0) merged.direitos = direitos;
  if (direitosPatch || entPatch || Object.keys(entitlements).length > 0) {
    merged.entitlements = entitlements;
  }
  if (direitosPatch && Object.prototype.hasOwnProperty.call(direitos, 'creditos')) {
    merged.creditos = direitos.creditos;
  }
  return merged;
}

/** Campo numérico vazio não pode ser gravado como 0. */
function erroDireitoVazio(meta) {
  const direitos = isPlainObject(meta?.direitos) ? meta.direitos : null;
  if (!direitos) return null;
  for (const [key, value] of Object.entries(direitos)) {
    if (typeof value === 'string' && value.trim() === '') {
      return `Em "${key}", informe um número ou sem limite.`;
    }
  }
  return null;
}

/** Ausente = vendável. Só `false` explícito tira o plano da venda. */
function planoVendavel(meta) {
  return normalizeMeta(meta).vendavel !== false;
}

function recusaNaoVendavel(plan) {
  if (planoVendavel(plan?.meta_json)) return null;
  return {
    status: 422,
    body: {
      error: 'Este plano não está à venda',
      sku: plan?.sku,
    },
  };
}

module.exports = {
  normalizeMeta,
  mergePlanMeta,
  erroDireitoVazio,
  planoVendavel,
  recusaNaoVendavel,
};
