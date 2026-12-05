/**
 * HUB-RECIPES-01 — registra o app `recipes` no Action Hub (rodar NO servidor do Hub).
 *
 * - Gera o webhook_secret no servidor (nunca imprime o valor).
 * - Faz UPSERT em app_registry (webhook do Gestão), nos 3 planos de
 *   catalog_plans e na origem `recipes` de crm_origens — espelho de
 *   shared/database/patch_recipes_app_registry_plans.sql.
 * - Grava o segredo em RECIPES_SECRET_OUT (default: ~/recipes-hub-secret.txt,
 *   modo 0600) só para a transferência ao ambiente do Gestão
 *   (GESTAO_HUB_SECRET). Apague o arquivo após a transferência.
 *
 * Uso (no servidor):
 *   node scripts/apply-recipes-registration.js
 *   DATABASE_URL=postgresql://... RECIPES_SECRET_OUT=/root/recipes-secret.txt \
 *     node scripts/apply-recipes-registration.js
 */
'use strict';

const crypto = require('crypto');
const fs = require('fs');
const os = require('os');
const path = require('path');

const APP_ID = 'recipes';
const APP_NAME = 'Loja de Pães · RECIPES';
const WEBHOOK_URL = 'https://gestao.lojadepaes.com.br/api/v1/hub/webhook';
const RETURN_ORIGINS = ['https://gestao.lojadepaes.com.br'];

const RECIPES_PLANS = [
  {
    name: 'Individual',
    type: 'plan',
    sku: 'RECIPES_INDIVIDUAL',
    price: 29.9,
    currency: 'BRL',
    features: [
      '20 receitas de produtos ativos',
      '1 usuário',
      '1 unidade',
      'Suporte padrão',
    ],
    meta_json: {
      checkout_mode: 'subscription',
      periodicidade: 'mensal',
      period_months: 1,
      meses: 1,
      display_order: 1,
      recommended: false,
      permite_mensal_avulso: true,
      permite_recorrencia: true,
      direitos: { nivel: 'individual', receitas: 20, usuarios: 1, unidades: 1 },
      entitlements: { nivel: 'individual', receitas: 20, usuarios: 1, unidades: 1 },
    },
  },
  {
    name: 'Site',
    type: 'plan',
    sku: 'RECIPES_SITE',
    price: 139.9,
    currency: 'BRL',
    features: [
      '100 receitas de produtos ativos',
      '5 usuários',
      '1 unidade',
      'Suporte prioritário',
    ],
    meta_json: {
      checkout_mode: 'subscription',
      periodicidade: 'mensal',
      period_months: 1,
      meses: 1,
      display_order: 2,
      recommended: true,
      destaque_texto: 'Para equipes',
      permite_mensal_avulso: true,
      permite_recorrencia: true,
      direitos: { nivel: 'site', receitas: 100, usuarios: 5, unidades: 1 },
      entitlements: { nivel: 'site', receitas: 100, usuarios: 5, unidades: 1 },
    },
  },
  {
    name: 'Rede',
    type: 'plan',
    sku: 'RECIPES_REDE',
    price: 329.0,
    currency: 'BRL',
    features: [
      'Receitas sem limite',
      'Usuários sem limite',
      'Várias unidades em breve',
    ],
    meta_json: {
      checkout_mode: 'subscription',
      periodicidade: 'mensal',
      period_months: 1,
      meses: 1,
      display_order: 3,
      recommended: false,
      permite_mensal_avulso: true,
      permite_recorrencia: true,
      direitos: { nivel: 'rede', receitas: null, usuarios: null, unidades: null },
      entitlements: { nivel: 'rede', receitas: null, usuarios: null, unidades: null },
    },
  },
];

