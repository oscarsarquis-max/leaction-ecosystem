-- 183 — vitrine do inove4us-school: 3 planos.
-- Recorrência igual à do school-starter-50: type seat, sem checkout_mode
-- subscription (compra avulsa / hub_brick, não mensal).
-- Os SKUs antigos saem da vitrine (active = false) e continuam no banco
-- para contratos e webhooks já emitidos.

BEGIN;

INSERT INTO catalog_plans (
    app_id, name, type, sku, price, currency, features, meta_json, active
)
VALUES
(
    'inove4us-school',
    'Escola individual · 30 licenças',
    'seat',
    'school-individual-30',
    129.00,
    'BRL',
    '[
      "30 licenças",
      "Secretaria, Editor, AEE, PEI e Radar",
      "Inteligência artificial",
      "Convite de professores"
    ]'::jsonb,
    '{
      "licenses_granted": 30,
      "seats": 30,
      "display_order": 10,
      "recommended": false,
      "entitlements": {"licenses_granted": 30, "seats": 30},
      "direitos": {"licenses_granted": 30, "seats": 30}
    }'::jsonb,
    TRUE
),
(
    'inove4us-school',
    'Escola individual · 100 licenças (recomendado)',
    'seat',
    'school-individual-100',
    170.00,
    'BRL',
    '[
      "100 licenças",
      "Secretaria, Editor, AEE, PEI e Radar",
      "Inteligência artificial",
      "Convite de professores"
    ]'::jsonb,
    '{
      "licenses_granted": 100,
      "seats": 100,
      "display_order": 20,
      "recommended": true,
      "entitlements": {"licenses_granted": 100, "seats": 100},
      "direitos": {"licenses_granted": 100, "seats": 100}
    }'::jsonb,
    TRUE
),
(
    'inove4us-school',
    'Rede de escolas · 200 usuários',
    'seat',
    'school-rede-200',
    250.00,
    'BRL',
    '[
      "200 usuários",
      "Secretaria, Editor, AEE, PEI e Radar",
      "Inteligência artificial",
      "Convite de professores"
    ]'::jsonb,
    '{
      "licenses_granted": 200,
      "seats": 200,
      "display_order": 30,
      "recommended": false,
      "entitlements": {"licenses_granted": 200, "seats": 200},
      "direitos": {"licenses_granted": 200, "seats": 200}
    }'::jsonb,
    TRUE
)
ON CONFLICT (app_id, sku) DO UPDATE SET
    name = EXCLUDED.name,
    type = EXCLUDED.type,
    price = EXCLUDED.price,
    currency = EXCLUDED.currency,
    features = EXCLUDED.features,
    meta_json = EXCLUDED.meta_json,
    active = TRUE,
    updated_at = CURRENT_TIMESTAMP;

UPDATE catalog_plans
   SET active = FALSE,
       updated_at = CURRENT_TIMESTAMP
 WHERE app_id = 'inove4us-school'
   AND sku IN ('school-starter-50', 'school-growth-100');

COMMIT;

-- SELECT sku, name, price, active, meta_json->>'licenses_granted' AS licenses,
--        meta_json->>'recommended' AS recommended
--   FROM catalog_plans
--  WHERE app_id = 'inove4us-school'
--  ORDER BY active DESC, (meta_json->>'display_order')::int;
