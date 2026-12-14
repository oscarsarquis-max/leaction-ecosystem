-- Prompt 156. PanelDX deixa de ser origem ativa. Chamelleon entra no catálogo.
-- Não altera descrição, evento ou sessão do PanelDX.
-- Idempotente. Aplicar antes de recarregar o gateway.

UPDATE crm_origens
SET ativo = FALSE
WHERE slug = 'paneldx';

INSERT INTO crm_origens (slug, nome, descricao)
VALUES (
    'chamelleon',
    'Chamelleon',
    'Diagnóstico e gestão operacional.'
)
ON CONFLICT (slug) DO UPDATE SET
    nome = EXCLUDED.nome,
    descricao = COALESCE(crm_origens.descricao, EXCLUDED.descricao),
    atualizado_em = CURRENT_TIMESTAMP;
