# Prompt 26 — 162 perguntas não cabem numa lista sempre aberta

## Contexto

Item 5 da ordem de ataque da auditoria de UX. Investiguei a fundo antes de escrever este prompt (`Assessment.jsx`, `AssessmentConversation.jsx`, `Questoes.jsx`) pra não propor um redesenho genérico.

**Restrição: só mexa em `C:\Projetos\chamelleon`.**

## O que já confirmei no código

**`frontend/src/pages/Assessment.jsx`**: a lista de perguntas é renderizada **sempre toda aberta, de uma vez** — `dimensions.map(...)` (~linha 538) abre um `<section>` por dimensão e, dentro, `(dimension.items || []).map(...)` (~linha 549) renderiza **todas as perguntas de todas as dimensões**, sem acordeão, sem paginação, sem indicador de "pergunta atual". Pra um framework de 162 perguntas isso é uma rolagem única e enorme. Não existe estado de "item atual" nem posição — só `answers`/`notes` (acerto por id) e um progresso agregado único (`progressPct`, ~linhas 245-247).

**`frontend/src/components/assessment/AssessmentConversation.jsx`**: o chat já agrupa as perguntas por tema (dimensão × domínio) numa lógica própria (~linhas 4-31) — **uma segunda lógica de agrupamento, diferente** da que `Assessment.jsx` já usa (que agrupa só por dimensão). O texto da própria tela (~linha 82-84) diz literalmente "o que não entrar aqui continua no formulário, logo abaixo" — mas "logo abaixo" hoje é as 162 perguntas inteiras, sempre expandidas. Ou seja: o usuário responde pelo chat, vê o rádio marcado, e ainda assim precisa rolar por todas as 162 (respondidas ou não) pra terminar ou conferir. O chat não reduz a superfície de atenção, só soma mais uma em cima dela.

**`frontend/src/pages/Questoes.jsx`** (catálogo do sysadmin): já agrupa por **framework** via abas (~linhas 342-363, com contador por aba). Mas dentro de cada aba é uma tabela única (`QuestionsTable`, ~linhas 29-78) com todas as linhas daquele framework de uma vez — sem agrupar por dimensão/domínio, só com busca por texto livre (~linhas 18-27).

**Não existe nenhuma biblioteca de acordeão/paginação no projeto.** O único collapsible nativo (`<details>/<summary>`) do código inteiro está em `FrameworkBuilder.jsx` (~linhas 767-785), feito à mão com Tailwind, sem componente compartilhado.

## O que fazer

### 1. Unifique os dois agrupamentos em um só
Hoje existem duas lógicas de "tema" calculadas separadamente a partir dos mesmos itens: a de `Assessment.jsx` (só por dimensão) e a de `AssessmentConversation.jsx` (dimensão × domínio, ~linhas 4-11). Extraia a lógica de `AssessmentConversation.jsx` (mais específica) pra um util compartilhado e use-a nos dois lugares — chat e formulário devem concordar sobre o que é "um tema".

### 2. Crie um `<CollapsibleSection>` compartilhado
Baseado no padrão `<details>/<summary>` que já existe em `FrameworkBuilder.jsx:767-785` — extraia pra um componente reutilizável (ex.: `frontend/src/components/common/CollapsibleSection.jsx`) com cabeçalho (título + contador tipo "12/12 respondidas") e conteúdo recolhível.

### 3. Recolha o formulário por tema em `Assessment.jsx`
Troque o bloco sempre-expandido (~linhas 538-625) por um `<CollapsibleSection>` por tema. Regra de abertura inicial, derivada do estado `answers` que já existe (sem precisar de estado novo além de um `Set` de temas abertos): tema com todas as perguntas respondidas começa **recolhido**, mostrando só a contagem; o primeiro tema com pendência começa **aberto**. O usuário pode abrir/fechar manualmente qualquer tema pra revisar.

### 4. Faça o chat ser a superfície principal, não uma camada a mais
O chat deve focar no tema atualmente aberto (mesmo tema do passo 3), e os outros temas ficam recolhidos em uma linha de resumo — não duplicados por inteiro embaixo. Ajuste o texto de `AssessmentConversation.jsx` (~linha 82-84) pra refletir o novo comportamento: "o que não entrar aqui fica recolhido no tema correspondente, abra pra revisar" (ou frase equivalente), já que "logo abaixo" não faz mais sentido com o recolhimento.

### 5. Agrupe o catálogo do sysadmin em `Questoes.jsx`
Dentro de cada aba de framework, agrupe `filtered` (~linha 180) por dimensão e depois por domínio/eixo, cada grupo como um `<CollapsibleSection>` com contador (mesmo padrão do passo 2, um nível mais fundo que as abas de `tabCounts`, ~linhas 184-192). Adicione filtros de dimensão/domínio em `<select>`, ao lado da busca por texto já existente (~linhas 373-381) — a busca livre continua funcionando como filtro adicional sobre o grupo/dimensão selecionados.

## O que NÃO fazer

- Não adicione nenhuma biblioteca nova (accordion, tabela, paginação) — use `<details>/<summary>` nativo, consistente com o que já existe.
- Não mude a lógica de coleta/gravação de respostas (`handleSelect`, `sendAssessmentConversation`) — só a apresentação/agrupamento visual.
- Não mude nada fora de `C:\Projetos\chamelleon`.

## Smoke test esperado

| Caso | Resultado esperado |
|---|---|
| Abrir "Minha Avaliação" com framework de 162 perguntas | Temas já respondidos começam recolhidos; o próximo tema pendente começa aberto |
| Responder uma pergunta pelo chat | O rádio correspondente aparece marcado dentro do tema (recolhido ou aberto), sem precisar rolar por todas as 162 |
| Abrir manualmente um tema recolhido | Mostra as perguntas daquele tema normalmente, com respostas já salvas |
| Abrir `Questoes.jsx` como sysadmin, framework de educação (162 itens) | Linhas agrupadas por dimensão/domínio, recolhidas por padrão, com contador |
| Filtrar por dimensão no catálogo | Mostra só os grupos daquela dimensão; busca por texto continua funcionando dentro do filtro |
| Framework pequeno (ex.: construção civil, 18 perguntas) | Continua funcional, sem comportamento quebrado pelo agrupamento novo |
