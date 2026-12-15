'use strict';

/**
 * Credencial de leitura do Muse em fases (161-B).
 * O segredo nasce só no cofre local. O servidor grava apenas o hash.
 * Nenhuma fase imprime o segredo.
 *
 *   node scripts/crm-api-key-161.js --fase cofre
 *   node scripts/crm-api-key-161.js --fase sincronizar
 *   node scripts/crm-api-key-161.js --fase hub --hash <hex> --versao <n>
 *   node scripts/crm-api-key-161.js --fase ativar --id <id>
 *   node scripts/crm-api-key-161.js --fase provar
 */

const crypto = require('crypto');
const fs = require('fs');
const path = require('path');
const https = require('https');

const SISTEMA = 'actionhub';
const TIPO = 'crm-api/agente-conteudo';
const APP_ID = 'agente-conteudo';
const API_HOST = 'api.actionhub.com.br';

function lerEnvArquivo(arquivo) {
  if (!arquivo || !fs.existsSync(arquivo)) return;
  const texto = fs.readFileSync(arquivo, 'utf8');
  for (const linha of texto.split(/\r?\n/)) {
    const m = linha.match(/^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)\s*$/);
    if (!m || process.env[m[1]]) continue;
    let valor = m[2];
    if ((valor.startsWith('"') && valor.endsWith('"')) || (valor.startsWith("'") && valor.endsWith("'"))) {
      valor = valor.slice(1, -1);
    }
    process.env[m[1]] = valor;
  }
}

function carregarEnv(fase) {
  if (fase === 'hub') {
    lerEnvArquivo(path.join(__dirname, '..', '..', '..', '.env'));
    return;
  }
  lerEnvArquivo(path.join(__dirname, '..', '.env'));
  const noCwd = path.join(process.cwd(), '.env');
  if (path.resolve(noCwd) !== path.resolve(path.join(__dirname, '..', '.env'))) {
    lerEnvArquivo(noCwd);
  }
}

function carregarPg() {
  const candidatos = [
    'pg',
    path.join(__dirname, '..', 'node_modules', 'pg'),
    path.join(__dirname, '..', '..', 'gateway-api', 'node_modules', 'pg'),
  ];
  for (const candidato of candidatos) {
    try {
      return require(candidato);
    } catch (err) {
      if (err.code !== 'MODULE_NOT_FOUND') throw err;
    }
  }
  const err = new Error('pg_ausente');
  err.code = 'pg_ausente';
  throw err;
}

function stripSslMode(url) {
  return String(url || '')
    .replace(/([?&])sslmode=[^&]*/gi, '$1')
    .replace(/\?&/, '?')
    .replace(/[?&]$/, '');
}

function poolHub(connectionString) {
  const { Pool } = carregarPg();
  if (/localhost|127\.0\.0\.1/i.test(connectionString)) {
    return new Pool({ connectionString });
  }
  return new Pool({
    connectionString: stripSslMode(connectionString),
    ssl: { rejectUnauthorized: false },
  });
}

function hashHex(segredo) {
  return crypto.createHash('sha256').update(String(segredo), 'utf8').digest('hex');
}

function hashValido(valor) {
  return /^[0-9a-f]{64}$/.test(String(valor || ''));
}

