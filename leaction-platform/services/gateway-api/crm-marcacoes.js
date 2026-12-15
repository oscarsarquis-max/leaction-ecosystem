'use strict';

/**
 * 154/157 — marcações teste / homologação / interno do Sponge.
 * Precedência: marcação de usuário vence a de instituição.
 * Sessão anônima (sem usuário e sem instituição) = real.
 */

const SEED_INSTITUICOES_TESTE = [
  {
    ref: '3fa7aff7-4bd1-4e7f-ae64-76d5eb781e50',
    motivo: 'Escola Teste — homologação/smokes fora das métricas',
  },
  {
    ref: '736c53fc-2f3a-41aa-9a6b-fd642da6d1dc',
    motivo: 'Escola Verificacao Unlock — resíduo de teste',
  },
  {
    ref: 'a1111111-1111-4111-8111-111111111111',
    motivo: 'Colégio Horizonte Inovador — seed de teste',
  },
];

/** Contas inove4us marcadas is_test (154 + 157). ref = id_clie. */
const SEED_USUARIOS_TESTE = [
  { ref: '13', motivo: 'regex example.com smoke' },
  { ref: '14', motivo: 'regex example.com code smoke' },
  { ref: '16', motivo: 'inovador@inove4us.com.br (is_test)' },
  { ref: '4', motivo: 'cliente.demo.maria@leaction.com.br (157)' },
  { ref: '15', motivo: 'dev@leaction.com.br (157)' },
  { ref: '20', motivo: 'hoimologador@leaction.com.br typo (157)' },
  { ref: '999', motivo: 'sandbox999@leaction.com.br (157)' },
];

const SEED_HOMOLOGACAO = [
  {
    sistema_origem: 'inove4us',
    tipo: 'usuario',
    ref: '21',
    motivo: 'homologador@leaction.com.br — testes funcionais externos',
  },
  {
    sistema_origem: 'recipes',
    tipo: 'usuario',
    ref: '0c832ccd-3d83-4197-9a88-40d22cff8516',
    motivo: 'homologador@leaction.com.br — loja demo do Recipes',
  },
];

/** Contas Recipes que não entram na visão produtiva (162). */
const SEED_CONTAS_RECIPES = [
  {
    sistema_origem: 'recipes',
    tipo: 'instituicao',
    ref: '1144820b-90aa-4790-a108-9874206739c9',
    categoria: 'teste',
    motivo: 'Teste de Pagamento',
  },
  {
    sistema_origem: 'recipes',
    tipo: 'instituicao',
    ref: 'c7ed9901-9817-4448-bc98-2fd56e0e9f36',
    categoria: 'teste',
    motivo: 'Padaria Modelo (demonstração)',
  },
  {
    sistema_origem: 'recipes',
    tipo: 'instituicao',
    ref: '849dfd4a-1613-4474-8b3a-586f95e794ab',
    categoria: 'interno',
    motivo: 'Loja de Pães – Boulangerie — conta interna',
  },
  {
    sistema_origem: 'recipo',
    tipo: 'instituicao',
    ref: '40ea363c-19b3-4da4-803a-bfb0cb11f335',
    categoria: 'teste',
    motivo: 'Padaria Modelo (demonstração)',
  },
];

/** Conta do Oscar — uso interno, fora do produtivo real (157). */
const SEED_INTERNO = [
  {
    sistema_origem: 'inove4us',
    tipo: 'usuario',
    ref: '17',
    motivo: 'oscar@oscarsarquis.com.br — uso interno (id_clie 17)',
  },
  {
    sistema_origem: 'inove4us-school',
    tipo: 'usuario',
    ref: '7218eaf7-c92d-4779-887c-28e56ac57cbf',
    motivo: 'Oscar Sarquis — gestor School Helenita (usuario_origem_ref)',
  },
];

