# Prompt 19 — Gemba escolar: inove4us alimentando o ciclo Kaizen (somente leitura)

## Contexto (leia antes de tocar em código)

**Restrição inegociável: o inove4us está em produção. Nenhuma linha de código, schema ou dado dele pode ser alterado.** Diferente do Diário de Obra (que é um satélite nosso, com webhook de saída já construído), o inove4us é um sistema de terceiros do ponto de vista desta integração — só pode ser **lido**, nunca escrito, nunca modificado, nunca redeployado por causa deste trabalho.

Investigação confirmou: o app do professor (`C:\Projetos\inove4us`) registra cada aula em `inove_aulas_simples` (campos: `turma_nome`, `disciplina_id`, `id_evento_agenda`, `kanban_state` JSONB), com lógica de ocorrência em `aula_ocorrencia.py` — tipo `concluida`/`interrompida`/`substituicao`/`trabalho_monitorado`, com nota obrigatória quando o tipo é `interrompida` ou `substituicao`. Multi-tenant via `instituicao_id`/`instituicao_b2b_id`. Isso é o Gemba da educação: o que acontece de fato na escola, declarado pelo professor durante a aula — o equivalente ao RDO do canteiro.

**Não existe hoje nenhum canal de saída do inove4us utilizável aqui.** O único bridge existente lá (`school_outbound.py`/`webhook_school_routes.py`) serve um fluxo interno B2C↔institucional do próprio inove4us (JWT, `X-School-B2C-Signature`), sem nenhuma relação com o Chamelleon — **não reaproveite nem estenda esse bridge**, ele não é nosso e mexer nele violaria a restrição de não alterar o inove4us.

**O precedente já existe no próprio Chamelleon**: `legacy_quest_loader.py` já conecta direto (via `psycopg2`, biblioteca já em `requirements.txt`) no Postgres do PanelDX, só leitura, sem exigir nenhuma mudança no PanelDX. Este prompt usa exatamente o mesmo padrão, agora apontando pro Postgres do inove4us.

Antes de codar, **investigue e confirme** (não assuma):
- O schema real de `inove_aulas_simples` e da lógica de `aula_ocorrencia.py` — tipos de coluna exatos, onde fica a "nota" (é texto livre? tem algum campo de severidade/urgência já existente?), como `instituicao_id`/`instituicao_b2b_id` aparece nessa tabela ou numa tabela relacionada.
- Como o inove4us expõe sua string de conexão Postgres hoje (`.env`/`docker-compose`) — só pra saber o formato esperado, **não copie credenciais de produção pra lugar nenhum fora de variável de ambiente local**.
- `GembaIngestionService` no Chamelleon (`ingest_rdo_event`, usado pelo webhook `/api/webhooks/gemba/rdo`) — leia a implementação completa pra entender o contrato de entrada/saída e desenhar um método irmão, não uma cópia nem uma reescrita do existente.
- `OperationalSite` — confirme se já existe algum campo de referência externa além de `satellite_site_id` (usado pelo Diário de Obra), ou se precisa de um novo (`inove_instituicao_id` ou nome equivalente) pra mapear site↔instituição.
- O dicionário semântico de rótulo por `industry_type` (onde "Construcao" vira "Canteiro" na UI) — confirme se `Educacao` já tem um rótulo próprio (ex.: "Escola") ou se precisa ser adicionado.
- Se já existe algum mecanismo de job periódico/scheduler no backend do Chamelleon (APScheduler, cron do sistema, comando de management). Se não existir nenhum, não invente uma infraestrutura de scheduler completa — proponha o caminho mais simples e seguro (ex.: um comando/rota administrativa disparável manualmente ou por cron do SO) e documente a limitação.

## O que construir

### 1. Conexão somente-leitura

Nova variável de ambiente `INOVE4US_DATABASE_URL` (padrão igual `LEGACY_QUEST_DATABASE_URL`). **Recomende explicitamente ao usuário, no relatório de fechamento, que essa URL use uma credencial Postgres com permissão só de `SELECT`** (role read-only), não a credencial de aplicação do inove4us — isso é uma recomendação operacional, não algo que o código force, mas deve ficar documentado com destaque no código (comentário) e no relatório final.

