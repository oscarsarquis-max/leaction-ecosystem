# Prompt 24 — Remover as páginas órfãs Plano Geral e Kanban antigos

## Contexto

Item 3 da ordem de ataque da auditoria de UX. `PlanoGeral.jsx` e `KanbanBoard.jsx` são páginas que nunca foram terminadas: o texto delas ainda fala em "será renderizada aqui após implementar a Gênese IA" e referencia telas do PanelDX antigo (`client_journey.ejs`, `/projeto/sprint-atual`) — mas a Gênese IA e o módulo de Transformação Digital **já existem de verdade**, só que em outro lugar: `TdPlanManager.jsx` (rota `/td/plan`, "Plano Diretor e Backlog") e `TdKanban.jsx` (rota `/td/kanban`, "Kanban de Implementação"), ambos com dados reais e já no menu.

Confirmei: `/plano-geral` e `/kanban` existem como rotas (`App.jsx`, restritas a `ROLE_LED`) mas **nenhuma tela do sistema linka pra elas** — só são alcançáveis digitando a URL direto. Isso é exatamente o padrão de página órfã identificado na auditoria.

**Restrição: só mexa em `C:\Projetos\chamelleon`.**

## O que fazer

1. Remova as rotas `plano-geral` e `kanban` de `App.jsx` (e os imports de `PlanoGeral`/`KanbanBoard`).
2. Remova os arquivos `frontend/src/pages/PlanoGeral.jsx` e `frontend/src/pages/KanbanBoard.jsx`.
3. Remova as entradas `'/plano-geral'` e `'/kanban'` de `ROUTE_PERMISSIONS` em `frontend/src/config/rbac.js`.
4. A flag `mostrarPlanoKanban` (`frontend/src/utils/journeyState.js`, ~linha 44) só era usada por essas duas páginas — confirme que não tem mais nenhum outro uso e remova também, pra não deixar cálculo morto. Se encontrar outro uso que eu não vi, mantenha e me avise no relatório.
5. Confirme que ninguém mais no frontend referencia `PlanoGeral`/`KanbanBoard` (import, link, teste) antes de finalizar.

## O que NÃO fazer

- Não mexa em `TdPlanManager.jsx`, `TdKanban.jsx` nem nas rotas `/td/plan`/`/td/kanban` — essas são as implementações reais e já funcionam.
- Não mude nada fora de `C:\Projetos\chamelleon`.

## Smoke test esperado

| Caso | Resultado esperado |
|---|---|
| Acessar `/plano-geral` ou `/kanban` direto pela URL | Rota não existe mais (404 ou redirecionamento) |
| Menu do Gestor (Lead) | Continua mostrando só "Plano Diretor e Backlog" e "Kanban de Implementação", sem mudança |
| Buscar `PlanoGeral`/`KanbanBoard`/`mostrarPlanoKanban` no projeto inteiro | Nenhuma ocorrência restante (fora do próprio histórico git) |
| Build do frontend | Sem erro de import quebrado |