async function faseCofre(deps) {
  const vaultPool = deps.vaultPool;
  const encryptPlaintext = deps.encryptPlaintext;
  const resolveMasterKey = deps.resolveMasterKey;
  const randomBytes = deps.randomBytes || crypto.randomBytes;
  await vaultPool.query('SELECT 1');
  resolveMasterKey();

  const segredo = randomBytes(32).toString('base64url');
  const hash = hashHex(segredo);
  const cifrado = encryptPlaintext(segredo);
  const previa = await vaultPool.query(
    `SELECT COALESCE(MAX(versao), 0)::int AS versao
       FROM secrets
      WHERE sistema = $1 AND tipo = $2`,
    [SISTEMA, TIPO]
  );
  const versao = Number(previa.rows[0] && previa.rows[0].versao) + 1;

  await vaultPool.query('BEGIN');
  try {
    const inserted = await vaultPool.query(
      `INSERT INTO secrets (sistema, tipo, valor_cifrado, versao, status, atualizado_por)
       VALUES ($1, $2, $3, $4, 'pendente_aplicacao', 'script-161')
       RETURNING id, versao`,
      [SISTEMA, TIPO, cifrado, versao]
    );
    await vaultPool.query(
      `INSERT INTO secrets_audit_log (secret_id, acao, ator, detalhe)
       VALUES ($1, 'criado', 'script-161', $2::jsonb)`,
      [inserted.rows[0].id, JSON.stringify({ sistema: SISTEMA, tipo: TIPO, versao, app_id: APP_ID })]
    );
    await vaultPool.query('COMMIT');
    return {
      id: inserted.rows[0].id,
      versao: Number(inserted.rows[0].versao),
      hash_sha256: hash,
    };
  } catch (err) {
    await vaultPool.query('ROLLBACK').catch(() => {});
    err.fase = 'cofre';
    throw err;
  }
}

async function faseSincronizar(deps) {
  await deps.vaultPool.query('SELECT 1');
  deps.resolveMasterKey();
  const found = await deps.vaultPool.query(
    `SELECT id, versao, status, valor_cifrado
       FROM secrets
      WHERE sistema = $1 AND tipo = $2
        AND status IN ('ativo', 'pendente_aplicacao')
      ORDER BY versao DESC
      LIMIT 1`,
    [SISTEMA, TIPO]
  );
  const row = found.rows[0];
  if (!row) {
    const err = new Error('sem_versao');
    err.code = 'sem_versao';
    throw err;
  }
  const segredo = deps.decryptBuffer(row.valor_cifrado);
  return {
    id: row.id,
    versao: Number(row.versao),
    status: row.status,
    hash_sha256: hashHex(segredo),
  };
}

async function faseHub(deps) {
  const hash = String(deps.hash || '').trim();
  const versao = String(deps.versao || '').trim();
  if (!hashValido(hash)) {
    const err = new Error('hash_invalido');
    err.code = 'hash_invalido';
    throw err;
  }
  if (!/^[1-9][0-9]{0,8}$/.test(versao)) {
    const err = new Error('versao_invalida');
    err.code = 'versao_invalida';
    throw err;
  }
  await deps.hubPool.query('SELECT 1');
  const upd = await deps.hubPool.query(
    `UPDATE app_registry
        SET read_secret_hash = $1,
            read_secret_algo = 'sha256',
            read_secret_version = $2,
            read_secret_rotated_at = NOW()
      WHERE app_id = $3
        AND active IS TRUE
      RETURNING app_id, read_secret_version, (read_secret_hash = $1) AS conferido`,
    [hash, versao, APP_ID]
  );
  const row = upd.rows[0];
  if (!row || row.conferido !== true || String(row.read_secret_version) !== versao) {
    const err = new Error('hub_nao_conferido');
    err.code = 'hub_nao_conferido';
    throw err;
  }
  return { app_id: APP_ID, versao: Number(versao), hash_gravado: true, algo: 'sha256' };
}

