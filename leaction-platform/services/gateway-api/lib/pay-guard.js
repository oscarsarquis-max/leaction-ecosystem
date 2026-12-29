'use strict';

const { sendStatusAlertEmail, isSesMailConfigured } = require('./ses-mailer');

const DEFAULT_ORIGINS = [
  'https://lojadepaes.com.br',
  'https://www.lojadepaes.com.br',
  'https://gestao.lojadepaes.com.br',
  'https://lepain.lojadepaes.com.br',
  'https://centraldopadeiro.com.br',
  'https://www.centraldopadeiro.com.br',
  'https://inove4us.com.br',
  'https://www.inove4us.com.br',
  'https://school.actionhub.com.br',
  'https://school.inove4us.com.br',
  'https://chamelleon.com.br',
  'https://www.chamelleon.com.br',
  'https://actionhub.com.br',
  'https://www.actionhub.com.br',
  'https://api.actionhub.com.br',
  'https://spider.actionhub.com.br',
  'https://mudaedu.com.br',
  'https://www.mudaedu.com.br',
];

const hits = new Map();
const chargeHits = new Map();

function allowedOrigins() {
  const raw = String(process.env.ALLOWED_ORIGINS || '').trim();
  const list = raw
    ? raw.split(',').map((item) => item.trim()).filter(Boolean)
    : DEFAULT_ORIGINS;
  return new Set(list);
}

function corsOptions() {
  const allowed = allowedOrigins();
  return {
    origin(origin, callback) {
      if (!origin) return callback(null, true);
      if (allowed.has(origin)) return callback(null, true);
      return callback(null, false);
    },
  };
}

function clientIp(req) {
  return req.ip || req.socket?.remoteAddress || 'unknown';
}

function prune(bucket, windowMs, now) {
  return bucket.filter((stamp) => now - stamp < windowMs);
}

function hit(map, key, limit, windowMs) {
  const now = Date.now();
  const next = prune(map.get(key) || [], windowMs, now);
  if (next.length >= limit) {
    map.set(key, next);
    return false;
  }
  next.push(now);
  map.set(key, next);
  return true;
}

function rateLimit(scope, limit, windowMs) {
  return (req, res, next) => {
    const key = `${scope}:${clientIp(req)}`;
    if (!hit(hits, key, limit, windowMs)) {
      return res.status(429).json({
        error: 'Muitas tentativas neste momento. Aguarde um pouco e tente de novo.',
      });
    }
    return next();
  };
}

async function alertAdmin(subject, text) {
  console.error(`[Pay alert] ${subject} ${text}`);
  if (!isSesMailConfigured()) return { sent: false, reason: 'mail_unconfigured' };
  try {
    await sendStatusAlertEmail({ subject, text });
    return { sent: true };
  } catch (err) {
    console.error('[Pay alert] falha ao enviar e-mail', err.message);
    return { sent: false, reason: err.message };
  }
}

function noteChargeIp(ip) {
  const now = Date.now();
  const key = String(ip || 'unknown');
  const next = prune(chargeHits.get(key) || [], 10 * 60 * 1000, now);
  next.push(now);
  chargeHits.set(key, next);
  return next.length;
}

function resetPayGuardForTests() {
  hits.clear();
  chargeHits.clear();
}

module.exports = {
  DEFAULT_ORIGINS,
  allowedOrigins,
  corsOptions,
  clientIp,
  rateLimit,
  alertAdmin,
  noteChargeIp,
  resetPayGuardForTests,
};
