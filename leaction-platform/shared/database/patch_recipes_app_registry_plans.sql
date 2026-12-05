-- Action Hub — HUB-RECIPES-01: registra o app satélite `recipes` (Loja de Pães · RECIPES),
-- os 3 planos mensais recorrentes e a origem `recipes` no Action-Sponge.
-- Idempotente: INSERT + ON CONFLICT atualiza nome/webhook/planos.
--
-- O webhook_secret NUNCA entra no git. Ele é gerado no servidor e injetado aqui
-- pela variável psql `webhook_secret` (o mesmo valor vai para o ambiente do Gestão
-- como GESTAO_HUB_SECRET).
--
-- Aplicar (produção, no servidor do Hub):
--   psql "$DATABASE_URL" -v ON_ERROR_STOP=1 -v webhook_secret="$GESTAO_HUB_SECRET" \
--     -f shared/database/patch_recipes_app_registry_plans.sql
-- Ou, preferencialmente, pelo script que gera o segredo no servidor:
--   node scripts/apply-recipes-registration.js
--
-- Pré-requisitos: patch_hub_catalog_plans.sql (catalog_plans) e
-- patch_crm_origens.sql (crm_origens) já aplicados.

BEGIN;

-- 1) App satélite recipes — webhook do Gestão, volta só para o Gestão.
INSERT INTO app_registry (
    app_id,
    name,
    webhook_url,
    webhook_secret,
    return_origins,
    active
)
VALUES (
    'recipes',
    'Loja de Pães · RECIPES',
    'https://gestao.lojadepaes.com.br/api/v1/hub/webhook',
    :'webhook_secret',
    ARRAY['https://gestao.lojadepaes.com.br']::TEXT[],
    TRUE
)
ON CONFLICT (app_id) DO UPDATE SET
    name           = EXCLUDED.name,
    webhook_url    = EXCLUDED.webhook_url,
    webhook_secret = COALESCE(NULLIF(app_registry.webhook_secret, ''), EXCLUDED.webhook_secret),
    return_origins = EXCLUDED.return_origins,
    active         = TRUE;

-- 2) Planos mensais recorrentes (checkout_mode subscription).
--    direitos: null = sem limite (plano Rede).
INSERT INTO catalog_plans (
    app_id, name, type, sku, price, currency, features, meta_json, active
)
VALUES (
    'recipes',
    'Individual',
    'plan',
    'RECIPES_INDIVIDUAL',
    29.90,
    'BRL',
    '[
      "20 receitas de produtos ativos",
      "1 usuário",
      "1 unidade",
      "Suporte padrão"
    ]'::jsonb,
    '{
      "checkout_mode": "subscription",
      "periodicidade": "mensal",
      "period_months": 1,
      "meses": 1,
      "display_order": 1,
      "recommended": false,
      "permite_mensal_avulso": true,
      "permite_recorrencia": true,
      "direitos": {"nivel": "individual", "receitas": 20, "usuarios": 1, "unidades": 1},
      "entitlements": {"nivel": "individual", "receitas": 20, "usuarios": 1, "unidades": 1}
    }'::jsonb,
    TRUE
),
(
    'recipes',
    'Site',
    'plan',
    'RECIPES_SITE',
    139.90,
    'BRL',
    '[
      "100 receitas de produtos ativos",
      "5 usuários",
      "1 unidade",
      "Suporte prioritário"
    ]'::jsonb,
    '{
      "checkout_mode": "subscription",
      "periodicidade": "mensal",
      "period_months": 1,
      "meses": 1,
      "display_order": 2,
      "recommended": true,
      "destaque_texto": "Para equipes",
      "permite_mensal_avulso": true,
      "permite_recorrencia": true,
      "direitos": {"nivel": "site", "receitas": 100, "usuarios": 5, "unidades": 1},
      "entitlements": {"nivel": "site", "receitas": 100, "usuarios": 5, "unidades": 1}
    }'::jsonb,
    TRUE
),
(
    'recipes',
    'Rede',
    'plan',
    'RECIPES_REDE',
    329.00,
    'BRL',
    '[
      "Receitas sem limite",
      "Usuários sem limite",
      "Várias unidades em breve"
    ]'::jsonb,
    '{
      "checkout_mode": "subscription",
      "periodicidade": "mensal",
      "period_months": 1,
      "meses": 1,
      "display_order": 3,
      "recommended": false,
      "permite_mensal_avulso": true,
      "permite_recorrencia": true,
      "direitos": {"nivel": "rede", "receitas": null, "usuarios": null, "unidades": null},
      "entitlements": {"nivel": "rede", "receitas": null, "usuarios": null, "unidades": null}
    }'::jsonb,
    TRUE
)
ON CONFLICT (app_id, sku) DO UPDATE SET
    name       = EXCLUDED.name,
    type       = EXCLUDED.type,
    price      = EXCLUDED.price,
    currency   = EXCLUDED.currency,
    features   = EXCLUDED.features,
    meta_json  = COALESCE(catalog_plans.meta_json, '{}'::jsonb) || EXCLUDED.meta_json,
    active     = TRUE,
    updated_at = CURRENT_TIMESTAMP;

-- 3) Origem no Action-Sponge (mesmos eventos de funil do inove4us).
INSERT INTO crm_origens (slug, nome, descricao)
VALUES (
    'recipes',
    'Recipes',
    'Gestão de receitas e custos para padarias (assinatura)'
)
ON CONFLICT (slug) DO UPDATE SET
    nome      = EXCLUDED.nome,
    descricao = COALESCE(EXCLUDED.descricao, crm_origens.descricao),
    ativo     = TRUE,
    atualizado_em = CURRENT_TIMESTAMP;

COMMIT;

-- Verificação (sem expor o segredo):
-- SELECT app_id, name, webhook_url, active,
--        (webhook_secret IS NOT NULL AND btrim(webhook_secret) <> '') AS has_secret,
--        return_origins
-- FROM app_registry WHERE app_id = 'recipes';
-- SELECT sku, name, type, price, meta_json->'direitos' AS direitos
-- FROM catalog_plans WHERE app_id = 'recipes' AND active = TRUE
-- ORDER BY (meta_json->>'display_order')::int;
-- SELECT slug, nome, ativo FROM crm_origens WHERE slug = 'recipes';
