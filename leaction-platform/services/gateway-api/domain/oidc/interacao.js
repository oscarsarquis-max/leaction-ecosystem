'use strict';

const { verifyPassword } = require('../../hub-auth');
const { emailNorm } = require('./acessos');
const { emitirOtp, conferirOtp } = require('./otp');
const { registrarAuditoria, limiteLogin } = require('./limites');
const { getProvider } = require('./provider');
const { rateLimit } = require('../../lib/pay-guard');

function ipDe(req) {
  const fwd = String(req.headers['x-forwarded-for'] || '')
    .split(',')[0]
    .trim();
  return fwd || req.ip || req.socket?.remoteAddress || '';
}

function mascaraEmail(email) {
  const [local, dominio] = String(email || '').split('@');
  if (!dominio) return '';
  const visivel = local.slice(0, 1);
  return `${visivel}***@${dominio}`;
}

async function acessoAtivo(pool, usuarioId) {
  const res = await pool.query(
    `SELECT papel, status FROM identidade_acessos
      WHERE usuario_id = $1 AND sistema = 'chamelleon' LIMIT 1`,
    [usuarioId]
  );
  return res.rows[0] || null;
}

async function detalhes(provider, req, res) {
  try {
    return await provider.interactionDetails(req, res);
  } catch {
    return null;
  }
}

