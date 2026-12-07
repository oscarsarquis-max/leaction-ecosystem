# Prompt 17 — Restaurar a camada Atividade (Bloco ⟷ Sprint ⟷ Atividade ⟷ OKR)

## Contexto (leia antes de tocar em código)

Investigação cruzada entre o PanelDX (legado, `C:\Projetos\PanelDX`) e o Chamelleon confirmou: o Chamelleon já porta fielmente o motor de maturidade e a geração de plano via IA (TD Genesis) do PanelDX, mas **colapsou o nível de execução**. No PanelDX, a cascata é `Direcionador → Objetivo → Key Result → Atividade`, com cada Atividade amarrada a um Sprint e um time. Hoje no Chamelleon (`backend/app/models/okr_models.py`, `backend/app/models/td_models.py`, `backend/app/models/capacity_models.py`), `TdSprint.linked_kr_id` liga o sprint direto no KR — não existe o nível Atividade.

**Relação confirmada pelo usuário (não é hierarquia de árvore única — são duas amarrações distintas):**
1. **Sprint ⟷ Bloco é indissociável.** Todo Sprint pertence a exatamente um Bloco (building block) da taxonomia de conteúdo do framework ativo do tenant. Isso é o que conecta a execução ao que o assessment/roadmap gerado pela IA disse que precisa ser feito.
2. **Atividade nasce dentro do Sprint.** Não é um item criado solto e depois alocado — o fluxo é: abrir o Sprint (que já está ligado a um Bloco) → criar Atividade ali dentro.
3. **Atividade é obrigatoriamente ligada a um KR.** Ao cadastrar, a Atividade vira uma "iniciativa" vinculada ao Key Result — é assim que o resultado estratégico do roadmap fica mensurável e rastreável até a execução. Sem isso, não dá pra saber o que influenciou o avanço (ou estagnação) de um KR.
4. **Equipe não é campo próprio** — continua derivada do Sprint via `SprintSquad` (já 1:1 por sprint, `UniqueConstraint("sprint_id", ...)`).

Ou seja: `Bloco —(1:N)→ Sprint —(1:N, criadas dentro)→ Atividade —(N:1, obrigatório)→ KeyResult`, e `Sprint —(1:1)→ SprintSquad` (equipe, já existente).

**O modal de Sprint já existente é muito completo e deve servir de base** — a UI de Atividade não é uma tela nova e solta, é uma extensão de dentro desse mesmo modal (seção/aba de Atividades dentro do modal do Sprint), reaproveitando seus padrões visuais e de validação, não um componente do zero.

Antes de codar, **investigue e confirme** (não assuma nomes nem estrutura):
- `backend/app/models/okr_models.py` — campos reais de `Driver`, `Objective`, `KeyResult`, `OkrKpi`.
- `backend/app/models/td_models.py` — campos reais de `TdSprint` (`linked_kr_id`, `origin_ref_id`, `kanban_stage`, e **confirme se já existe algum campo de referência a bloco/building block** — se não existir, precisa ser criado agora).
- `backend/app/services/framework_builder_service.py` e a rota `/<id>/taxonomy` — confirme exatamente como bloco/entregável são representados e identificados hoje (chave string em JSONB dentro de `Framework.rules_metadata`, ou tabela relacional própria?). É essa a referência que `TdSprint` vai passar a carregar.
- `backend/app/models/capacity_models.py` — `SprintSquad` (já lido: `sprint_id` único, `po_id`, `sm_id`, `members`).
- **O modal de Sprint no frontend** — localize o componente exato (provavelmente na tela de Kanban/roadmap de TD) e leia sua estrutura completa antes de estender. Identifique também onde/como ele lista ou edita o `linked_kr_id` hoje, pra manter consistência.
- Qualquer serviço que já lê `TdSprint.linked_kr_id` hoje (dashboards de OKR, cálculo de progresso) — pra decidir o fallback corretamente.

## O que construir

### 1. Backend — `TdSprint` ganha referência a Bloco

Adicione em `TdSprint` um campo de referência ao bloco da taxonomia (nome exato e tipo dependem do que a investigação encontrar — ex.: `bloco_ref` string se for chave JSONB, ou FK se for tabela relacional). **Nullable na base** (sprints já existentes não têm esse dado e não há Alembic pra backfill), mas a camada de serviço deve **exigir** esse campo ao criar um Sprint novo a partir de agora (validação de aplicação, não constraint de banco — mesmo padrão já usado no projeto pra evoluir schema sem quebrar dado legado).

### 2. Backend — modelo `Atividade`

Nova tabela (`db.create_all()`):

