'use strict';

/**
 * back_url do preapproval. Só origem já cadastrada no app (HTTPS) e caminho
 * relativo. Sem isso o Mercado Pago não é chamado.
 */

const { returnOriginAllowed, returnPathAllowed } = require('./amount-checkout');

const CONFIGURATION_MESSAGE =
  'Não foi possível iniciar a assinatura agora, por um problema do nosso lado. Nenhuma cobrança foi feita. Tente de novo mais tarde.';

const DEFAULT_RETURN_PATH = {
  recipes: '/gestao/plano?pago=1',
  inove4us: '/mesa-do-inovador?paid=1',
};

function httpsOrigins(returnOrigins) {
  const allowed = Array.isArray(returnOrigins) ? returnOrigins : [];
  const out = [];
  for (const item of allowed) {
    const check = returnOriginAllowed(item, [item]);
    if (check.ok && check.origin.startsWith('https://') && !out.includes(check.origin)) {
      out.push(check.origin);
    }
  }
  return out;
}

function resolveSubscriptionBackUrl({ appId, payload, returnOrigins }) {
  const allowed = httpsOrigins(returnOrigins);
  if (allowed.length === 0) {
    return { ok: false, error: 'app sem return_origin HTTPS' };
  }

  const rawOrigin = String(payload?.return_origin || '').trim();
  const rawPath = String(payload?.return_to || '').trim();
  const fallbackPath = DEFAULT_RETURN_PATH[String(appId || '').trim().toLowerCase()] || '/';

  if (rawOrigin || rawPath) {
    const originCheck = rawOrigin
      ? returnOriginAllowed(rawOrigin, allowed)
      : { ok: true, origin: allowed[0] };
    const pathCheck = returnPathAllowed(rawPath || fallbackPath);
    if (!originCheck.ok || !pathCheck.ok || !String(originCheck.origin).startsWith('https://')) {
      return { ok: false, error: originCheck.error || pathCheck.error || 'back_url não autorizado' };
    }
    return joinBackUrl(originCheck.origin, pathCheck.path);
  }

  return joinBackUrl(allowed[0], fallbackPath);
}

function joinBackUrl(origin, path) {
  let url;
  try {
    url = new URL(path, origin);
  } catch {
    return { ok: false, error: 'back_url inválido' };
  }
  if (url.origin !== origin || url.protocol !== 'https:') {
    return { ok: false, error: 'back_url precisa ser HTTPS da origem cadastrada' };
  }
  return { ok: true, backUrl: url.toString() };
}

function isMercadoPagoConfigurationError(err) {
  const status = Number(err?.statusCode || err?.mpResponse?.status || 0);
  const message = String(err?.mpResponse?.message || err?.message || '');
  return status === 400 && /back_url/i.test(message);
}

module.exports = {
  CONFIGURATION_MESSAGE,
  DEFAULT_RETURN_PATH,
  resolveSubscriptionBackUrl,
  isMercadoPagoConfigurationError,
};