function registerInteracaoRoutes(app, pool) {
  app.get('/hub-api/oidc/interacao/:uid', async (req, res) => {
    const provider = await getProvider(pool);
    if (!provider) return res.status(503).json({ ok: false, erro: 'interacao_expirada' });
    const det = await detalhes(provider, req, res);
    if (!det || det.uid !== req.params.uid) {
      return res.status(400).json({ ok: false, erro: 'interacao_expirada' });
    }
    const pendente = det.result?.meta?.chamelleon_otp;
    if (pendente?.usuario_id) {
      const user = await pool.query(`SELECT email FROM users WHERE id = $1`, [pendente.usuario_id]);
      return res.json({
        ok: true,
        cliente: 'Chamelleon',
        etapa: 'codigo',
        destino: mascaraEmail(user.rows[0]?.email),
      });
    }
    return res.json({ ok: true, cliente: 'Chamelleon', etapa: 'login' });
  });

  app.post('/hub-api/oidc/interacao/:uid/login', rateLimit('login', 5, 15 * 60 * 1000), async (req, res) => {
    const provider = await getProvider(pool);
    if (!provider) return res.status(503).json({ ok: false, erro: 'interacao_expirada' });
    const det = await detalhes(provider, req, res);
    if (!det || det.uid !== req.params.uid) {
      return res.status(400).json({ ok: false, erro: 'interacao_expirada' });
    }
    const email = emailNorm(req.body?.email);
    const senha = String(req.body?.senha || '');
    const ip = ipDe(req);
    if (await limiteLogin(pool, ip, email)) {
      await registrarAuditoria(pool, { ip, email, evento: 'login', resultado: 'bloqueado' });
      return res.status(429).json({ ok: false, erro: 'bloqueado' });
    }
    const found = await pool.query(
      `SELECT id, email, password_hash FROM users WHERE email = $1 LIMIT 1`,
      [email]
    );
    const user = found.rows[0];
    if (!user || !user.password_hash || !verifyPassword(senha, user.password_hash)) {
      await registrarAuditoria(pool, { ip, email, evento: 'login', resultado: 'credenciais' });
      return res.status(401).json({ ok: false, erro: 'credenciais' });
    }
    const acesso = await acessoAtivo(pool, user.id);
    if (!acesso || acesso.status !== 'ativo') {
      await registrarAuditoria(pool, { ip, email, evento: 'login', resultado: 'sem_acesso' });
      return res.status(403).json({ ok: false, erro: 'sem_acesso' });
    }
    if (acesso.papel === 'administrador') {
      const otp = await emitirOtp(pool, user.id, user.email);
      if (!otp.ok) {
        await registrarAuditoria(pool, { ip, email, evento: 'otp', resultado: otp.erro });
        return res.status(429).json({ ok: false, erro: otp.erro });
      }
      await provider.interactionResult(
        req,
        res,
        { meta: { chamelleon_otp: { usuario_id: String(user.id) } } },
        { mergeWithLastSubmission: false }
      );
      await registrarAuditoria(pool, { ip, email, evento: 'login', resultado: 'otp' });
      return res.json({
        ok: true,
        etapa: 'codigo',
        destino: mascaraEmail(user.email),
      });
    }
    const redirect = await provider.interactionResult(
      req,
      res,
      {
        login: {
          accountId: String(user.id),
          amr: ['pwd'],
        },
      },
      { mergeWithLastSubmission: true }
    );
    await registrarAuditoria(pool, { ip, email, evento: 'login', resultado: 'ok' });
    if (redirect) return res.json({ ok: true, redirect });
    return res.json({ ok: true, redirect: det.returnTo });
  });

  app.post('/hub-api/oidc/interacao/:uid/codigo', rateLimit('codes', 5, 15 * 60 * 1000), async (req, res) => {
    const provider = await getProvider(pool);
    if (!provider) return res.status(503).json({ ok: false, erro: 'interacao_expirada' });
    const det = await detalhes(provider, req, res);
    if (!det || det.uid !== req.params.uid) {
      return res.status(400).json({ ok: false, erro: 'interacao_expirada' });
    }
    const usuarioId = det.result?.meta?.chamelleon_otp?.usuario_id;
    if (!usuarioId) return res.status(400).json({ ok: false, erro: 'interacao_expirada' });
    const ip = ipDe(req);
    const user = await pool.query(`SELECT id, email FROM users WHERE id = $1`, [usuarioId]);
    const email = user.rows[0]?.email || '';
    const conferido = await conferirOtp(pool, usuarioId, req.body?.codigo);
    if (!conferido.ok) {
      await registrarAuditoria(pool, { ip, email, evento: 'otp', resultado: conferido.erro });
      const status = conferido.erro === 'bloqueado' ? 429 : 401;
      return res.status(status).json({ ok: false, erro: conferido.erro });
    }
    const redirect = await provider.interactionResult(
      req,
      res,
      {
        login: {
          accountId: String(usuarioId),
          amr: ['pwd', 'otp'],
        },
      },
      { mergeWithLastSubmission: false }
    );
    await registrarAuditoria(pool, { ip, email, evento: 'otp', resultado: 'ok' });
    if (redirect) return res.json({ ok: true, redirect });
    return res.json({ ok: true, redirect: det.returnTo });
  });

  app.post('/hub-api/oidc/interacao/:uid/reenviar', async (req, res) => {
    const provider = await getProvider(pool);
    if (!provider) return res.status(503).json({ ok: false, erro: 'interacao_expirada' });
    const det = await detalhes(provider, req, res);
    if (!det || det.uid !== req.params.uid) {
      return res.status(400).json({ ok: false, erro: 'interacao_expirada' });
    }
    const usuarioId = det.result?.meta?.chamelleon_otp?.usuario_id;
    if (!usuarioId) return res.status(400).json({ ok: false, erro: 'interacao_expirada' });
    const user = await pool.query(`SELECT id, email FROM users WHERE id = $1`, [usuarioId]);
    if (!user.rows[0]) return res.status(400).json({ ok: false, erro: 'interacao_expirada' });
    const otp = await emitirOtp(pool, user.rows[0].id, user.rows[0].email);
    if (!otp.ok) return res.status(429).json({ ok: false, erro: otp.erro });
    await registrarAuditoria(pool, {
      ip: ipDe(req),
      email: user.rows[0].email,
      evento: 'otp_reenvio',
      resultado: 'ok',
    });
    return res.json({ ok: true });
  });
}

module.exports = { registerInteracaoRoutes };
