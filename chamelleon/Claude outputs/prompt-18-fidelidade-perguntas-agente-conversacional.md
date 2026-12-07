# Prompt 18 — Fidelidade total das 162 perguntas + agente conversacional de IA

## Contexto (leia antes de tocar em código)

Duas investigações cruzadas (PanelDX ↔ Chamelleon) + leitura direta de `assessment_service.py` e `app/infrastructure/ai_client.py` confirmaram o seguinte:

**O problema não é falta de dado — é descarte deliberado dele.** O Chamelleon já tem uma ponte funcional pro banco legado do PanelDX (`legacy_quest_loader.py`, via `psycopg2`, biblioteca já em `requirements.txt`), mas ela nunca foi configurada (`LEGACY_QUEST_DATABASE_URL` ausente do `.env`) **e**, mesmo configurada, duas camadas de código colapsam o resultado pra no máximo 1 pergunta por domínio por tempo (Presente/Futuro):
- `legacy_quest_loader.py` — `_load_from_legacy_database` (dedupe por `(dim_key, dom_key, prefu)`, por volta da linha 177-182) e `_load_la_from_legacy_database` (dedupe por `(dom_key, prefu)`, por volta da linha 342-344).
- `education_framework_seeder.py` — `_upsert_assessment_items` (agrupa de novo por `(domain_key, prefu)` ou `(dimension_key, prefu)`, por volta da linha 146-200).

Com ~5 dimensões × 9 domínios × 2 tempos, isso devora a maior parte das 162 perguntas reais — que foram fruto de estudo real de equipe pedagógica e cobrem nuances distintas dentro do mesmo domínio. **O usuário confirmou: isso precisa ser preservado integralmente, pergunta por pergunta, cada uma com nota própria.**

Boa notícia confirmada na leitura de `backend/app/database/models.py` via `assessment_service.py`: `AssessmentResponse` já grava resposta **por item individual** (`assessment_item_id`, `selected_value` float, `raw_response` JSONB livre) — não há nenhuma limitação de schema nem constraint de unicidade forçando colapso. O problema está 100% na camada de carga/seed, não no modelo de dados de resposta.

**Também confirmado:** `ctdi_quest` no PanelDX tem um flag `presurvey_ques` — marca quais perguntas compõem uma amostra representativa menor, usada pra uma análise rápida tipo "freemium". **O usuário pediu pra preservar esse flag também** (não construir o fluxo de freemium agora — só não perder a marcação de quais itens são a amostra, pra poder construir isso depois sem precisar voltar no banco legado de novo).

**Além da fidelidade de dados, o usuário quer o agente conversacional de volta.** No PanelDX, `AssessmentMasterAgent` (`ai_engine/agents/assessment_master_agent.py`, Bedrock Claude Sonnet) conversava por tema (não pergunta por pergunta como um formulário), mas por trás atribuía nota individual a cada pergunta coberta pela conversa — com checagem de coerência entre nota e justificativa (`_futuro_coherence_issue`, por volta da linha 146 — ex.: rejeita nota alta de adoção numa dimensão Futuro quando a justificativa textual diz "sem verba") e lógica de cobertura que só pergunta o que ainda falta (`_coverage`, por volta da linha 73). Isso **não existe hoje no Chamelleon** — `assessment_service.py` é puramente formulário, sem nenhuma chamada a IA na coleta (a IA só entra depois, no `td_genesis_service.py`, pra gerar o plano).

O Chamelleon já tem o cliente de IA pronto e em uso — `app/infrastructure/ai_client.py`, função `invoke_claude(prompt, max_tokens, *, system=None, temperature=0.5) -> str`, via AWS Bedrock (`BEDROCK_MODEL_ID`, hoje Claude Sonnet 4). **Reaproveite esse cliente — não crie uma integração de IA paralela.** Hoje ele só aceita um `prompt` de string única (sem histórico de conversa estruturado); vai precisar ser estendido.

