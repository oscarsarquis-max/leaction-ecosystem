# Prompt 22 — Dimensão setorial perdendo a nota (CO/CD) + valores crus vazando pra tela

## Contexto

Testando ao vivo como cliente de construção civil (perfil `engenharia@paneldx.com.br`, framework `construcao-civil-v1`), encontrei dois problemas reais, não só de texto desatualizado:

1. **Bug de dado**: na tela de avaliação (`Minha Avaliação`), a 5ª dimensão (setorial, específica de construção) aparece com o acrônimo **"CO"** ("CO — Construção Civil Action - CO"), com 90/90 perguntas respondidas. No relatório de maturidade (`Painel de Maturidade` → tabela "Scores por Eixo"), a mesma dimensão aparece como **"CD"** ("Construção Civil Action - CD (CD)"), com nota **zerada** (0.00 / 0.00 / Iniciação) — mesmo com a avaliação 100% concluída. A dimensão inteira está sumindo do resultado.
2. Em pelo menos três outras telas, valor cru do backend aparece sem passar por rótulo humano (ex.: "Estágio atual: Execucao" em vez de "Em execução"), e identificadores internos (slug de framework, `[DIM N]`, `Bloco #N`) aparecem direto pro cliente.

**Restrição: só mexa em `C:\Projetos\chamelleon`.**

## Parte A — Investigar e corrigir a dessincronização CO/CD

### O que já sei (grounding, confirme antes de agir)

Em `backend/app/services/framework_builder_service.py`, a dimensão setorial é gravada em **dois lugares dentro do mesmo `Framework.rules_metadata`**:

- Um campo "oficial" no topo: `operational_dimension_acronym` / `operational_dimension_name`.
- Um campo aninhado: `operational_dimension.acronym` / `operational_dimension.name` (dentro do dict `operational_dimension`).

No método `build_framework_for_sector` (~linha 380-412), os campos do topo são gravados **antes** da chamada à IA que gera a proposta real da 5ª dimensão (~linha 442, `_generate_sector_dimension`) — usando `_sector_action_meta(sector)` como valor provisório. Depois que a IA responde, o código só atualiza o campo aninhado `operational_dimension` (~linha 460-463) — **os campos do topo nunca são recalculados**. Já no método `update_framework` (~linha 716-776, fluxo de proposta aprovada), os dois campos são sempre derivados juntos a partir do mesmo `op_dim` (~linha 736-739, via `_build_rules_metadata`), então ali parecem ficar sincronizados.

O relatório de maturidade (`diagnostic_report_service.py` ~linha 171-177) lê o campo do **topo** (`operational_dimension_acronym`). A persistência das perguntas (`_persist_sector_assessment_items`, usada tanto no fluxo direto quanto no de proposta aprovada) usa o campo **aninhado** (`op_dim.get("acronym")`). Se o tenant em questão passou pelo caminho `build_framework_for_sector` direto (sem aprovação de proposta), ou se o framework foi re-gerado/editado em momentos diferentes sem os dois campos serem atualizados juntos, os dois ficam gravados com acrônimos diferentes — e o scoring (`diagnostic_scoring_service.py`, que casa resposta com dimensão via metadata) não encontra as respostas quando agrega pelo acrônimo do relatório.

**Não confirmei no banco qual dos dois valores está certo neste tenant específico** nem qual caminho de código realmente rodou para `construcao-civil-v1`. Isso precisa ser confirmado antes de decidir a direção da correção.

### O que fazer

