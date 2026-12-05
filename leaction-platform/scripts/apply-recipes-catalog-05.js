/**
 * HUB-RECIPES-05 — aplica o patch do Gratuito e dos campos de vitrine.
 * Não imprime segredo. Não altera preço nem direitos dos planos pagos.
 *
 * Uso (no servidor do Hub):
 *   node scripts/apply-recipes-catalog-05.js
 */
'use strict';

const fs = require('fs');
const path = require('path');

const PATCH_SQL = fs.readFileSync(
  path.join(__dirname, '..', 'shared', 'database', 'patch_recipes_catalog_05.sql'),
  'utf8'
);

function applyRecipesCatalog05(rows) {
  const next = rows.map((row) => ({
    ...row,
    features: Array.isArray(row.features) ? row.features.slice() : row.features,
    meta_json: { ...(row.meta_json || {}) },
  }));
  const bySku = new Map(next.map((row) => [row.sku, row]));

  const patches = {
    RECIPES_INDIVIDUAL: {
      display_order: 1,
      permite_mensal_avulso: true,
      permite_recorrencia: true,
    },
    RECIPES_SITE: {
      display_order: 2,
      permite_mensal_avulso: true,
      permite_recorrencia: true,
      recommended: true,
      destaque_texto: 'Para equipes',
    },
    RECIPES_REDE: {
      display_order: 3,
      permite_mensal_avulso: true,
      permite_recorrencia: true,
    },
  };

  for (const [sku, patch] of Object.entries(patches)) {
    const row = bySku.get(sku);
    if (!row) continue;
    row.meta_json = { ...row.meta_json, ...patch };
  }

  const gratuito = {
    app_id: 'recipes',
    name: 'Gratuito',
    type: 'plan',
    sku: 'RECIPES_GRATUITO',
    price: 0,
    currency: 'BRL',
    features: ['Até 5 receitas', '1 usuário', 'Sem prazo'],
    active: true,
    meta_json: {
      display_order: 0,
      recommended: false,
      vendavel: false,
      permite_mensal_avulso: false,
      permite_recorrencia: false,
      direitos: { nivel: 'gratuito', receitas: 5, usuarios: 1, unidades: 1 },
      entitlements: { nivel: 'gratuito', receitas: 5, usuarios: 1, unidades: 1 },
    },
  };
  const atual = bySku.get(gratuito.sku);
  if (!atual) {
    next.push(gratuito);
  } else {
    atual.name = gratuito.name;
    atual.type = gratuito.type;
    atual.price = gratuito.price;
    atual.currency = gratuito.currency;
    atual.features = gratuito.features.slice();
    atual.active = true;
    atual.meta_json = { ...atual.meta_json, ...gratuito.meta_json };
  }
  return next;
}

async function main() {
  try {
    require('dotenv').config({ path: path.join(__dirname, '..', '.env'), override: true });
  } catch (_) {
    /* dotenv opcional */
  }
  const { Client } = require('pg');
  const DATABASE_URL = process.env.DATABASE_URL;
  if (!DATABASE_URL) {
    throw new Error('DATABASE_URL ausente');
  }
  const isLocal = /localhost|127\.0\.0\.1/i.test(DATABASE_URL);
  const connectionString = isLocal
    ? DATABASE_URL
    : DATABASE_URL.replace(/([?&])sslmode=[^&]*/gi, '$1')
        .replace(/\?&/, '?')
        .replace(/[?&]$/, '');
  const client = new Client({
    connectionString,
    ssl: isLocal ? false : { rejectUnauthorized: false },
  });
  await client.connect();
  try {
    await client.query(PATCH_SQL);
    const listed = await client.query(
      `SELECT sku, price, meta_json->>'display_order' AS display_order,
              meta_json->>'vendavel' AS vendavel
       FROM catalog_plans
       WHERE app_id = 'recipes'
       ORDER BY COALESCE((meta_json->>'display_order')::int, 999), sku`
    );
    for (const row of listed.rows) {
      console.log(
        `plano: ${row.sku} preco=${row.price} ordem=${row.display_order} vendavel=${row.vendavel ?? 'sim'}`
      );
    }
    console.log('Concluído.');
  } finally {
    await client.end();
  }
}

if (require.main === module) {
  main().catch((err) => {
    console.error('Erro ao aplicar o catálogo 05:', err.message);
    process.exit(1);
  });
}

module.exports = {
  PATCH_SQL,
  applyRecipesCatalog05,
};
