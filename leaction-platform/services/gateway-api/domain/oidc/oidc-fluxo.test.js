'use strict';

const { describe, it, before, after } = require('node:test');
const assert = require('node:assert/strict');
const crypto = require('crypto');
const fs = require('fs');
const os = require('os');
const path = require('path');
const express = require('express');
const { Pool } = require('pg');
const { hashPassword } = require('../../hub-auth');
const { resetProviderForTests, encerrarSessoesDaConta } = require('./provider');
const { registerOidcHub } = require('./rotas');
const { enfileirarEvento } = require('./eventos');

process.env.OIDC_MAIL_SINK = '1';

function secret() {
  return crypto.randomBytes(32).toString('base64url');
}

function pkce() {
  const verifier = crypto.randomBytes(32).toString('base64url');
  const challenge = crypto.createHash('sha256').update(verifier).digest('base64url');
  return { verifier, challenge };
}

function cookieHeader(jar) {
  return Object.entries(jar)
    .map(([k, v]) => `${k}=${v}`)
    .join('; ');
}

function absorbCookies(jar, headers) {
  const raw = typeof headers.getSetCookie === 'function' ? headers.getSetCookie() : [];
  for (const line of raw) {
    const part = String(line).split(';')[0];
    const eq = part.indexOf('=');
    if (eq > 0) jar[part.slice(0, eq)] = part.slice(eq + 1);
  }
}

async function gerarJwks(dir) {
  const { generateKeyPair, exportJWK } = await import('jose');
  const { privateKey } = await generateKeyPair('RS256', { extractable: true });
  const jwk = await exportJWK(privateKey);
  jwk.kid = 'teste-fluxo';
  jwk.use = 'sig';
  jwk.alg = 'RS256';
  const jwksPath = path.join(dir, 'jwks.json');
  const cookiePath = path.join(dir, 'cookies.txt');
  fs.writeFileSync(jwksPath, JSON.stringify({ keys: [jwk] }));
  fs.writeFileSync(cookiePath, `${secret()}\n`);
  return { jwksPath, cookiePath };
}

function listen(app) {
  return new Promise((resolve) => {
    const server = app.listen(0, '127.0.0.1', () => resolve({ server, port: server.address().port }));
  });
}