/** Expressão SQL: categoria da sessão `s` (usuario vence instituição). */
const CATEGORIA_SESSAO_SQL = `
CASE
  WHEN s.usuario_origem_ref IS NOT NULL AND EXISTS (
    SELECT 1 FROM crm_marcacoes m
     WHERE m.tipo = 'usuario'
       AND m.sistema_origem = s.sistema_origem
       AND m.ref = s.usuario_origem_ref
       AND m.categoria = 'interno'
  ) THEN 'interno'
  WHEN s.usuario_origem_ref IS NOT NULL AND EXISTS (
    SELECT 1 FROM crm_marcacoes m
     WHERE m.tipo = 'usuario'
       AND m.sistema_origem = s.sistema_origem
       AND m.ref = s.usuario_origem_ref
       AND m.categoria = 'homologacao'
  ) THEN 'homologacao'
  WHEN s.usuario_origem_ref IS NOT NULL AND EXISTS (
    SELECT 1 FROM crm_marcacoes m
     WHERE m.tipo = 'usuario'
       AND m.sistema_origem = s.sistema_origem
       AND m.ref = s.usuario_origem_ref
       AND m.categoria = 'teste'
  ) THEN 'teste'
  WHEN s.instituicao_id IS NOT NULL AND EXISTS (
    SELECT 1 FROM crm_marcacoes m
     WHERE m.tipo = 'instituicao'
       AND m.ref = s.instituicao_id::text
       AND m.categoria = 'interno'
  ) THEN 'interno'
  WHEN s.instituicao_id IS NOT NULL AND EXISTS (
    SELECT 1 FROM crm_marcacoes m
     WHERE m.tipo = 'instituicao'
       AND m.ref = s.instituicao_id::text
       AND m.categoria = 'homologacao'
  ) THEN 'homologacao'
  WHEN s.instituicao_id IS NOT NULL AND EXISTS (
    SELECT 1 FROM crm_marcacoes m
     WHERE m.tipo = 'instituicao'
       AND m.ref = s.instituicao_id::text
       AND m.categoria = 'teste'
  ) THEN 'teste'
  ELSE 'real'
END
`.trim();

function parseIncluirTeste(raw) {
  const s = String(raw == null ? '' : raw).trim().toLowerCase();
  return s === '1' || s === 'true' || s === 'yes';
}

async function ensureCrmMarcacoesTable(pool) {
  await pool.query(`
    CREATE TABLE IF NOT EXISTS crm_marcacoes (
      id BIGSERIAL PRIMARY KEY,
      sistema_origem TEXT NOT NULL,
      tipo TEXT NOT NULL CHECK (tipo IN ('instituicao', 'usuario')),
      ref TEXT NOT NULL,
      categoria TEXT NOT NULL CHECK (categoria IN ('teste', 'homologacao', 'interno')),
      motivo TEXT NULL,
      criado_em TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
      UNIQUE (sistema_origem, tipo, ref)
    )
  `);
  await pool.query(`
    CREATE INDEX IF NOT EXISTS idx_crm_marcacoes_tipo_ref
      ON crm_marcacoes (tipo, ref)
  `);
  // Tabela já existente (154): amplia CHECK sem dropar dados.
  await pool.query(`
    ALTER TABLE crm_marcacoes DROP CONSTRAINT IF EXISTS crm_marcacoes_categoria_check
  `);
  await pool.query(`
    ALTER TABLE crm_marcacoes
      ADD CONSTRAINT crm_marcacoes_categoria_check
      CHECK (categoria IN ('teste', 'homologacao', 'interno'))
  `);
}

