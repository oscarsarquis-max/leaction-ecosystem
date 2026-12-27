'use strict';

const jwt = require('jsonwebtoken');
const { randomUUID } = require('crypto');
const { identidadeSecret, chamelleonEmpresasUrl } = require('./segredos');

const CACHE_MS = 15 * 60 * 1000;
let cache = { at: 0, empresas: null };

function assinarLista() {
  const secret = identidadeSecret();
  if (!secret) {
    const err = new Error('canal_desligado');
    err.code = 'canal_desligado';
    throw err;
  }
  const idempotency_key = `empresas-${randomUUID()}`;
  return jwt.sign(
    {
      iss: 'leaction-hub',
      aud: 'chamelleon',
      event_type: 'empresas.listar',
      idempotency_key,
    },
    secret,
    { algorithm: 'HS256', expiresIn: 300 }
  );
}

async function buscarEmpresas({ force = false } = {}) {
  if (!force && cache.empresas && Date.now() - cache.at < CACHE_MS) {
    return { ok: true, empresas: cache.empresas, atualizado_em: new Date(cache.at).toISOString() };
  }
  let token;
  try {
    token = assinarLista();
  } catch {
    return { ok: false, erro: 'chamelleon_indisponivel' };
  }
  try {
    const resp = await fetch(chamelleonEmpresasUrl(), {
      method: 'GET',
      headers: { Authorization: `Bearer ${token}`, Accept: 'application/json' },
      signal: AbortSignal.timeout(8000),
    });
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok || !Array.isArray(data.empresas)) {
      return { ok: false, erro: 'chamelleon_indisponivel' };
    }
    cache = { at: Date.now(), empresas: data.empresas };
    return { ok: true, empresas: data.empresas, atualizado_em: new Date(cache.at).toISOString() };
  } catch {
    return { ok: false, erro: 'chamelleon_indisponivel' };
  }
}

function limparCacheEmpresas() {
  cache = { at: 0, empresas: null };
}

module.exports = { buscarEmpresas, limparCacheEmpresas, assinarLista };
