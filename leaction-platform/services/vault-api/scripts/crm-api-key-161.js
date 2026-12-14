'use strict';

/**
 * Cria a credencial de leitura do Muse no cofre e só então grava o hash no Hub.
 * Não imprime o segredo. Roda no servidor: node scripts/crm-api-key-161.js
 */

const crypto = require('crypto');
const path = require('path');

const SISTEMA = 'actionhub';
const TIPO = 'crm-api/agente-conteudo';
const APP_ID = 'agente-conteudo';

function carregarEnv() {
  const fs = require('fs');
  const arquivos = [
    path.join(__dirname, '..', '.env'),
    path.join(__dirname, '..', '..', '..', '.env'),
  ];
  for (const arquivo of arquivos) {
    if (!fs.existsSync(arquivo)) continue;
    const texto = fs.readFileSync(arquivo, 'utf8');
    for (const linha of texto.split(/\r?\n/)) {
      const m = linha.match(/^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)\s*$/);
      if (!m || m[1].startsWith('#')) continue;
      if (process.env[m[1]]) continue;
      let valor = m[2];
      if ((valor.startsWith('"') && valor.endsWith('"')) || (valor.startsWith("'") && valor.endsWith("'"))) {
        valor = valor.slice(1, -1);
      }
      process.env[m[1]] = valor;
    }
  }
}

function saidaPublica(row) {
  return {
    app_id: row.app_id,
    id: row.id,
    versao: row.versao,
    sistema: row.sistema,
    tipo: row.tipo,
    criado_em: row.criado_em,
    pendente: Boolean(row.pendente),
  };
}

async function executar(deps) {
  const vaultPool = deps.vaultPool;
  const hubPool = deps.hubPool;
  const encryptPlaintext = deps.encryptPlaintext;
  const resolveMasterKey = deps.resolveMasterKey;
  const randomBytes = deps.randomBytes || crypto.randomBytes;
  await vaultPool.query('SELECT 1');
  await hubPool.query('SELECT 1');
  resolveMasterKey();

  const segredo = randomBytes(32).toString('base64url');
  const hash = crypto.createHash('sha256').update(segredo, 'utf8').digest('hex');
  const cifrado = encryptPlaintext(segredo);

  const previa = await vaultPool.query(
    `SELECT COALESCE(MAX(versao), 0)::int AS versao
       FROM secrets
      WHERE sistema = $1 AND tipo = $2`,
    [SISTEMA, TIPO]
  );
  const versao = Number(previa.rows[0] && previa.rows[0].versao) + 1;
  let inserted;
  try {
    inserted = await vaultPool.query(
      `INSERT INTO secrets (sistema, tipo, valor_cifrado, versao, status, atualizado_por)
       VALUES ($1, $2, $3, $4, 'pendente_aplicacao', 'script-161')
       RETURNING id, versao, criado_em`,
      [SISTEMA, TIPO, cifrado, versao]
    );
    await vaultPool.query(
      `INSERT INTO secrets_audit_log (secret_id, acao, ator, detalhe)
       VALUES ($1, 'criado', 'script-161', $2::jsonb)`,
      [inserted.rows[0].id, JSON.stringify({ sistema: SISTEMA, tipo: TIPO, versao, app_id: APP_ID })]
    );
  } catch (err) {
    err.fase = 'cofre';
    throw err;
  }

  const id = inserted.rows[0].id;
  try {
    const upd = await hubPool.query(
      `UPDATE app_registry
          SET read_secret_hash = $1,
              read_secret_algo = 'sha256',
              read_secret_version = $2,
              read_secret_rotated_at = NOW()
        WHERE app_id = $3
        RETURNING app_id, read_secret_hash`,
      [hash, String(versao), APP_ID]
    );
    if (!upd.rows[0] || upd.rows[0].read_secret_hash !== hash) {
      const err = new Error('hub_nao_conferido');
      err.fase = 'hub';
      throw err;
    }
  } catch (err) {
    return saidaPublica({
      app_id: APP_ID,
      id,
      versao,
      sistema: SISTEMA,
      tipo: TIPO,
      criado_em: inserted.rows[0].criado_em,
      pendente: true,
    });
  }

  await vaultPool.query(
    `UPDATE secrets
        SET status = 'revogado', atualizado_em = NOW(), atualizado_por = 'script-161'
      WHERE sistema = $1 AND tipo = $2 AND id <> $3 AND status = 'ativo'`,
    [SISTEMA, TIPO, id]
  );
  await vaultPool.query(
    `UPDATE secrets
        SET status = 'ativo', atualizado_em = NOW(), atualizado_por = 'script-161'
      WHERE id = $1`,
    [id]
  );
  await vaultPool.query(
    `INSERT INTO secrets_audit_log (secret_id, acao, ator, detalhe)
     VALUES ($1, 'rotacionado', 'script-161', $2::jsonb)`,
    [id, JSON.stringify({ sistema: SISTEMA, tipo: TIPO, versao, app_id: APP_ID })]
  );
  return saidaPublica({
    app_id: APP_ID,
    id,
    versao,
    sistema: SISTEMA,
    tipo: TIPO,
    criado_em: inserted.rows[0].criado_em,
    pendente: false,
  });
}

async function main() {
  carregarEnv();
  const { createPool } = require('../lib/db');
  const { encryptPlaintext, resolveMasterKey } = require('../lib/crypto');
  const { Pool } = require('pg');
  const hubUrl = String(process.env.DATABASE_URL || '').trim();
  if (!hubUrl || !/leaction_hub/i.test(hubUrl)) {
    console.error('[crm-api-key-161] parada hub');
    process.exit(1);
  }
  const vaultPool = createPool();
  const hubPool = new Pool({ connectionString: hubUrl });
  try {
    const out = await executar({ vaultPool, hubPool, encryptPlaintext, resolveMasterKey });
    console.log(JSON.stringify(saidaPublica(out)));
    process.exit(out.pendente ? 2 : 0);
  } catch (err) {
    console.error('[crm-api-key-161] parada', err.fase || 'cofre', err.code || '');
    process.exit(1);
  } finally {
    await vaultPool.end().catch(() => {});
    await hubPool.end().catch(() => {});
  }
}

module.exports = { executar, saidaPublica, SISTEMA, TIPO, APP_ID };

if (require.main === module) {
  main();
}
