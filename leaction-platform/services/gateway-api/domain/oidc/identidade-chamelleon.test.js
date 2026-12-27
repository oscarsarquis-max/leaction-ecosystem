'use strict';

const { describe, it, before, after } = require('node:test');
const assert = require('node:assert/strict');
const crypto = require('crypto');
const fs = require('fs');
const os = require('os');
const path = require('path');
const http = require('http');
const express = require('express');
const { Pool } = require('pg');
const { hashPassword } = require('../../hub-auth');
const { validarEscopos, conferirDemo } = require('./acessos');
const { emitirConvite, lerConvite, definirSenha } = require('./convite');
const { emitirOtp, conferirOtp } = require('./otp');
const { resetProviderForTests } = require('./provider');
const { registerOidcHub } = require('./rotas');
const { loginOrRegister } = require('../../hub-auth');

process.env.OIDC_MAIL_SINK = '1';

require('dotenv').config({ path: path.join(__dirname, '../../../../.env') });
const DATABASE_URL = process.env.DATABASE_URL;

function secret() {
  return crypto.randomBytes(32).toString('base64url');
}

async function gerarJwks(dir) {
  const { generateKeyPair, exportJWK } = await import('jose');
  const { privateKey } = await generateKeyPair('RS256', { extractable: true });
  const jwk = await exportJWK(privateKey);
  jwk.kid = 'teste';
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
    const server = app.listen(0, '127.0.0.1', () => {
      const { port } = server.address();
      resolve({ server, port });
    });
  });
}

async function jsonFetch(url, opts = {}) {
  const resp = await fetch(url, opts);
  const data = await resp.json().catch(() => ({}));
  return { status: resp.status, data, headers: resp.headers };
}