Antes de codar, **investigue e confirme** (não assuma):
- `backend/app/database/models.py` — campos exatos de `AssessmentItem` (confirme se já existe algo tipo `legacy_id_ques`, ou precisa ser criado pra servir de chave de dedupe estável) e de `AssessmentResponse` (confirme o shape exato de `raw_response` em uso hoje, pra decidir onde cabe a justificativa textual sem quebrar leitura existente).
- O PanelDX real: leia `ai_engine/agents/assessment_master_agent.py` por completo (519 linhas) — a lógica exata de `_coverage` (linha ~73) e `_futuro_coherence_issue` (linha ~146). Confirme se a checagem de coerência é regra determinística (regex/keyword) ou uma segunda chamada de IA — replique o mecanismo real, não invente um novo.
- `legacy_quest_loader.py` e `education_framework_seeder.py` por completo, pra fazer o fix de dedupe com segurança (confirme todos os pontos de agrupamento, não só os citados acima).
- `backend/.env.example` e o `.env` do PanelDX (`C:\Projetos\PanelDX\.env`) — pra configurar `LEGACY_QUEST_DATABASE_URL` corretamente (host/porta/credenciais do Postgres real do PanelDX, hoje em `127.0.0.1:5433` segundo o `.env` do PanelDX — confirme usuário/senha/nome do banco).
- `ctdi_rubricas` no PanelDX (`schema_paneldx.sql`, por volta da linha 1081) — confirme se o rótulo+descrição de cada grau 0-5 por pergunta também está sendo preservado fielmente no Chamelleon hoje, ou se também foi achatado em algum lugar. Se não existir campo pra isso em `AssessmentItem`, será preciso adicionar.

## Parte A — Fidelidade total do banco de perguntas

### A1. Modelo

Em `AssessmentItem`, garanta (adicione se faltar):
- Uma chave estável de origem legada (ex.: `legacy_id_ques`) — é a chave de dedupe correta, **uma linha por pergunta real do PanelDX**, não por domínio/tempo.
- `is_presurvey_item` (boolean, default `False`) — espelha `presurvey_ques`.
- Campo(s) pra rubrica completa por grau (0-5, rótulo + descrição) — se não existir, adicione como JSONB (lista de 6 entradas `{grade, label, description}`), seguindo o padrão JSONB já usado no projeto pra evitar migração destrutiva.

### A2. Correção do dedupe

Em `legacy_quest_loader.py` (`_load_from_legacy_database`, `_load_la_from_legacy_database`) e `education_framework_seeder.py` (`_upsert_assessment_items`): troque a chave de agrupamento/dedupe de `(dim_key, dom_key, prefu)` / `(dom_key, prefu)` / `(dimension_key, prefu)` para a chave estável por pergunta (`legacy_id_ques`). Cada pergunta real distinta do PanelDX deve virar uma linha própria em `AssessmentItem`, mantendo dimensão, domínio, tempo (P/F), rubrica completa, e o flag `is_presurvey_item`.

### A3. Configuração e re-seed

Configure `LEGACY_QUEST_DATABASE_URL` no `.env` do Chamelleon apontando pro Postgres real do PanelDX (local, alcançável normalmente pelo Cursor rodando na sua máquina). Rode novamente o fluxo de seed (`ensure_education_framework` ou equivalente) contra o banco real, e confirme que o catálogo resultante tem a contagem completa de perguntas (não mais ~11, nem o template genérico de `FRAMEWORK_KNOWLEDGE["LA"]`).

## Parte B — Agente conversacional

### B1. Cliente de IA — suportar conversa

Estenda `invoke_claude` em `app/infrastructure/ai_client.py` pra aceitar um parâmetro opcional `messages: list[dict] | None` (lista de `{"role": ..., "content": ...}`), usado no lugar de `prompt` quando presente, mantendo compatibilidade total com as chamadas existentes do `td_genesis_service.py` (que continuam passando só `prompt`).