const RECIPES_GRATUITO = {
  name: 'Gratuito',
  type: 'plan',
  sku: 'RECIPES_GRATUITO',
  price: 0,
  currency: 'BRL',
  features: ['Até 5 receitas', '1 usuário', 'Sem prazo'],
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

const SPONGE_ORIGEM = {
  slug: 'recipes',
  nome: 'Recipes',
  descricao: 'Gestão de receitas e custos para padarias (assinatura)',
};

async function main() {
  try {
    require('dotenv').config({ path: path.join(__dirname, '..', '.env'), override: true });
  } catch (_) {
    /* dotenv opcional */
  }
  const { Client } = require('pg');
  const DATABASE_URL =
    process.env.DATABASE_URL ||
    'postgresql://admin:password123@localhost:5433/leaction_hub';
  // Mesmo critério do gateway (server.js buildPoolConfig): fora de localhost,
  // remove sslmode da URL e usa ssl sem verificação de cadeia (RDS).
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
    const existing = await client.query(
      `SELECT webhook_secret FROM app_registry WHERE app_id = $1 LIMIT 1`,
      [APP_ID]
    );
    const currentSecret = String(existing.rows[0]?.webhook_secret || '').trim();
    const secret = currentSecret || crypto.randomBytes(32).toString('hex');
    const generated = !currentSecret;

    await client.query('BEGIN');
    await client.query(
      `INSERT INTO app_registry (app_id, name, webhook_url, webhook_secret, return_origins, active)
       VALUES ($1, $2, $3, $4, $5::text[], TRUE)
       ON CONFLICT (app_id) DO UPDATE SET
         name           = EXCLUDED.name,
         webhook_url    = EXCLUDED.webhook_url,
         webhook_secret = COALESCE(NULLIF(app_registry.webhook_secret, ''), EXCLUDED.webhook_secret),
         return_origins = EXCLUDED.return_origins,
         active         = TRUE`,
      [APP_ID, APP_NAME, WEBHOOK_URL, secret, RETURN_ORIGINS]
    );

    for (const plan of [...RECIPES_PLANS, RECIPES_GRATUITO]) {
      await client.query(
        `INSERT INTO catalog_plans (app_id, name, type, sku, price, currency, features, meta_json, active)
         VALUES ($1, $2, $3, $4, $5, $6, $7::jsonb, $8::jsonb, TRUE)
         ON CONFLICT (app_id, sku) DO UPDATE SET
           name       = EXCLUDED.name,
           type       = EXCLUDED.type,
           price      = EXCLUDED.price,
           currency   = EXCLUDED.currency,
           features   = EXCLUDED.features,
           meta_json  = COALESCE(catalog_plans.meta_json, '{}'::jsonb) || EXCLUDED.meta_json,
           active     = TRUE,
           updated_at = CURRENT_TIMESTAMP`,
        [
          APP_ID,
          plan.name,
          plan.type,
          plan.sku,
          plan.price,
          plan.currency,
          JSON.stringify(plan.features),
          JSON.stringify(plan.meta_json),
        ]
      );
    }

    await client.query(
      `INSERT INTO crm_origens (slug, nome, descricao)
       VALUES ($1, $2, $3)
       ON CONFLICT (slug) DO UPDATE SET
         nome          = EXCLUDED.nome,
         descricao     = COALESCE(EXCLUDED.descricao, crm_origens.descricao),
         ativo         = TRUE,
         atualizado_em = CURRENT_TIMESTAMP`,
      [SPONGE_ORIGEM.slug, SPONGE_ORIGEM.nome, SPONGE_ORIGEM.descricao]
    );
    await client.query('COMMIT');

    const secretOut =
      String(process.env.RECIPES_SECRET_OUT || '').trim() ||
      path.join(os.homedir(), 'recipes-hub-secret.txt');
    fs.writeFileSync(secretOut, `${secret}\n`, { mode: 0o600 });

    // Saída pública: nenhum valor de segredo.
    console.log(`app_id: ${APP_ID}`);
    console.log(`webhook_url: ${WEBHOOK_URL}`);
    console.log(`webhook_secret: ${generated ? 'gerado no servidor' : 'já existia'} (gravado, sem exibir)`);
    console.log(`secret_out: ${secretOut}`);
    for (const plan of [...RECIPES_PLANS, RECIPES_GRATUITO]) {
      console.log(`plano: ${plan.sku} ${plan.name} R$ ${plan.price.toFixed(2)}/mês`);
    }
    console.log(`sponge_origem: ${SPONGE_ORIGEM.slug}`);
    console.log('Concluído.');
  } catch (err) {
    await client.query('ROLLBACK').catch(() => {});
    throw err;
  } finally {
    await client.end();
  }
}

if (require.main === module) {
  main().catch((err) => {
    console.error('Erro ao registrar recipes:', err.message);
    process.exit(1);
  });
}

module.exports = {
  APP_ID,
  APP_NAME,
  WEBHOOK_URL,
  RETURN_ORIGINS,
  RECIPES_PLANS,
  RECIPES_GRATUITO,
  SPONGE_ORIGEM,
};