Novo serviço, ex. `inove_gemba_sync_service.py`, com uma função de leitura que conecta via `psycopg2` (mesmo padrão do `legacy_quest_loader.py`) e **só executa SELECT** — nenhum `INSERT`/`UPDATE`/`DELETE` nessa conexão, em nenhuma circunstância, nem acidentalmente (nem autocommit de leitura deve escrever nada).

### 2. Cursor de sincronização (no banco do Chamelleon, não no do inove4us)

Nova tabela pequena no Chamelleon (`inove_sync_cursor` ou nome equivalente) guardando, por instituição (ou globalmente, se for mais simples), o último registro processado (`id`/timestamp da última aula sincronizada). Isso evita reprocessar a mesma aula duas vezes e não depende de nenhuma mudança no inove4us pra funcionar.

### 3. Mapeamento instituição ↔ site

Adicione em `OperationalSite` um campo de referência externa pro inove4us (nullable, análogo a `satellite_site_id`). Tela de Gestão de Unidades: quando `industry_type=Educacao`, exibir o campo pra vincular a instituição correspondente (texto simples ou select, dependendo do que for mais seguro de implementar sem acoplar ao schema do inove4us além da leitura já desenhada).

### 4. Transformação em evento Kaizen

A sincronização lê aulas com `tipo_ocorrencia` em (`interrompida`, `substituicao`) que ainda não foram processadas (via cursor), e para cada uma, monta um payload e chama um novo método em `GembaIngestionService` (ex.: `ingest_inove_event`, **não reescreva `ingest_rdo_event`**, crie um irmão) com: `operational_site_id` resolvido via o mapeamento do item 3, descrição (turma/disciplina/nota), e severidade.

**Mapeamento de severidade — assumido, sinalize como decisão a revisar**: `substituicao` → `Atencao` (sem professor titular é operacionalmente relevante mas não é emergência); `interrompida` → `Alerta` (aula interrompida indica problema ativo). Recorrência (3+ do mesmo tipo na mesma instituição em 14 dias) segue a mesma lógica de escalonamento já existente pros outros Gembas (Prompt 4/13) — reaproveite o mecanismo, não duplique.

### 5. Rótulo semântico

Se `Educacao` ainda não tiver rótulo próprio no dicionário semântico de `industry_type`, adicione (ex.: "Escola" no lugar de "Canteiro"/"Unidade").

## O que NÃO fazer

- **Não altere nada em `C:\Projetos\inove4us`** — nenhum arquivo, nenhuma migração, nenhum dado. Zero.
- Não escreva na conexão com o banco do inove4us em nenhuma hipótese — só leitura.
- Não reaproveite nem estenda `school_outbound.py`/`webhook_school_routes.py` — não é nosso, é um bridge interno do inove4us pra outro propósito.
- Não reescreva `ingest_rdo_event` — crie um método irmão.
- Não construa scheduler novo se já existir um mecanismo no projeto — investigue primeiro.

## Smoke test esperado

| Caso | Resultado esperado |
|---|---|
| Rodar sync contra o banco (leitura) do inove4us local/dev | Nenhuma escrita detectável no banco do inove4us (confirme via log ou contagem de linhas antes/depois) |
| Aula `interrompida` com nota, instituição mapeada a um site | Ticket Kaizen criado, severidade `Alerta`, site correto |
| Aula `substituicao` | Ticket criado, severidade `Atencao` |
| Aula `concluida` (sem problema) | Não gera ticket |
| Rodar sync duas vezes seguidas sem nova aula | Nenhum ticket duplicado (cursor funcionando) |
| Instituição sem site mapeado | Sync não falha; evento fica sem `operational_site_id` resolvido, registrado/logado para tratamento manual |
| 3 ocorrências do mesmo tipo, mesma instituição, 14 dias | Escalonamento dispara igual já acontece pros outros Gembas |