### B2. Serviço de conversa

Novo serviço (ex.: `assessment_conversation_service.py`):
- **Cobertura**: a partir das `AssessmentResponse` já gravadas na submission/draft ativa, calcule quais `AssessmentItem` do framework ainda não têm resposta — agrupado por tema (dimensão/domínio), pra guiar a conversa pro que falta.
- **Turno de conversa**: monta um `system` prompt descrevendo o tema atual e as perguntas (com suas rubricas 0-5) ainda sem resposta dentro dele; o histórico da conversa (`messages`) vai junto; pede ao Claude, ao final de cada turno, pra retornar (além do texto conversacional pro usuário) um bloco estruturado (JSON) propondo `{assessment_item_id: {selected_value, justification}}` pra tudo que já ficou claro na conversa até agora — só o que tiver confiança suficiente, não force resposta pra tudo de uma vez.
- **Checagem de coerência**: replique o mecanismo real encontrado em `_futuro_coherence_issue` do PanelDX (determinística ou via IA, conforme a investigação confirmar) antes de persistir uma resposta de tempo Futuro. Se houver incoerência, não persista — devolva a pergunta de esclarecimento pro usuário na conversa.
- **Persistência**: grave as respostas extraídas usando o mesmo caminho já existente (`AssessmentService._upsert_responses` ou equivalente — reaproveite, não duplique a lógica de upsert), incluindo a justificativa no `raw_response` (ou campo novo, se a investigação do item A1 indicar que vale separar).

### B3. Rotas e frontend

- Nova rota (ex.: `POST /api/assessment/conversation/message`) recebendo a mensagem do usuário + tema atual, retornando a resposta da IA + quais itens foram atualizados nesse turno + cobertura restante.
- Tela de chat por tema (dimensão/domínio), mostrando progresso de cobertura (ex.: "7 de 12 perguntas deste tema respondidas"). Perguntas não cobertas pela conversa continuam disponíveis no formulário atual como complemento — **não force 100% da coleta via chat**; é um caminho a mais, não substituição total do formulário (quem preferir preencher manualmente continua podendo).

## O que NÃO fazer

- Não mude o schema de `AssessmentResponse` de forma destrutiva — extensão aditiva (JSONB, campo novo nullable) apenas.
- Não invente uma integração de IA nova — estenda `invoke_claude`.
- Não remova o formulário atual — o chat é complementar.
- Não construa o fluxo de freemium/análise rápida agora — só preserve o flag `is_presurvey_item`, a construção do fluxo fica pra depois.
- Não mexa no motor de maturidade (`paneldx_maturity_calculator.py`) nem na camada Atividade/OKR (Prompt 17, já fechada).

## Smoke test esperado

| Caso | Resultado esperado |
|---|---|
| Configurar `LEGACY_QUEST_DATABASE_URL` e rodar o seed | `AssessmentItem` do framework de educação reflete a contagem real de perguntas do PanelDX, não ~11 |
| Duas perguntas do mesmo domínio+tempo, textos diferentes | Ambas viram linhas distintas (dedupe não as funde) |
| Pergunta marcada `presurvey_ques=true` no legado | `is_presurvey_item=True` no Chamelleon |
| Rubrica de uma pergunta (6 graus) | Preservada integralmente, visível no formulário |
| Iniciar conversa num tema com 5 perguntas pendentes | IA conversa naturalmente; ao fim do turno, retorna propostas de nota só pro que ficou claro |
| Resposta Futuro incoerente com justificativa (ex.: nota alta + "sem verba") | Não persiste; IA pede esclarecimento |
| Tema com itens não cobertos pela conversa | Seguem disponíveis no formulário normal |
| Reabrir o draft depois de uma sessão de chat | Respostas gravadas pela conversa aparecem no formulário como já preenchidas |