async function seedCrmMarcacoes(pool, { usuarioTesteRefs } = {}) {
  const client = await pool.connect();
  try {
    await client.query('BEGIN');
    for (const row of SEED_INSTITUICOES_TESTE) {
      await client.query(
        `INSERT INTO crm_marcacoes (sistema_origem, tipo, ref, categoria, motivo)
         VALUES ('inove4us-school', 'instituicao', $1, 'teste', $2)
         ON CONFLICT (sistema_origem, tipo, ref) DO UPDATE
           SET categoria = EXCLUDED.categoria,
               motivo = COALESCE(EXCLUDED.motivo, crm_marcacoes.motivo)`,
        [row.ref, row.motivo]
      );
    }
    const userRefs =
      Array.isArray(usuarioTesteRefs) && usuarioTesteRefs.length
        ? usuarioTesteRefs
        : SEED_USUARIOS_TESTE;
    for (const row of userRefs) {
      await client.query(
        `INSERT INTO crm_marcacoes (sistema_origem, tipo, ref, categoria, motivo)
         VALUES ('inove4us', 'usuario', $1, 'teste', $2)
         ON CONFLICT (sistema_origem, tipo, ref) DO UPDATE
           SET categoria = EXCLUDED.categoria,
               motivo = COALESCE(EXCLUDED.motivo, crm_marcacoes.motivo)`,
        [String(row.ref), row.motivo || null]
      );
    }
    for (const row of SEED_HOMOLOGACAO) {
      await client.query(
        `INSERT INTO crm_marcacoes (sistema_origem, tipo, ref, categoria, motivo)
         VALUES ($1, $2, $3, 'homologacao', $4)
         ON CONFLICT (sistema_origem, tipo, ref) DO UPDATE
           SET categoria = 'homologacao',
               motivo = COALESCE(EXCLUDED.motivo, crm_marcacoes.motivo)`,
        [row.sistema_origem, row.tipo, row.ref, row.motivo]
      );
    }
    for (const row of SEED_INTERNO) {
      await client.query(
        `INSERT INTO crm_marcacoes (sistema_origem, tipo, ref, categoria, motivo)
         VALUES ($1, $2, $3, 'interno', $4)
         ON CONFLICT (sistema_origem, tipo, ref) DO UPDATE
           SET categoria = 'interno',
               motivo = COALESCE(EXCLUDED.motivo, crm_marcacoes.motivo)`,
        [row.sistema_origem, row.tipo, row.ref, row.motivo]
      );
    }
    for (const row of SEED_CONTAS_RECIPES) {
      await client.query(
        `INSERT INTO crm_marcacoes (sistema_origem, tipo, ref, categoria, motivo)
         VALUES ($1, $2, $3, $4, $5)
         ON CONFLICT (sistema_origem, tipo, ref) DO UPDATE
           SET categoria = EXCLUDED.categoria,
               motivo = COALESCE(EXCLUDED.motivo, crm_marcacoes.motivo)`,
        [row.sistema_origem, row.tipo, row.ref, row.categoria, row.motivo]
      );
    }
    await client.query('COMMIT');
  } catch (err) {
    await client.query('ROLLBACK').catch(() => {});
    throw err;
  } finally {
    client.release();
  }
}

async function loadMarcacoesIndex(pool) {
  const res = await pool.query(
    `SELECT sistema_origem, tipo, ref, categoria, motivo FROM crm_marcacoes`
  );
  const instituicoes = new Map();
  const usuarios = new Map();
  for (const row of res.rows || []) {
    const key = `${row.sistema_origem}:${row.ref}`;
    const payload = {
      categoria: row.categoria,
      motivo: row.motivo,
      sistema_origem: row.sistema_origem,
    };
    if (row.tipo === 'instituicao') {
      instituicoes.set(String(row.ref).toLowerCase(), payload);
      instituicoes.set(key, payload);
    } else if (row.tipo === 'usuario') {
      usuarios.set(key, payload);
    }
  }
  return { instituicoes, usuarios };
}

