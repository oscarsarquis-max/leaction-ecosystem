'use strict';

const { createRequireAdminAuth } = require('../../admin/auth');
const { hashPassword } = require('../../hub-auth');
const {
  emailNorm,
  validarEscopos,
  conferirEmpresas,
  conferirDemo,
  enriquecerEscopos,
} = require('./acessos');
const { buscarEmpresas } = require('./empresas');
const { emitirConvite, lerConvite, definirSenha } = require('./convite');
const { enfileirarEvento, ultimoEvento } = require('./eventos');
const { encerrarSessoesDaConta } = require('./provider');
const { oidcConfigured } = require('./segredos');
const { registerInteracaoRoutes } = require('./interacao');
const { getProvider } = require('./provider');

async function garantirUsuario(pool, email, nome) {
  const found = await pool.query(`SELECT id, email, full_name, password_hash FROM users WHERE email = $1`, [
    email,
  ]);
  if (found.rows[0]) return { user: found.rows[0], criado: false };
  const inserted = await pool.query(
    `INSERT INTO users (email, full_name, password_hash)
     VALUES ($1, $2, NULL)
     RETURNING id, email, full_name, password_hash`,
    [email, nome || email.split('@')[0]]
  );
  return { user: inserted.rows[0], criado: true };
}

async function payloadEvento(pool, usuarioId) {
  const res = await pool.query(
    `SELECT u.id, u.email, a.papel, a.escopos, a.acesso_versao, a.status
       FROM users u
       JOIN identidade_acessos a ON a.usuario_id = u.id AND a.sistema = 'chamelleon'
      WHERE u.id = $1`,
    [usuarioId]
  );
  const row = res.rows[0];
  if (!row) return null;
  return {
    sub: String(row.id),
    email: row.email,
    papel: row.papel,
    escopos: row.escopos || [],
    acesso_versao: Number(row.acesso_versao || 0),
    ocorrido_em: new Date().toISOString(),
    status: row.status,
  };
}

function registerContaRoutes(app, pool) {
  app.get('/hub-api/conta/convite/:token', async (req, res) => {
    const lido = await lerConvite(pool, req.params.token);
    if (!lido.ok) return res.status(400).json({ ok: false, erro: lido.erro });
    return res.json({ ok: true, email: lido.email });
  });

  app.post('/hub-api/conta/definir-senha', async (req, res) => {
    try {
      const result = await definirSenha(pool, req.body?.token, req.body?.senha, hashPassword);
      if (!result.ok) {
        const status = result.erro === 'senha_fraca' ? 400 : 400;
        return res.status(status).json({ ok: false, erro: result.erro });
      }
      return res.json({ ok: true });
    } catch (err) {
      console.error('definir-senha', err.message);
      return res.status(500).json({ ok: false, erro: 'invalido' });
    }
  });
}

