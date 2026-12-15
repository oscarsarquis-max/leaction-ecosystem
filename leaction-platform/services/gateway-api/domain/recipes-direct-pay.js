'use strict';

/**
 * Checkout direto do Recipes: pagador opcional, um mês ou recorrência.
 * O fulfillment existente lê period_months do pedido. Este módulo não o altera.
 */

function isValidCpf(digits) {
  if (!/^\d{11}$/.test(digits) || /^(\d)\1{10}$/.test(digits)) return false;
  const check = (length) => {
    let sum = 0;
    for (let i = 0; i < length; i += 1) sum += Number(digits[i]) * (length + 1 - i);
    const mod = (sum * 10) % 11;
    return mod === 10 ? 0 : mod;
  };
  return check(9) === Number(digits[9]) && check(10) === Number(digits[10]);
}

function isValidCnpj(digits) {
  if (!/^\d{14}$/.test(digits) || /^(\d)\1{13}$/.test(digits)) return false;
  const calc = (length) => {
    const weights = length === 12
      ? [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]
      : [6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2];
    let sum = 0;
    for (let i = 0; i < length; i += 1) sum += Number(digits[i]) * weights[i];
    const mod = sum % 11;
    return mod < 2 ? 0 : 11 - mod;
  };
  return calc(12) === Number(digits[12]) && calc(13) === Number(digits[13]);
}

function parseCheckoutPayer(payer) {
  if (payer == null) return { ok: true, payer: null };
  if (typeof payer !== 'object' || Array.isArray(payer)) {
    return { ok: false, status: 422, error: 'payer inválido' };
  }
  const email = String(payer.email || '').trim().toLowerCase();
  const tipo = String(payer.documento_tipo || '').trim().toLowerCase();
  const documento = String(payer.documento || '').trim();
  if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) {
    return { ok: false, status: 422, error: 'payer.email inválido' };
  }
  if (tipo !== 'cpf' && tipo !== 'cnpj') {
    return { ok: false, status: 422, error: 'payer.documento_tipo deve ser cpf ou cnpj' };
  }
  if (!/^\d+$/.test(documento)) {
    return { ok: false, status: 422, error: 'payer.documento deve ter só dígitos' };
  }
  if (tipo === 'cpf' && !isValidCpf(documento)) {
    return { ok: false, status: 422, error: 'payer.documento não é um CPF válido' };
  }
  if (tipo === 'cnpj' && !isValidCnpj(documento)) {
    return { ok: false, status: 422, error: 'payer.documento não é um CNPJ válido' };
  }
  return { ok: true, payer: { email, documento_tipo: tipo, documento } };
}

const APPS_RECEITAS = ['recipes', 'recipo'];

function appDeReceitas(appId) {
  return APPS_RECEITAS.includes(String(appId || '').trim().toLowerCase());
}

function resolveSessionRecurrence(appId, value) {
  if (!appDeReceitas(appId)) {
    return { ok: true, recipes: false };
  }
  if (value !== true && value !== false) {
    return { ok: false, status: 422, error: 'recipes exige recorrente true ou false' };
  }
  if (value === true) {
    return { ok: true, recipes: true, recorrente: true, checkoutMode: 'subscription' };
  }
  return {
    ok: true,
    recipes: true,
    recorrente: false,
    checkoutMode: 'hub_brick',
    periodMonths: 1,
  };
}

function applyPayerToHubPayload(hubPayload, payer) {
  if (!payer) return hubPayload;
  return {
    ...hubPayload,
    payer: {
      email: payer.email,
      documento_tipo: payer.documento_tipo,
      documento: payer.documento,
    },
  };
}

function checkoutSessionLogLine({ appId, sku, orderId, checkoutUrl }) {
  return `📥 [CHECKOUT SESSION] app=${appId} sku=${sku} order=${orderId} brick=${checkoutUrl}`;
}

function oneMonthPixAllowed(payload) {
  const appId = String(payload?.app_id || '').trim().toLowerCase();
  if (!appDeReceitas(appId) || payload?.source !== 'catalog_checkout' || payload?.recorrente !== false) {
    return { ok: false, status: 422, error: 'Pix deste mês só vale para o plano avulso do Recipes' };
  }
  if (String(payload.checkout_mode || '') === 'subscription') {
    return { ok: false, status: 422, error: 'A assinatura recorrente não oferece Pix' };
  }
  return { ok: true };
}

/** Campo extra do CONTRACT_ACTIVATED. Pedidos antigos seguem sem a chave. */
function activationRecurrence(hubPayload) {
  if (hubPayload?.recorrente === true) return { recorrente: true };
  if (hubPayload?.recorrente === false) return { recorrente: false };
  return {};
}

function brickIdentification(payer) {
  if (!payer?.documento) return null;
  const tipo = String(payer.documento_tipo || '').toLowerCase();
  if (tipo !== 'cpf' && tipo !== 'cnpj') return null;
  return { type: tipo === 'cnpj' ? 'CNPJ' : 'CPF', number: String(payer.documento) };
}

module.exports = {
  APPS_RECEITAS,
  parseCheckoutPayer,
  resolveSessionRecurrence,
  applyPayerToHubPayload,
  checkoutSessionLogLine,
  oneMonthPixAllowed,
  activationRecurrence,
  brickIdentification,
  isValidCpf,
  isValidCnpj,
};