1. Consulte diretamente o Postgres local: `SELECT rules_metadata FROM frameworks WHERE id = 'construcao-civil-v1';` — confirme os valores reais de `operational_dimension_acronym`, `operational_dimension_name` e de `operational_dimension.acronym`/`operational_dimension.name` (aninhado). Confirme também, em `assessment_items`, qual acrônimo está de fato em `item_metadata.dimension_key` (ou campo equivalente) nos itens da dimensão setorial desse framework.
2. Com os valores reais em mãos, decida qual é a fonte de verdade: o padrão correto é o acrônimo que a IA de fato usou pra gerar e rotular as perguntas (o que está nos itens), já que é isso que o cliente respondeu. Se os campos do topo estiverem desatualizados, corrija-os para bater com o aninhado/com os itens reais — não o contrário.
3. **Elimine a duplicação como fonte de erro futuro**: os campos do topo (`operational_dimension_acronym`/`operational_dimension_name`) não deveriam poder divergir do aninhado. Prefira derivar os campos do topo sempre a partir de `operational_dimension.acronym`/`.name` no momento da leitura (um único ponto de leitura), ou, se for mais seguro agora, garanta que todo caminho de escrita (`build_framework_for_sector`, `update_framework`, qualquer outro que grave `rules_metadata`) atualize os dois juntos, sempre a partir do mesmo valor.
4. Depois da correção, recalcule/atualize o relatório de maturidade do tenant `construcao-civil-v1` (ou rode o fluxo que o relatório usa para montar a tabela) e confirme que a dimensão setorial deixa de aparecer zerada e passa a refletir as 90 respostas reais.
5. Confira se esse mesmo problema existe em outro framework/tenant já publicado (rode a mesma consulta para os frameworks de outros setores que já passaram pelo Framework Builder) — não assuma que é exclusivo da construção civil.

## Parte B — Valores crus vazando pra tela (achados ao vivo, não é build antigo)

1. `frontend/src/components/td/TdSprintRationaleModal.jsx` (~linha 158): `{audit.kanbanStage}` é renderizado direto, sem passar por rótulo. Mapeie pro rótulo humano (mesmo padrão usado por `TD_STAGE`/rótulos já existentes em `frontend/src/constants/td.js` — reaproveite, não crie um segundo dicionário). Confira se `audit.onda` e `audit.swotType`, logo acima no mesmo arquivo, têm o mesmo problema.
2. Painel de Maturidade (`frontend/src/pages/...` — identifique o componente certo): o framework aparece como slug técnico cru (`construcao-civil-v1`) em vez de um nome de exibição. Troque pelo nome humano do framework (ex.: `Framework.name`, já existe gravado).
3. Canto superior direito da tela (sessão ativa): o nome exibido da organização aparece como "LEACTION" genérico em todas as contas de teste, em vez do nome real do tenant (ex.: "Engenharia Demo"). Investigue de onde vem esse rótulo e corrija para mostrar o nome real da organização logada.
4. Cards de sprint (tanto no backlog do Plano Diretor quanto no Kanban de Implementação — mesmo componente de card, corrija uma vez só): o título da atividade aparece repetido — como cabeçalho, de novo como um link/chip logo abaixo com o mesmo texto, e uma terceira vez dentro da caixa "Acoplamento Metodológico" ao abrir o painel de execução. Remova a redundância, mantendo só uma exibição do título por nível de contexto. Também avalie se o prefixo `[DIM N]` e o `Bloco #N` precisam aparecer crus pro cliente final, ou se deveriam ficar só em modo consultor/sysadmin (sua decisão de design, mas registre o que escolheu e por quê).

## O que NÃO fazer

- Não mexa em nada fora de `C:\Projetos\chamelleon`.
- Não invente um valor de acrônimo novo — use o que realmente está nos itens/respostas já gravados.
- Não apague nem recrie o framework/tenant de teste — corrija os dados existentes.

## Smoke test esperado

| Caso | Resultado esperado |
|---|---|
| Consultar `rules_metadata` de `construcao-civil-v1` no Postgres | `operational_dimension_acronym` bate com o acrônimo real dos itens |
| Abrir Painel de Maturidade do tenant de construção | A dimensão setorial mostra nota real (não 0.00/0.00/Iniciação) |
| Abrir painel de execução de uma sprint | "Estágio atual" mostra rótulo humano, não `execucao`/`em_andamento` cru |
| Ver framework no painel | Nome de exibição humano, não o slug técnico |
| Ver sessão ativa no canto superior | Nome real da organização, não "LEACTION" genérico |
| Ver card de sprint no backlog/Kanban | Título aparece uma única vez por nível de contexto |
| Rodar a mesma checagem em outro framework/setor já publicado | Mesma consistência entre os campos do topo e os aninhados |
