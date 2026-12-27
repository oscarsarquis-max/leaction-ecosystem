'use strict';

async function registrarAuditoria(pool, { ip, email, evento, resultado }) {
  await pool.query(
    `INSERT INTO identidade_auditoria (ip, email, evento, resultado)
     VALUES ($1, $2, $3, $4)`,
    [ip || null, email || null, evento, resultado]
  );
}

async function contarJanela(pool, chave, minutos, teto) {
  const janela = new Date(Math.floor(Date.now() / (minutos * 60 * 1000)) * minutos * 60 * 1000);
  const res = await pool.query(
    `INSERT INTO identidade_limites (chave, janela_ini, contagem)
     VALUES ($1, $2, 1)
     ON CONFLICT (chave, janela_ini)
     DO UPDATE SET contagem = identidade_limites.contagem + 1
     RETURNING contagem`,
    [chave, janela.toISOString()]
  );
  const n = Number(res.rows[0]?.contagem || 0);
  return n > teto;
}

async function limiteLogin(pool, ip, email) {
  const ipExcedeu = await contarJanela(pool, `ip:${ip || 'desconhecido'}`, 15, 10);
  const emailExcedeu = email
    ? await contarJanela(pool, `email:${String(email).toLowerCase()}`, 15, 5)
    : false;
  return ipExcedeu || emailExcedeu;
}

module.exports = { registrarAuditoria, limiteLogin, contarJanela };
