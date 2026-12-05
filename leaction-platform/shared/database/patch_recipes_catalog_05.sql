-- HUB-RECIPES-05 — Gratuito no catálogo do Recipes e campos de vitrine nos pagos.
-- Idempotente. Não mexe em preço, features nem direitos dos planos já vendidos.
-- meta_json é mesclado (||): checkout_mode, periodicidade e o resto permanecem.

BEGIN;

INSERT INTO catalog_plans (
    app_id, name, type, sku, price, currency, features, meta_json, active
)
VALUES (
    'recipes',
    'Gratuito',
    'plan',
    'RECIPES_GRATUITO',
    0,
    'BRL',
    '["Até 5 receitas", "1 usuário", "Sem prazo"]'::jsonb,
    '{
      "display_order": 0,
      "recommended": false,
      "vendavel": false,
      "permite_mensal_avulso": false,
      "permite_recorrencia": false,
      "direitos": {"nivel": "gratuito", "receitas": 5, "usuarios": 1, "unidades": 1},
      "entitlements": {"nivel": "gratuito", "receitas": 5, "usuarios": 1, "unidades": 1}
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

UPDATE catalog_plans
SET meta_json = COALESCE(meta_json, '{}'::jsonb) || jsonb_build_object(
      'display_order', 1,
      'permite_mensal_avulso', true,
      'permite_recorrencia', true
    ),
    updated_at = CURRENT_TIMESTAMP
WHERE app_id = 'recipes' AND sku = 'RECIPES_INDIVIDUAL';

UPDATE catalog_plans
SET meta_json = COALESCE(meta_json, '{}'::jsonb) || jsonb_build_object(
      'display_order', 2,
      'permite_mensal_avulso', true,
      'permite_recorrencia', true,
      'recommended', true,
      'destaque_texto', 'Para equipes'
    ),
    updated_at = CURRENT_TIMESTAMP
WHERE app_id = 'recipes' AND sku = 'RECIPES_SITE';

UPDATE catalog_plans
SET meta_json = COALESCE(meta_json, '{}'::jsonb) || jsonb_build_object(
      'display_order', 3,
      'permite_mensal_avulso', true,
      'permite_recorrencia', true
    ),
    updated_at = CURRENT_TIMESTAMP
WHERE app_id = 'recipes' AND sku = 'RECIPES_REDE';

COMMIT;
