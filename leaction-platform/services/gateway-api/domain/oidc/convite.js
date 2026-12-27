'use strict';

const { hashToken, randomToken, publicHub } = require('./segredos');
const { enviarConvite } = require('./mail');

const VALIDADE_MS = 48 * 60 * 60 * 1000;

async function emitirConvite(pool, usuarioId, email) {
  const token = randomToken(32);
  const tokenHash = hashToken(token);
  const expira = new Date(Date.now() + VALIDADE_MS);
  await pool.query(
    `UPDATE identidade_convites SET usado_em = NOW()
      WHERE usuario_id = $1 AND usado_em IS NULL`,
    [usuarioId]
  );
  await pool.query(
    `INSERT INTO identidade_convites (usuario_id, token_hash, expira_em)
     VALUES ($1, $2, $3)`,
    [usuarioId, tokenHash, expira.toISOString()]
  );
  const link = `${publicHub()}/entrar/definir-senha?token=${encodeURIComponent(token)}`;
  await enviarConvite(email, link);
  return { ok: true };
}

async function lerConvite(pool, token) {
  const tokenHash = hashToken(token);
  const res = await pool.query(
    `SELECT c.id, c.usuario_id, c.expira_em, c.usado_em, u.email
       FROM identidade_convites c
       JOIN users u ON u.id = c.usuario_id
      WHERE c.token_hash = $1
      LIMIT 1`,
    [tokenHash]
  );
  const row = res.rows[0];
  if (!row) return { ok: false, erro: 'invalido' };
  if (row.usado_em) return { ok: false, erro: 'usado' };
  if (new Date(row.expira_em).getTime() <= Date.now()) return { ok: false, erro: 'expirado' };
  return { ok: true, email: row.email, convite: row };
}

async function definirSenha(pool, token, senha, hashPassword) {
  if (String(senha || '').length < 10) return { ok: false, erro: 'senha_fraca' };
  const lido = await lerConvite(pool, token);
  if (!lido.ok) return lido;
  const passwordHash = hashPassword(senha);
  const client = await pool.connect();
  try {
    await client.query('BEGIN');
    const marcado = await client.query(
      `UPDATE identidade_convites
          SET usado_em = NOW()
        WHERE id = $1 AND usado_em IS NULL
        RETURNING usuario_id`,
      [lido.convite.id]
    );
    if (!marcado.rows.length) {
      await client.query('ROLLBACK');
      return { ok: false, erro: 'usado' };
    }
    await client.query(`UPDATE users SET password_hash = $2 WHERE id = $1`, [
      lido.convite.usuario_id,
      passwordHash,
    ]);
    await client.query(
      `UPDATE identidade_acessos
          SET status = 'ativo', atualizado_em = NOW()
        WHERE usuario_id = $1 AND sistema = 'chamelleon' AND status = 'convidado'`,
      [lido.convite.usuario_id]
    );
    await client.query('COMMIT');
    return { ok: true };
  } catch (err) {
    await client.query('ROLLBACK').catch(() => {});
    throw err;
  } finally {
    client.release();
  }
}

module.exports = { emitirConvite, lerConvite, definirSenha, VALIDADE_MS };