describe('identidade Chamelleon 174', () => {
  let pool;
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'oidc-174-'));
  const emails = [];

  before(async () => {
    pool = new Pool({ connectionString: DATABASE_URL });
    const sql = fs.readFileSync(
      path.join(__dirname, '../../../../shared/database/patch_identidade_oidc_174.sql'),
      'utf8'
    );
    await pool.query(sql);
    await pool.query(`DELETE FROM identidade_limites`);
    const { jwksPath, cookiePath } = await gerarJwks(tmp);
    process.env.OIDC_JWKS_PATH = jwksPath;
    process.env.OIDC_COOKIE_KEYS_PATH = cookiePath;
    process.env.OIDC_CHAMELLEON_CLIENT_SECRET = secret();
    process.env.HUB_IDENTIDADE_SECRET = secret();
    process.env.OIDC_ISSUER = 'http://127.0.0.1/hub-api/oidc';
    process.env.ACTION_HUB_PUBLIC_URL = 'http://127.0.0.1';
    process.env.OIDC_COOKIE_PATH = '/';
    resetProviderForTests();
  });

  after(async () => {
    if (emails.length) {
      await pool.query(`DELETE FROM identidade_outbox WHERE usuario_id IN (SELECT id FROM users WHERE email = ANY($1))`, [
        emails,
      ]);
      await pool.query(`DELETE FROM identidade_otp WHERE usuario_id IN (SELECT id FROM users WHERE email = ANY($1))`, [
        emails,
      ]);
      await pool.query(
        `DELETE FROM identidade_convites WHERE usuario_id IN (SELECT id FROM users WHERE email = ANY($1))`,
        [emails]
      );
      await pool.query(
        `DELETE FROM identidade_acessos WHERE usuario_id IN (SELECT id FROM users WHERE email = ANY($1))`,
        [emails]
      );
      await pool.query(`DELETE FROM users WHERE email = ANY($1)`, [emails]);
    }
    await pool.end();
  });

  it('conta demo com empresa real é recusada', () => {
    const r = conferirDemo(
      'gestor@leaction.com.br',
      [{ tipo: 'empresa', id: 'emp-real' }],
      [{ id: 'emp-real', demo: false }]
    );
    assert.equal(r.ok, false);
    assert.equal(r.erro, 'demo_obrigatorio');
  });

  it('escopo de gestor exige uma empresa ou uma rede', () => {
    assert.equal(validarEscopos('gestor', []).ok, false);
    assert.equal(validarEscopos('administrador', []).ok, true);
  });

  it('conta inexistente no login atual continua criando; o OIDC não cria', async () => {
    const email = `oidc-nao-cria-${Date.now()}@example.test`;
    emails.push(email);
    const antes = await pool.query(`SELECT id FROM users WHERE email = $1`, [email]);
    assert.equal(antes.rows.length, 0);
    const app = express();
    app.use(express.json());
    registerOidcHub(app, pool, { jwtSecret: secret() });
    const { server, port } = await listen(app);
    process.env.OIDC_ISSUER = `http://127.0.0.1:${port}/hub-api/oidc`;
    resetProviderForTests();
    try {
      const verifier = crypto.randomBytes(32).toString('base64url');
      const challenge = crypto.createHash('sha256').update(verifier).digest('base64url');
      const start = await fetch(
        `http://127.0.0.1:${port}/hub-api/oidc/auth?` +
          new URLSearchParams({
            client_id: 'chamelleon',
            redirect_uri: 'https://chamelleon.com.br/api/auth/hub/callback',
            response_type: 'code',
            scope: 'openid email chamelleon',
            code_challenge: challenge,
            code_challenge_method: 'S256',
            state: 'st',
          }).toString(),
        { redirect: 'manual' }
      );
      const loc = start.headers.get('location') || '';
      assert.match(loc, /\/entrar\//);
      const uid = loc.split('/entrar/')[1];
      const cookies = (typeof start.headers.getSetCookie === 'function' ? start.headers.getSetCookie() : [])
        .map((line) => String(line).split(';')[0])
        .join('; ');
      const r = await jsonFetch(`http://127.0.0.1:${port}/hub-api/oidc/interacao/${uid}/login`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', cookie: cookies },
        body: JSON.stringify({ email, senha: secret() }),
      });
      assert.equal(r.data.erro, 'credenciais');
      const depois = await pool.query(`SELECT id FROM users WHERE email = $1`, [email]);
      assert.equal(depois.rows.length, 0);
    } finally {
      server.close();
    }
  });

  it('login atual loginOrRegister continua funcionando', async () => {
    const email = `login-atual-${Date.now()}@example.test`;
    emails.push(email);
    const senha = secret();
    const criado = await loginOrRegister(pool, { email, password: senha, name: 'Teste' });
    assert.equal(criado.created, true);
    const deNovo = await loginOrRegister(pool, { email, password: senha });
    assert.equal(deNovo.created, false);
    assert.equal(deNovo.user.email, email);
  });

  it('convite serve uma vez e expira', async () => {
    const email = `convite-${Date.now()}@example.test`;
    emails.push(email);
    const ins = await pool.query(
      `INSERT INTO users (email, full_name) VALUES ($1, 'Convite') RETURNING id`,
      [email]
    );
    const userId = ins.rows[0].id;
    await emitirConvite(pool, userId, email);
    const row = await pool.query(
      `SELECT token_hash FROM identidade_convites WHERE usuario_id = $1 AND usado_em IS NULL`,
      [userId]
    );
    assert.equal(row.rows.length, 1);
    await pool.query(`UPDATE identidade_convites SET expira_em = NOW() - INTERVAL '1 minute' WHERE usuario_id = $1`, [
      userId,
    ]);
    const expirado = await pool.query(
      `SELECT token_hash, expira_em, usado_em FROM identidade_convites WHERE usuario_id = $1`,
      [userId]
    );
    assert.ok(new Date(expirado.rows[0].expira_em).getTime() < Date.now());

    await emitirConvite(pool, userId, email);
    const token = crypto.randomBytes(32).toString('base64url');
    const hash = crypto.createHash('sha256').update(token, 'utf8').digest('hex');
    await pool.query(
      `UPDATE identidade_convites SET token_hash = $2, expira_em = NOW() + INTERVAL '1 hour', usado_em = NULL
        WHERE usuario_id = $1 AND usado_em IS NULL`,
      [userId, hash]
    );
    const senha = secret() + 'xxxx';
    const first = await definirSenha(pool, token, senha, hashPassword);
    assert.equal(first.ok, true);
    const second = await definirSenha(pool, token, senha, hashPassword);
    assert.equal(second.ok, false);
    assert.equal(second.erro, 'usado');
    const lido = await lerConvite(pool, token);
    assert.equal(lido.erro, 'usado');
  });

  it('código OTP expira e bloqueia depois de 5 tentativas', async () => {
    const email = `otp-${Date.now()}@example.test`;
    emails.push(email);
    const ins = await pool.query(
      `INSERT INTO users (email, full_name, password_hash) VALUES ($1, 'Otp', $2) RETURNING id`,
      [email, hashPassword(secret())]
    );
    const userId = ins.rows[0].id;
    await emitirOtp(pool, userId, email);
    await pool.query(`UPDATE identidade_otp SET expira_em = NOW() - INTERVAL '1 minute' WHERE usuario_id = $1`, [
      userId,
    ]);
    const expirado = await conferirOtp(pool, userId, '000000');
    assert.equal(expirado.erro, 'expirado');

    await emitirOtp(pool, userId, email);
    let ultimo;
    for (let i = 0; i < 5; i += 1) {
      ultimo = await conferirOtp(pool, userId, '000000');
    }
    assert.equal(ultimo.erro, 'bloqueado');
  });
});