- `id`, `tenant_id`
- `sprint_id` (FK para `TdSprint`, **obrigatório** — Atividade só existe dentro de um Sprint, tabela nova então pode ser `NOT NULL` de verdade)
- `key_result_id` (FK para `KeyResult`, **obrigatório**)
- `title`, `description`
- `status`: enum-em-string, seguindo o padrão do projeto (ex.: `Backlog` | `Em_Andamento` | `Concluida` | `Bloqueada`)
- `created_at`, `updated_at`

Não crie campo de bloco/entregável na Atividade — ela herda isso via `sprint_id → TdSprint.bloco_ref`. Não crie campo de equipe — herda via `sprint_id → SprintSquad`.

### 3. Backend — serviço

No serviço que hoje resolve "qual é o KR de um sprint" (a partir de `TdSprint.linked_kr_id`), estenda a leitura:
- Se o sprint tiver uma ou mais `Atividade`, o(s) KR(s) relevante(s) são os das atividades (um sprint pode ter atividades ligadas a KRs diferentes — reporte todos, não só um).
- Sprint sem nenhuma Atividade cadastrada cai no `linked_kr_id` legado (sprints criados antes deste prompt continuam funcionando sem qualquer migração).

Rotas novas (confirme o prefixo real do blueprint de TD — ex.: `/api/td/...`):
- `POST /sprints/<sprint_id>/atividades` — criar Atividade dentro do sprint, exigindo `key_result_id` no corpo. Se o sprint não tiver `bloco_ref` preenchido, retorne erro claro pedindo pra completar o cadastro do Sprint primeiro (reforça a regra "Sprint⟷Bloco indissociável" sem precisar de constraint de banco).
- `PUT /atividades/<id>` — editar (título, descrição, status; trocar `key_result_id` se necessário).
- `GET /sprints/<sprint_id>/atividades` — listar as atividades de um sprint.
- `GET /key-results/<id>/atividades` — todas as atividades de um KR, de todos os sprints (visão de rastreamento do resultado estratégico).

### 4. Frontend — dentro do modal de Sprint existente

- Adicione uma seção/aba **Atividades** dentro do modal de Sprint já existente (não crie modal novo).
- Se o Sprint ainda não tiver bloco vinculado, mostre esse campo como obrigatório ali mesmo, antes de liberar a criação de Atividades (ou junto, mas deixando claro que é pré-requisito).
- Formulário de Atividade (dentro da seção): título, descrição, seletor de KR (obrigatório — liste os KRs do tenant/objetivo ativo), status. Reaproveite componentes de seleção de KR se já existirem em outra tela (ex.: no cadastro do próprio `linked_kr_id` do sprint).
- Lista de Atividades do sprint com status e o KR vinculado visível por linha.
- Na tela/visão do Key Result (se existir hoje), mostrar a lista de Atividades vinculadas a ele, de todos os sprints — pra fechar o rastreamento na outra ponta.

## O que NÃO fazer

- Não torne `TdSprint.bloco_ref` (ou nome real) `NOT NULL` no banco — é validação de aplicação, não constraint, pra não quebrar sprints legados.
- Não altere nem remova `TdSprint.linked_kr_id` — continua existindo como fallback pra sprints sem Atividade cadastrada.
- Não crie um modal novo pra Atividade — estenda o modal de Sprint já existente.
- Não crie campo de equipe ou de bloco na própria Atividade — ambos são herdados via Sprint.
- Não mexa no motor de maturidade (`paneldx_maturity_calculator.py`) nem no TD Genesis (`td_genesis_service.py`) — este prompt é só a camada de execução/rastreamento.

## Smoke test esperado

| Caso | Resultado esperado |
|---|---|
| Criar Sprint sem informar bloco | Bloqueado (ou aceito só se a regra de negócio permitir rascunho — confirme com o padrão de validação do projeto; na dúvida, bloqueie) |
| Criar Sprint com bloco | Persiste; aba Atividades do modal libera |
| Criar Atividade no Sprint sem escolher KR | Bloqueado — KR é obrigatório |
| Criar Atividade com KR escolhido | Persiste dentro do sprint; equipe exibida vem do `SprintSquad` do sprint, sem campo duplicado |
| 2ª Atividade no mesmo Sprint, KR diferente | Ambas aparecem na lista do sprint, cada uma com seu KR |
| Ver Atividades do KR (de vários sprints) | Lista agregada correta |
| Sprint antigo (pré-existente, só `linked_kr_id`, sem bloco nem Atividade) | Continua mostrando o KR via fallback, sem erro, sem exigir retroativamente bloco/Atividade |