function registerAcessosRoutes(app, pool, jwtSecret) {
  const requireAdmin = createRequireAdminAuth(jwtSecret);

  app.get('/api/identidade/chamelleon/empresas', requireAdmin, async (_req, res) => {
    const lista = await buscarEmpresas();
    if (!lista.ok) return res.status(502).json({ ok: false, erro: 'chamelleon_indisponivel' });
    return res.json(lista);
  });

  app.get('/api/identidade/chamelleon/acessos', requireAdmin, async (_req, res) => {
    const rows = await pool.query(
      `SELECT a.usuario_id, u.email, u.full_name AS nome, a.papel, a.escopos, a.status, a.atualizado_em
         FROM identidade_acessos a
         JOIN users u ON u.id = a.usuario_id
        WHERE a.sistema = 'chamelleon'
        ORDER BY u.email`
    );
    const acessos = [];
    for (const row of rows.rows) {
      acessos.push({
        usuario_id: String(row.usuario_id),
        email: row.email,
        nome: row.nome,
        papel: row.papel,
        escopos: row.escopos || [],
        status: row.status,
        atualizado_em: row.atualizado_em,
        ultimo_evento: await ultimoEvento(pool, row.usuario_id),
      });
    }
    return res.json({ ok: true, acessos });
  });

  app.put('/api/identidade/chamelleon/acessos', requireAdmin, async (req, res) => {
    const email = emailNorm(req.body?.email);
    const nome = String(req.body?.nome || '').trim();
    const papel = String(req.body?.papel || '').trim();
    if (!email.includes('@')) return res.status(400).json({ ok: false, erro: 'email_invalido' });
    const escoposIn = Array.isArray(req.body?.escopos) ? req.body.escopos : [];
    const valid = validarEscopos(papel, escoposIn);
    if (!valid.ok) return res.status(400).json({ ok: false, erro: valid.erro });

    const lista = await buscarEmpresas();
    if (!lista.ok) return res.status(502).json({ ok: false, erro: 'chamelleon_indisponivel' });
    const idsOk = conferirEmpresas(valid.escopos, lista.empresas);
    if (!idsOk.ok) return res.status(400).json({ ok: false, erro: idsOk.erro });
    const demoOk = conferirDemo(email, valid.escopos, lista.empresas);
    if (!demoOk.ok) return res.status(400).json({ ok: false, erro: demoOk.erro });

    const escopos = enriquecerEscopos(valid.escopos, lista.empresas);
    const { user, criado } = await garantirUsuario(pool, email, nome);
    const atual = await pool.query(
      `SELECT status, acesso_versao FROM identidade_acessos
        WHERE usuario_id = $1 AND sistema = 'chamelleon'`,
      [user.id]
    );
    const existia = atual.rows[0];
    const versao = existia ? Number(existia.acesso_versao || 0) + 1 : 1;
    const status = user.password_hash ? 'ativo' : 'convidado';
    await pool.query(
      `INSERT INTO identidade_acessos
         (usuario_id, sistema, papel, escopos, status, acesso_versao, atualizado_em, atualizado_por)
       VALUES ($1, 'chamelleon', $2, $3::jsonb, $4, $5, NOW(), $6)
       ON CONFLICT (usuario_id, sistema) DO UPDATE SET
         papel = EXCLUDED.papel,
         escopos = EXCLUDED.escopos,
         status = EXCLUDED.status,
         acesso_versao = EXCLUDED.acesso_versao,
         atualizado_em = NOW(),
         atualizado_por = EXCLUDED.atualizado_por`,
      [user.id, papel, JSON.stringify(escopos), status, versao, req.admin?.email || null]
    );

    let conviteEnviado = false;
    if (!user.password_hash) {
      await emitirConvite(pool, user.id, email);
      conviteEnviado = true;
    }

    const evento = !existia || existia.status === 'revogado' ? 'acesso.concedido' : 'acesso.alterado';
    const payload = await payloadEvento(pool, user.id);
    await enfileirarEvento(pool, { usuarioId: user.id, eventType: evento, payload });

    return res.json({
      ok: true,
      acesso: {
        usuario_id: String(user.id),
        email,
        nome: user.full_name,
        papel,
        escopos,
        status,
      },
      convite_enviado: conviteEnviado,
      criado,
    });
  });

  app.delete('/api/identidade/chamelleon/acessos/:usuario_id', requireAdmin, async (req, res) => {
    const usuarioId = req.params.usuario_id;
    const atual = await pool.query(
      `SELECT acesso_versao FROM identidade_acessos
        WHERE usuario_id = $1 AND sistema = 'chamelleon'`,
      [usuarioId]
    );
    if (!atual.rows[0]) return res.status(404).json({ ok: false, erro: 'nao_encontrado' });
    const versao = Number(atual.rows[0].acesso_versao || 0) + 1;
    await pool.query(
      `UPDATE identidade_acessos
          SET status = 'revogado', acesso_versao = $2, atualizado_em = NOW(), atualizado_por = $3
        WHERE usuario_id = $1 AND sistema = 'chamelleon'`,
      [usuarioId, versao, req.admin?.email || null]
    );
    const payload = await payloadEvento(pool, usuarioId);
    await enfileirarEvento(pool, {
      usuarioId,
      eventType: 'acesso.revogado',
      payload,
    });
    await encerrarSessoesDaConta(pool, usuarioId);
    return res.json({ ok: true });
  });

  app.post('/api/identidade/chamelleon/acessos/:usuario_id/convite', requireAdmin, async (req, res) => {
    const user = await pool.query(`SELECT id, email FROM users WHERE id = $1`, [req.params.usuario_id]);
    if (!user.rows[0]) return res.status(404).json({ ok: false, erro: 'nao_encontrado' });
    await emitirConvite(pool, user.rows[0].id, user.rows[0].email);
    return res.json({ ok: true });
  });
}

function registerOidcHub(app, pool, { jwtSecret }) {
  app.set('trust proxy', 1);
  // O Next encaminha /hub-api/:path para /:path. O issuer público inclui /hub-api/oidc.
  app.use((req, _res, next) => {
    const precisaPrefixo =
      req.url === '/oidc' ||
      req.url.startsWith('/oidc/') ||
      req.url.startsWith('/oidc?') ||
      req.url === '/conta' ||
      req.url.startsWith('/conta/') ||
      req.url.startsWith('/conta?');
    if (precisaPrefixo) {
      req.url = `/hub-api${req.url}`;
      if (typeof req.originalUrl === 'string' && !req.originalUrl.startsWith('/hub-api/')) {
        req.originalUrl = `/hub-api${req.originalUrl}`;
      }
    }
    next();
  });
  registerContaRoutes(app, pool);
  registerAcessosRoutes(app, pool, jwtSecret);
  registerInteracaoRoutes(app, pool);

  app.use('/hub-api/oidc', async (req, res, next) => {
    if (req.path.startsWith('/interacao')) return next();
    if (!oidcConfigured()) {
      return res.status(503).json({ ok: false, erro: 'oidc_desligado' });
    }
    const provider = await getProvider(pool);
    if (!provider) return res.status(503).json({ ok: false, erro: 'oidc_desligado' });
    return provider.callback()(req, res, next);
  });
}

module.exports = { registerOidcHub, garantirUsuario, payloadEvento };