async function faseAtivar(deps) {
  const id = Number(deps.id);
  if (!Number.isInteger(id) || id <= 0) {
    const err = new Error('id_invalido');
    err.code = 'id_invalido';
    throw err;
  }
  await deps.vaultPool.query('SELECT 1');
  const found = await deps.vaultPool.query(
    `SELECT id, versao, status, sistema, tipo
       FROM secrets
      WHERE id = $1`,
    [id]
  );
  const row = found.rows[0];
  if (!row || row.sistema !== SISTEMA || row.tipo !== TIPO) {
    const err = new Error('segredo_nao_encontrado');
    err.code = 'segredo_nao_encontrado';
    throw err;
  }
  if (row.status === 'revogado') {
    const err = new Error('versao_revogada');
    err.code = 'versao_revogada';
    throw err;
  }

  await deps.vaultPool.query('BEGIN');
  try {
    const revogados = await deps.vaultPool.query(
      `UPDATE secrets
          SET status = 'revogado', atualizado_em = NOW(), atualizado_por = 'script-161'
        WHERE sistema = $1 AND tipo = $2 AND id <> $3 AND status = 'ativo'
        RETURNING id`,
      [SISTEMA, TIPO, id]
    );
    for (const anterior of revogados.rows) {
      await deps.vaultPool.query(
        `INSERT INTO secrets_audit_log (secret_id, acao, ator, detalhe)
         VALUES ($1, 'revogado', 'script-161', $2::jsonb)`,
        [anterior.id, JSON.stringify({ sistema: SISTEMA, tipo: TIPO, substituido_por: id })]
      );
    }
    if (row.status !== 'ativo') {
      await deps.vaultPool.query(
        `UPDATE secrets
            SET status = 'ativo', atualizado_em = NOW(), atualizado_por = 'script-161'
          WHERE id = $1`,
        [id]
      );
      await deps.vaultPool.query(
        `INSERT INTO secrets_audit_log (secret_id, acao, ator, detalhe)
         VALUES ($1, 'rotacionado', 'script-161', $2::jsonb)`,
        [id, JSON.stringify({ sistema: SISTEMA, tipo: TIPO, versao: row.versao, app_id: APP_ID })]
      );
    }
    await deps.vaultPool.query('COMMIT');
  } catch (err) {
    await deps.vaultPool.query('ROLLBACK').catch(() => {});
    err.fase = 'ativar';
    throw err;
  }
  return {
    id,
    versao: Number(row.versao),
    status: 'ativo',
    sistema: SISTEMA,
    tipo: TIPO,
  };
}

function pedirProducao(rota, segredo) {
  return new Promise((resolve, reject) => {
    const req = https.request({
      hostname: API_HOST,
      path: rota,
      method: 'GET',
      headers: {
        'x-app-id': APP_ID,
        'x-app-secret': segredo,
      },
      timeout: 20000,
    }, (res) => {
      const chunks = [];
      res.on('data', (parte) => chunks.push(parte));
      res.on('end', () => {
        resolve({ status: res.statusCode, texto: Buffer.concat(chunks).toString('utf8') });
      });
    });
    req.on('error', reject);
    req.on('timeout', () => {
      req.destroy(Object.assign(new Error('timeout'), { code: 'timeout' }));
    });
    req.end();
  });
}

function imprimirCorpo(status, texto, segredo) {
  console.log('HTTP', status);
  if (segredo && texto.includes(segredo)) {
    console.log('{"recusado":true}');
    return;
  }
  try {
    console.log(JSON.stringify(JSON.parse(texto), null, 2));
  } catch (err) {
    console.log('{"corpo":"nao_json"}');
  }
}

async function faseProvar(deps) {
  await deps.vaultPool.query('SELECT 1');
  deps.resolveMasterKey();
  const found = await deps.vaultPool.query(
    `SELECT id, versao, valor_cifrado
       FROM secrets
      WHERE sistema = $1 AND tipo = $2 AND status = 'ativo'
      ORDER BY versao DESC
      LIMIT 1`,
    [SISTEMA, TIPO]
  );
  const row = found.rows[0];
  if (!row) {
    const err = new Error('sem_versao_ativa');
    err.code = 'sem_versao_ativa';
    throw err;
  }
  const segredo = deps.decryptBuffer(row.valor_cifrado);
  const rotas = [
    '/api/crm/leitura/v1/status',
    '/api/crm/leitura/v1/qualidade',
    '/api/crm/leitura/v1/pecas?ambiente=teste',
    '/api/crm/leitura/v1/pecas/p154teste/funil',
    '/api/crm/leitura/v1/pecas/p154teste/funil?ambiente=teste',
    '/api/crm/leitura/v1/campanhas?ambiente=teste',
    '/api/crm/leitura/v1/canais',
  ];
  for (const rota of rotas) {
    console.log('ROTA', rota);
    const resposta = await pedirProducao(rota, segredo);
    imprimirCorpo(resposta.status, resposta.texto, segredo);
  }
  let errado = crypto.randomBytes(32).toString('base64url');
  if (errado === segredo) errado = crypto.randomBytes(32).toString('base64url');
  console.log('ROTA', '/api/crm/leitura/v1/status segredo_errado');
  const ruim = await pedirProducao('/api/crm/leitura/v1/status', errado);
  imprimirCorpo(ruim.status, ruim.texto, segredo);
  return { id: row.id, versao: Number(row.versao), prova_status_errado: ruim.status };
}

