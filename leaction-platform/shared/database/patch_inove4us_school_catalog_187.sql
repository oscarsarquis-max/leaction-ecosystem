-- 187 — os 3 planos da vitrine do School passam a ser mensais.
-- Mesmo mecanismo do Profissional/Mentor do inove4us: meses = 1 e
-- periodicidade mensal. O checkout do satélite continua o Brick
-- (type seat, sem checkout_mode). Preço, licenças e SKUs antigos não mudam.
-- Idempotente. Não altera outras apps.

BEGIN;

UPDATE catalog_plans
   SET meta_json = COALESCE(meta_json, '{}'::jsonb) || jsonb_build_object(
         'period_months', 1,
         'meses', 1,
         'periodicidade', 'mensal'
       ),
       updated_at = CURRENT_TIMESTAMP
 WHERE app_id = 'inove4us-school'
   AND sku IN (
     'school-individual-30',
     'school-individual-100',
     'school-rede-200'
   );

COMMIT;