describe('fluxo OIDC Chamelleon', () => {
  let pool;
  let server;
  let port;
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'oidc-fluxo-'));
  const emails = [];
  const clientSecret = secret();

  before(async () => {
    if (!process.env.DATABASE_URL) throw new Error('DATABASE_URL ausente');
    pool = new Pool({ connectionString: process.env.DATABASE_URL });
    await pool.query(
      fs.readFileSync(path.join(__dirname, '../../../../shared/database/patch_identidade_oidc_174.sql'), 'utf8')
    );
    await pool.query(`DELETE FROM identidade_limites`);
    const { jwksPath, cookiePath } = await gerarJwks(tmp);
    process.env.OIDC_JWKS_PATH = jwksPath;
    process.env.OIDC_COOKIE_KEYS_PATH = cookiePath;
    process.env.OIDC_CHAMELLEON_CLIENT_SECRET = clientSecret;
    process.env.HUB_IDENTIDADE_SECRET = secret();
    process.env.OIDC_COOKIE_PATH = '/';
    process.env.CHAMELLEON_OIDC_REDIRECT_URI = 'https://chamelleon.com.br/api/auth/hub/callback';
    resetProviderForTests();

    const app = express();
    app.use(express.json());
    registerOidcHub(app, pool, { jwtSecret: secret() });
    ({ server, port } = await listen(app));
    process.env.OIDC_ISSUER = `http://127.0.0.1:${port}/hub-api/oidc`;
    process.env.ACTION_HUB_PUBLIC_URL = `http://127.0.0.1:${port}`;
    resetProviderForTests();
  });

  after(async () => {
    if (server) server.close();
    if (emails.length) {
      await pool.query(
        `DELETE FROM identidade_outbox WHERE usuario_id IN (SELECT id FROM users WHERE email = ANY($1))`,
        [emails]
      );
      await pool.query(`DELETE FROM oidc_payloads WHERE payload->>'accountId' IN (SELECT id::text FROM users WHERE email = ANY($1))`, [
        emails,
      ]);
      await pool.query(`DELETE FROM identidade_otp WHERE usuario_id IN (SELECT id FROM users WHERE email = ANY($1))`, [
        emails,
      ]);
      await pool.query(
        `DELETE FROM identidade_acessos WHERE usuario_id IN (SELECT id FROM users WHERE email = ANY($1))`,
        [emails]
      );
      await pool.query(`DELETE FROM users WHERE email = ANY($1)`, [emails]);
    }
    await pool.end();
  });

  async function criarUsuario({ email, papel, senha, escopos }) {
    emails.push(email);
    const ins = await pool.query(
      `INSERT INTO users (email, full_name, password_hash) VALUES ($1, $2, $3) RETURNING id`,
      [email, papel, hashPassword(senha)]
    );
    await pool.query(
      `INSERT INTO identidade_acessos (usuario_id, sistema, papel, escopos, status, acesso_versao)
       VALUES ($1, 'chamelleon', $2, $3::jsonb, 'ativo', 1)`,
      [ins.rows[0].id, papel, JSON.stringify(escopos || [])]
    );
    return ins.rows[0].id;
  }

  async function iniciarAuth() {
    const { verifier, challenge } = pkce();
    const jar = {};
    const url =
      `http://127.0.0.1:${port}/hub-api/oidc/auth?` +
      new URLSearchParams({
        client_id: 'chamelleon',
        redirect_uri: 'https://chamelleon.com.br/api/auth/hub/callback',
        response_type: 'code',
        scope: 'openid email chamelleon',
        code_challenge: challenge,
        code_challenge_method: 'S256',
        state: 'st',
        nonce: 'nn',
      }).toString();
    const resp = await fetch(url, { redirect: 'manual', headers: { cookie: cookieHeader(jar) } });
    absorbCookies(jar, resp.headers);
    const loc = resp.headers.get('location') || '';
    return { verifier, jar, status: resp.status, loc };
  }

  it('descoberta OIDC responde no issuer', async () => {
    const resp = await fetch(`http://127.0.0.1:${port}/hub-api/oidc/.well-known/openid-configuration`);
    const data = await resp.json();
    assert.equal(resp.status, 200);
    assert.equal(data.issuer, process.env.OIDC_ISSUER);
    assert.equal(data.authorization_endpoint, `${process.env.OIDC_ISSUER}/auth`);
    assert.equal(data.token_endpoint, `${process.env.OIDC_ISSUER}/token`);
    assert.equal(data.jwks_uri, `${process.env.OIDC_ISSUER}/jwks`);
  });

  it('conta sem acesso recebe sem_acesso', async () => {
    const email = `sem-acesso-${Date.now()}@example.test`;
    emails.push(email);
    const senha = secret();
    await pool.query(`INSERT INTO users (email, full_name, password_hash) VALUES ($1, 'X', $2)`, [
      email,
      hashPassword(senha),
    ]);
    const start = await iniciarAuth();
    assert.match(start.loc, /\/entrar\//);
    const uid = start.loc.split('/entrar/')[1];
    const login = await fetch(`http://127.0.0.1:${port}/hub-api/oidc/interacao/${uid}/login`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', cookie: cookieHeader(start.jar) },
      body: JSON.stringify({ email, senha }),
    });
    const data = await login.json();
    assert.equal(data.erro, 'sem_acesso');
  });

  it('administrador sem o código não recebe token', async () => {
    const email = `admin-${Date.now()}@example.test`;
    const senha = secret();
    await criarUsuario({ email, papel: 'administrador', senha, escopos: [] });
    const start = await iniciarAuth();
    const uid = start.loc.split('/entrar/')[1];
    const login = await fetch(`http://127.0.0.1:${port}/hub-api/oidc/interacao/${uid}/login`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', cookie: cookieHeader(start.jar) },
      body: JSON.stringify({ email, senha }),
    });
    absorbCookies(start.jar, login.headers);
    const data = await login.json();
    assert.equal(data.ok, true);
    assert.equal(data.etapa, 'codigo');
    assert.equal(data.redirect, undefined);
  });

  it('claims papel, escopos e amr saem certos para gestor', async () => {
    const email = `gestor-${Date.now()}@example.test`;
    const senha = secret();
    const escopos = [{ tipo: 'empresa', id: 'emp-1', nome: 'Demo' }];
    await criarUsuario({ email, papel: 'gestor', senha, escopos });
    const start = await iniciarAuth();
    const uid = start.loc.split('/entrar/')[1];
    const login = await fetch(`http://127.0.0.1:${port}/hub-api/oidc/interacao/${uid}/login`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', cookie: cookieHeader(start.jar) },
      body: JSON.stringify({ email, senha }),
    });
    absorbCookies(start.jar, login.headers);
    const data = await login.json();
    assert.equal(data.ok, true, JSON.stringify(data));
    assert.ok(data.redirect);
    const resume = await fetch(data.redirect.startsWith('http') ? data.redirect : `http://127.0.0.1:${port}${data.redirect}`, {
      redirect: 'manual',
      headers: { cookie: cookieHeader(start.jar) },
    });
    absorbCookies(start.jar, resume.headers);
    const back = resume.headers.get('location') || '';
    assert.match(back, /^https:\/\/chamelleon\.com\.br\/api\/auth\/hub\/callback/);
    const code = new URL(back).searchParams.get('code');
    assert.ok(code, back);
    const basic = Buffer.from(`chamelleon:${clientSecret}`).toString('base64');
    const tokenResp = await fetch(`http://127.0.0.1:${port}/hub-api/oidc/token`, {
      method: 'POST',
      headers: {
        Authorization: `Basic ${basic}`,
        'Content-Type': 'application/x-www-form-urlencoded',
      },
      body: new URLSearchParams({
        grant_type: 'authorization_code',
        code,
        redirect_uri: 'https://chamelleon.com.br/api/auth/hub/callback',
        code_verifier: start.verifier,
      }),
    });
    const tokens = await tokenResp.json();
    assert.equal(tokenResp.status, 200, JSON.stringify(tokens));
    const payload = JSON.parse(Buffer.from(tokens.id_token.split('.')[1], 'base64url').toString());
    assert.equal(payload.papel, 'gestor');
    assert.deepEqual(payload.escopos, escopos);
    assert.deepEqual(payload.amr, ['pwd']);
    assert.equal(typeof payload.acesso_versao, 'number');
  });

  it('revogação enfileira evento e apaga sessão OIDC', async () => {
    const email = `revoga-${Date.now()}@example.test`;
    const senha = secret();
    const userId = await criarUsuario({
      email,
      papel: 'gestor',
      senha,
      escopos: [{ tipo: 'empresa', id: 'emp-1', nome: 'Demo' }],
    });
    await pool.query(
      `INSERT INTO oidc_payloads (type, id, payload) VALUES ('Session', 'sess-teste', $1::jsonb)`,
      [JSON.stringify({ accountId: String(userId), kind: 'Session' })]
    );
    await enfileirarEvento(pool, {
      usuarioId: userId,
      eventType: 'acesso.revogado',
      payload: { sub: String(userId), email, papel: 'gestor', escopos: [], acesso_versao: 2 },
    });
    await encerrarSessoesDaConta(pool, userId);
    const sess = await pool.query(`SELECT id FROM oidc_payloads WHERE id = 'sess-teste'`);
    assert.equal(sess.rows.length, 0);
    const ev = await pool.query(
      `SELECT event_type FROM identidade_outbox WHERE usuario_id = $1 AND event_type = 'acesso.revogado'`,
      [userId]
    );
    assert.equal(ev.rows.length, 1);
  });
});
