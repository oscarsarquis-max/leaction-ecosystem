'use strict';

const { hashToken, randomOtp } = require('./segredos');
const { enviarCodigoAdmin } = require('./mail');

const OTP_MS = 10 * 60 * 1000;
const MAX_TENTATIVAS = 5;
const BLOQUEIO_MS = 15 * 60 * 1000;

async function emitirOtp(pool, usuarioId, email) {
  const atual = await pool.query(`SELECT bloqueado_ate FROM identidade_otp WHERE usuario_id = $1`, [
    usuarioId,
  ]);
  const bloqueado = atual.rows[0]?.bloqueado_ate;
  if (bloqueado && new Date(bloqueado).getTime() > Date.now()) {
    return { ok: false, erro: 'bloqueado' };
  }
  const codigo = randomOtp();
  const expira = new Date(Date.now() + OTP_MS);
  await pool.query(
    `INSERT INTO identidade_otp (usuario_id, codigo_hash, expira_em, tentativas, bloqueado_ate, atualizado_em)
     VALUES ($1, $2, $3, 0, NULL, NOW())
     ON CONFLICT (usuario_id) DO UPDATE SET
       codigo_hash = EXCLUDED.codigo_hash,
       expira_em = EXCLUDED.expira_em,
       tentativas = 0,
       bloqueado_ate = NULL,
       atualizado_em = NOW()`,
    [usuarioId, hashToken(codigo), expira.toISOString()]
  );
  await enviarCodigoAdmin(email, codigo);
  return { ok: true };
}

async function conferirOtp(pool, usuarioId, codigo) {
  const res = await pool.query(
    `SELECT codigo_hash, expira_em, tentativas, bloqueado_ate
       FROM identidade_otp WHERE usuario_id = $1`,
    [usuarioId]
  );
  const row = res.rows[0];
  if (!row) return { ok: false, erro: 'codigo_invalido' };
  if (row.bloqueado_ate && new Date(row.bloqueado_ate).getTime() > Date.now()) {
    return { ok: false, erro: 'bloqueado' };
  }
  if (new Date(row.expira_em).getTime() <= Date.now()) {
    return { ok: false, erro: 'expirado' };
  }
  if (hashToken(String(codigo || '').trim()) !== row.codigo_hash) {
    const tentativas = Number(row.tentativas || 0) + 1;
    if (tentativas >= MAX_TENTATIVAS) {
      await pool.query(
        `UPDATE identidade_otp
            SET tentativas = $2, bloqueado_ate = $3, atualizado_em = NOW()
          WHERE usuario_id = $1`,
        [usuarioId, tentativas, new Date(Date.now() + BLOQUEIO_MS).toISOString()]
      );
      return { ok: false, erro: 'bloqueado' };
    }
    await pool.query(
      `UPDATE identidade_otp SET tentativas = $2, atualizado_em = NOW() WHERE usuario_id = $1`,
      [usuarioId, tentativas]
    );
    return { ok: false, erro: 'codigo_invalido' };
  }
  await pool.query(`DELETE FROM identidade_otp WHERE usuario_id = $1`, [usuarioId]);
  return { ok: true };
}

module.exports = { emitirOtp, conferirOtp, OTP_MS, MAX_TENTATIVAS };
