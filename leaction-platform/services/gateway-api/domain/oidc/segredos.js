'use strict';

const crypto = require('crypto');
const fs = require('fs');
const path = require('path');

function sha256Prefix(value) {
  return crypto.createHash('sha256').update(String(value), 'utf8').digest('hex').slice(0, 8);
}

function hashToken(token) {
  return crypto.createHash('sha256').update(String(token), 'utf8').digest('hex');
}

function randomToken(bytes = 32) {
  return crypto.randomBytes(bytes).toString('base64url');
}

function randomOtp() {
  return String(crypto.randomInt(0, 1000000)).padStart(6, '0');
}

function jwksPath() {
  return String(process.env.OIDC_JWKS_PATH || '').trim();
}

function loadJwks() {
  const file = jwksPath();
  if (!file) return null;
  const raw = fs.readFileSync(file, 'utf8');
  const parsed = JSON.parse(raw);
  if (!parsed || !Array.isArray(parsed.keys) || !parsed.keys.length) {
    throw new Error('OIDC JWKS inválido');
  }
  return parsed;
}

function cookieKeys() {
  const raw = String(process.env.OIDC_COOKIE_KEYS || '').trim();
  if (raw) return raw.split(',').map((s) => s.trim()).filter(Boolean);
  const file = String(process.env.OIDC_COOKIE_KEYS_PATH || '').trim();
  if (file && fs.existsSync(file)) {
    return fs
      .readFileSync(file, 'utf8')
      .split(/\r?\n/)
      .map((s) => s.trim())
      .filter(Boolean);
  }
  return [];
}

function clientSecret() {
  return String(process.env.OIDC_CHAMELLEON_CLIENT_SECRET || '').trim();
}

function identidadeSecret() {
  return String(
    process.env.HUB_IDENTIDADE_SECRET || process.env.IDENTIDADE_CHAMELLEON_SECRET || ''
  ).trim();
}

function issuer() {
  return String(process.env.OIDC_ISSUER || 'https://actionhub.com.br/hub-api/oidc').replace(/\/$/, '');
}

function publicHub() {
  return String(process.env.ACTION_HUB_PUBLIC_URL || 'https://actionhub.com.br').replace(/\/$/, '');
}

function cookiePath() {
  return String(process.env.OIDC_COOKIE_PATH || '/').trim() || '/';
}

function chamelleonRedirect() {
  return String(
    process.env.CHAMELLEON_OIDC_REDIRECT_URI || 'https://chamelleon.com.br/api/auth/hub/callback'
  ).trim();
}

function chamelleonLogout() {
  return String(
    process.env.CHAMELLEON_OIDC_LOGOUT_URI || 'https://chamelleon.com.br/'
  ).trim();
}

function chamelleonBackchannel() {
  return String(
    process.env.CHAMELLEON_BACKCHANNEL_URI ||
      'https://chamelleon.com.br/api/auth/hub/backchannel-logout'
  ).trim();
}

function chamelleonEmpresasUrl() {
  return String(
    process.env.CHAMELLEON_EMPRESAS_URL || 'https://chamelleon.com.br/api/s2s/hub/empresas'
  ).trim();
}

function chamelleonEventosUrl() {
  return String(
    process.env.CHAMELLEON_IDENTIDADE_URL || 'https://chamelleon.com.br/api/s2s/hub/identidade'
  ).trim();
}

function oidcConfigured() {
  return Boolean(clientSecret() && loadJwksSafe() && cookieKeys().length);
}

function loadJwksSafe() {
  try {
    return loadJwks();
  } catch {
    return null;
  }
}

function ensureDirFor(file) {
  fs.mkdirSync(path.dirname(file), { recursive: true });
}

module.exports = {
  sha256Prefix,
  hashToken,
  randomToken,
  randomOtp,
  jwksPath,
  loadJwks,
  cookieKeys,
  clientSecret,
  identidadeSecret,
  issuer,
  publicHub,
  cookiePath,
  chamelleonRedirect,
  chamelleonLogout,
  chamelleonBackchannel,
  chamelleonEmpresasUrl,
  chamelleonEventosUrl,
  oidcConfigured,
  ensureDirFor,
};