function resolveCategoria({ sistemaOrigem, instituicaoId, usuarioOrigemRef }, index) {
  const sistema = String(sistemaOrigem || '');
  const userRef =
    usuarioOrigemRef == null || usuarioOrigemRef === '' ? null : String(usuarioOrigemRef);
  if (userRef) {
    const u = index.usuarios.get(`${sistema}:${userRef}`);
    if (u) return u.categoria;
  }
  const inst =
    instituicaoId == null || instituicaoId === '' ? null : String(instituicaoId).toLowerCase();
  if (inst) {
    const i = index.instituicoes.get(inst);
    if (i) return i.categoria;
  }
  return 'real';
}

function annotateCategoria(item, index, fields = {}) {
  const sistema = fields.sistemaOrigem != null ? fields.sistemaOrigem : item.sistema_origem;
  const instituicaoId =
    fields.instituicaoId != null ? fields.instituicaoId : item.instituicao_id;
  const usuarioOrigemRef =
    fields.usuarioOrigemRef != null ? fields.usuarioOrigemRef : item.usuario_origem_ref;
  const categoria = resolveCategoria(
    { sistemaOrigem: sistema, instituicaoId, usuarioOrigemRef },
    index
  );
  return { ...item, categoria };
}

function partitionByCategoria(items, index, mapFn) {
  const real = [];
  const teste = [];
  const homologacao = [];
  const interno = [];
  for (const raw of items) {
    const item = mapFn ? mapFn(raw) : annotateCategoria(raw, index);
    if (item.categoria === 'interno') interno.push(item);
    else if (item.categoria === 'homologacao') homologacao.push(item);
    else if (item.categoria === 'teste') teste.push(item);
    else real.push(item);
  }
  return { real, teste, homologacao, interno };
}

function filterContasInstituicao(contas, index, { incluirTeste }) {
  const out = [];
  const testeHidden = [];
  for (const c of contas) {
    const cat = resolveCategoria(
      {
        sistemaOrigem: 'inove4us-school',
        instituicaoId: c.instituicao_id,
        usuarioOrigemRef: null,
      },
      index
    );
    const item = { ...c, categoria: cat };
    if (cat === 'teste' && !incluirTeste) {
      testeHidden.push(item);
      continue;
    }
    out.push(item);
  }
  return { contas: out, testeHidden };
}

/** Injeta filtro de categoria nas queries que usam alias `s` de crm_sessoes. */
function sqlFilterSessaoCategoria({ incluirTeste, onlyHomologacao, onlyInterno }) {
  if (onlyInterno) {
    return ` AND (${CATEGORIA_SESSAO_SQL}) = 'interno'`;
  }
  if (onlyHomologacao) {
    return ` AND (${CATEGORIA_SESSAO_SQL}) = 'homologacao'`;
  }
  if (incluirTeste) {
    return ` AND (${CATEGORIA_SESSAO_SQL}) IN ('real', 'teste')`;
  }
  return ` AND (${CATEGORIA_SESSAO_SQL}) = 'real'`;
}

function injectSessaoCategoriaFilter(sql, opts) {
  const clause = sqlFilterSessaoCategoria(opts);
  if (sql.includes('s.sistema_origem = $1')) {
    return sql.replace(/s\.sistema_origem = \$1/g, `s.sistema_origem = $1${clause}`);
  }
  if (/WHERE\s+s\.sistema_origem/i.test(sql)) {
    return sql.replace(/(WHERE\s+s\.sistema_origem[^\n]*)/i, `$1${clause}`);
  }
  return `${sql}\n${clause}`;
}

module.exports = {
  SEED_INSTITUICOES_TESTE,
  SEED_USUARIOS_TESTE,
  SEED_HOMOLOGACAO,
  SEED_INTERNO,
  SEED_CONTAS_RECIPES,
  CATEGORIA_SESSAO_SQL,
  parseIncluirTeste,
  ensureCrmMarcacoesTable,
  seedCrmMarcacoes,
  loadMarcacoesIndex,
  resolveCategoria,
  annotateCategoria,
  partitionByCategoria,
  filterContasInstituicao,
  sqlFilterSessaoCategoria,
  injectSessaoCategoriaFilter,
};