function lerArgs(argv) {
  const out = { fase: '', hash: '', versao: '', id: '' };
  for (let i = 2; i < argv.length; i += 1) {
    const arg = argv[i];
    const valor = argv[i + 1];
    if (arg === '--fase') out.fase = valor;
    else if (arg === '--hash') out.hash = valor;
    else if (arg === '--versao') out.versao = valor;
    else if (arg === '--id') out.id = valor;
    else {
      const err = new Error('argumento_desconhecido');
      err.code = 'argumento_desconhecido';
      throw err;
    }
    i += 1;
    if (valor == null) {
      const err = new Error('argumento_incompleto');
      err.code = 'argumento_incompleto';
      throw err;
    }
  }
  return out;
}

async function main() {
  const args = lerArgs(process.argv);
  if (!['cofre', 'sincronizar', 'hub', 'ativar', 'provar'].includes(args.fase)) {
    console.error('[crm-api-key-161] parada fase');
    process.exit(1);
  }
  carregarEnv(args.fase);

  if (args.fase === 'hub') {
    const hubUrl = String(process.env.DATABASE_URL || '').trim();
    if (!hubUrl || !/leaction_hub/i.test(hubUrl)) {
      console.error('[crm-api-key-161] parada hub');
      process.exit(1);
    }
    const hubPool = poolHub(hubUrl);
    try {
      const out = await faseHub({ hubPool, hash: args.hash, versao: args.versao });
      console.log(JSON.stringify({ app_id: out.app_id, versao: out.versao, hash_gravado: out.hash_gravado, algo: out.algo }));
    } finally {
      await hubPool.end().catch(() => {});
    }
    return;
  }

  const { createPool } = require('../lib/db');
  const { encryptPlaintext, decryptBuffer, resolveMasterKey } = require('../lib/crypto');
  const vaultPool = createPool();
  try {
    if (args.fase === 'cofre') {
      const out = await faseCofre({ vaultPool, encryptPlaintext, resolveMasterKey });
      console.log(JSON.stringify({ id: out.id, versao: out.versao, hash_sha256: out.hash_sha256 }));
      return;
    }
    if (args.fase === 'sincronizar') {
      const out = await faseSincronizar({ vaultPool, decryptBuffer, resolveMasterKey });
      console.log(JSON.stringify({
        id: out.id,
        versao: out.versao,
        status: out.status,
        hash_sha256: out.hash_sha256,
      }));
      return;
    }
    if (args.fase === 'ativar') {
      const out = await faseAtivar({ vaultPool, id: args.id });
      console.log(JSON.stringify(out));
      return;
    }
    await faseProvar({ vaultPool, decryptBuffer, resolveMasterKey });
  } finally {
    await vaultPool.end().catch(() => {});
  }
}

module.exports = {
  faseCofre,
  faseSincronizar,
  faseHub,
  faseAtivar,
  executar: faseCofre,
  hashValido,
  SISTEMA,
  TIPO,
  APP_ID,
};

if (require.main === module) {
  main().catch((err) => {
    console.error('[crm-api-key-161] parada', err.fase || err.code || 'cofre');
    process.exit(1);
  });
}
