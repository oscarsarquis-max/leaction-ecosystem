# Prompt 20 — Varredura: nenhuma menção visível a "PanelDX" no Chamelleon

## Contexto

Auditoria de UX (achados já levantados, com arquivo:linha) encontrou a marca "PanelDX" vazando em texto visível pro usuário final em pelo menos 8 pontos do frontend do Chamelleon. Isso não é descuido isolado — é texto nunca revisado depois da migração — e é o oposto exato do que esta migração inteira existe pra resolver: o Chamelleon foi criado pra modernizar e simplificar o PanelDX, e um cliente real não deveria nunca ver esse nome.

**Restrição deste prompt e de todos os seguintes da mesma leva: só mexa em `C:\Projetos\chamelleon`. Nenhum outro repositório (PanelDX, inove4us, Diário de Obra) é tocado.**

## O que fazer

1. Rode uma busca (`grep -ri "paneldx"` ou equivalente) em **todo** `frontend/src` do Chamelleon — não se limite aos pontos já conhecidos abaixo, a auditoria cobriu uma amostra de telas, pode haver mais:
   - `components/JourneyStepper.jsx` (~linha 6 — "Jornada PanelDX")
   - `pages/Dashboard.jsx` (~linhas 112 e 142 — "domínios oficiais PanelDX" e tooltip "Motor PanelDX")
   - `components/FrameworkTaxonomyExplorer.jsx` (~linha 103 — "Carregando taxonomia PanelDX...")
   - `pages/TdPlanManager.jsx` (~linha 213)
   - componente(s) de checklist/overlay do TD (ex.: `TdReadinessChecklist.jsx` ~linha 53, `GenesisProgressOverlay.jsx` ~linha 29)

2. Rode a mesma busca em `backend/app` — confirme se alguma resposta de API (mensagem de erro, label gerado no servidor) devolve "PanelDX" pro frontend exibir diretamente. Comentários de código e docstrings **não** contam (são documentação útil de linhagem pra quem desenvolve, não aparecem pro usuário) — só mude o que efetivamente chega a uma tela.

3. Para cada ocorrência visível ao usuário, substitua por um termo que descreva a coisa em si, sem nomear o sistema de origem. Exemplos de direção (adapte ao contexto real de cada tela, não copie literalmente):
   - "Jornada PanelDX" → "Jornada de Transformação Digital" (ou o nome que o produto já usa em outros lugares pra essa jornada — confirme o termo padrão do restante do sistema antes de escolher)
   - "domínios oficiais PanelDX" → "domínios oficiais" (sem o nome do sistema)
   - "Motor PanelDX" (tooltip de botão de gerar plano) → algo como "Motor de geração de plano" ou o nome já usado em outra parte da tela pra essa IA
   - "Carregando taxonomia PanelDX..." → "Carregando taxonomia..."
   - Nos textos de `TdPlanManager`/checklist/overlay, troque qualquer "PanelDX" por uma referência neutra equivalente ("o framework", "a metodologia", "o diagnóstico"), mantendo o resto da frase.

4. **Não toque em `PlanoGeral.jsx` nem `KanbanBoard.jsx` neste prompt** — essas duas páginas (que também citam "PanelDX") são tratadas à parte no próximo prompt da leva, porque são stubs órfãos e vão ser removidas ou substituídas, não só editadas de texto.

## O que NÃO fazer

- Não altere comentários de código, docstrings, nomes de variável/função nem nomes de arquivo que mencionem PanelDX — isso é documentação interna de linhagem, legítima e útil, o problema é só o que aparece na tela.
- Não mexa em nenhum repositório fora de `C:\Projetos\chamelleon`.
- Não altere nenhuma lógica, só texto/label/tooltip.

## Smoke test esperado

| Caso | Resultado esperado |
|---|---|
| `grep -ri "paneldx" frontend/src` | Zero ocorrências fora de comentário/docstring |
| `grep -ri "paneldx" backend/app` em qualquer string retornada por rota de API | Zero |
| Abrir Dashboard, Framework Builder (aba Taxonomia), Plano de TD | Nenhum texto visível menciona PanelDX |
| Comentários de código (ex.: `td_models.py`, `paneldx_maturity_calculator.py`) | Preservados sem alteração |
