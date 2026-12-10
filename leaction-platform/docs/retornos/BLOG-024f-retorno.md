# BLOG-024f — retorno

**Branch:** `feat/blog-025`  
**Tela:** `https://actionhub.com.br/dashboard/cms/sugestoes`  
**Captura:** `C:\Projetos\claude\2026-11-08-lepain-blog\evidencias\BLOG-024f\cms-sugestoes.png`  
Nada foi publicado nesta rodada.

## 1. Diagnóstico

A fila às 08:46 estava vazia de propósito do filtro, e o resumo da rodada não voltava depois que a tela das abas desmontava. As duas coisas juntas são o que o Oscar viu: progresso com várias matérias lidas e, no fim, só “Nenhuma sugestão pendente”.

A lista pede `status = sugestao`, seção Right Now, destino LePain, e esconde o que já venceu (48 h). O resumo (“N novas · M descartadas”) existia só na memória do componente. Trocar de aba ou recarregar apagava essa memória. A rodada 30 estava `done` no banco, com o resumo completo. A tela nova do BLOG-025 (Posts, Receitas, Enquetes, Sugestões) desmonta a página ao sair dela, então o resumo do 024e sumia.

### O par das 07:00

A rodada automática 29 (10/12 07:00) gravou 1 par, ids 58 (PT) e 59 (EN): “Pão francês pode virar patrimônio cultural imaterial do Brasil”, fonte Capixaba da Gema, destino LePain, seção Right Now. O insert nasce `sugestao`. Na hora da consulta o par já estava `publicado` (não vencido). Por isso não entra na fila de pendentes. A rodada manual 30 (10/12 08:46) criou 0 pares. Não havia sugestão pendente para mostrar.

### Rodadas das 07:00 desde 27/11

Uma automática por dia, todas `done`. Nenhum timeout do Bedrock. “Lidas” é o que sobrou depois de idade, palavra-chave e dedupe (`progress.materias`). “Com texto” é o que chegou a ser lido. “Nota ≥ 7” é a aprovação editorial, antes do rascunho. Muitas dessas ainda morrem na validação (título acima de 70 caracteres ou número inventado no resumo em inglês), então “criadas” fica abaixo de “nota ≥ 7”.

| Quando | Rodada | Lidas | Com texto | Nota ≥ 7 | Criadas | Wiki |
|---|---|---|---|---|---|---|
| 27/11 07:00 | 5 | 18 | 8 | 4/8 | 0 | 0 |
| 28/11 07:00 | 6 | 21 | 10 | 7/10 | 2 | 1 |
| 29/11 07:00 | 7 | 12 | 5 | 2/5 | 2 | 2 |
| 30/11 07:00 | 8 | 20 | 13 | 9/13 | 2 | 0 |
| 01/12 07:00 | 11 | 21 | 13 | 8/13 | 0 | 0 |
| 02/12 07:00 | 12 | 19 | 11 | 5/11 | 0 | 0 |
| 03/12 07:00 | 14 | 20 | 12 | 6/12 | 0 | 0 |
| 04/12 07:00 | 16 | 17 | 7 | 5/7 | 0 | 0 |
| 05/12 07:00 | 18 | 13 | 5 | 2/5 | 1 | 0 |
| 06/12 07:00 | 20 | 22 | 9 | 5/9 | 0 | 0 |
| 07/12 07:00 | 21 | 29 | 13 | 8/13 | 0 | 0 |
| 08/12 07:00 | 24 | 19 | 9 | 6/9 | 0 | 0 |
| 09/12 07:00 | 26 | 28 | 13 | 5/13 | 0 | 0 |
| 10/12 07:00 | 29 | 31 | 16 | 8/16 | 1 | 0 |
| 10/12 08:46 manual | 30 | 30 | 15 | 7/15 | 0 | 0 |

O grosso do descarte, em toda rodada, é matéria antiga (42 a 60), antes de virar candidata. Em seguida vêm paywall, nota abaixo de 7, validação do rascunho e verbete curto. Link conferido depois do texto (`link`) foi 0 em todas. Página bloqueada ou removida (`http_4xx`) aparece em quase todos os dias, em geral 1 a 3. Bedrock falhou uma vez em alguns dias (03/12 a 10/12), sem derrubar a rodada.

Na manual das 08:46 os descartes foram: 54 antigas, 11 paywall, 8 fora do tema, 8 validação, 3 fora do assunto, 3 página bloqueada, 3 verbetes indisponíveis, 2 repetidas, 1 sem texto, 1 falha do redator. Notas 6 e 5 estavam no editorial e não iam para a tela.

### Por que a Wikipédia não garantia uma sugestão

Toda rodada tentou. O extrato pedia só a introdução (`exintro`) e rejeitava texto com menos de 300 caracteres, então Baguete, Fermentação natural e Croissant voltavam “indisponível” quase todo dia. Broa de milho estourava o título de 70 caracteres. Pão (e às vezes Pão de ló / Pão de queijo) caía em “números do resumo em inglês ausentes no texto”. Esse segundo caso somava em validação, não em `wikipedia`, e o resumo não dizia que a curiosidade tinha falhado.

As que passaram foram gravadas e depois saíram da fila: 28/11 Pão francês, 29/11 Pão de ló e Pão de queijo. Estão `descartado` porque a sugestão vence em 48 h. Não havia verbete “não tentado”. Havia verbete que não sobrevivia, e os que sobreviveram já tinham expirado.

## 2. O que mudou

- O resumo da última rodada concluída volta com a lista. Fica até a próxima rodada terminar, mesmo com zero sugestões. A linha fica “0 novas · 31 descartadas: …”. Se nenhuma curiosidade entrar, o motivo entra nessa linha.
- Com menos de 5 sugestões, “Quase lá” mostra até 5 matérias de nota 5 ou 6 (título, fonte, nota e o motivo da IA) e o botão Trazer para a fila. O botão relê o link, confere se está no ar e grava o par PT/EN com as mesmas validações de link, texto e data. Não publica.
- Toda rodada tenta pelo menos uma curiosidade de verbete não usado nos últimos 30 dias. O extrato agora pede até 1500 caracteres, não só a introdução. Título longo demais é encurtado no limite antes da validação. Se o redator já tiver falhado nas notícias, ainda há uma tentativa.

## Verificação

| Item | Resultado |
|---|---|
| Testes | `cms-sugestoes.test.js` 39 pass (zero novas, Quase lá 5–6, Trazer para a fila grava PT/EN, curiosidade com título longo e falha de validação no resumo). `cms-right-now` + `cms-posts` 18 pass |
| Produção | Rodada manual 33, `done`. 4 novas (inclui Broa de fubá, Wikipédia). Quase lá: nota 6 (Nova Era News) e nota 5 (Diário do Sudoeste da Bahia). Nada publicado |
| Deploy | Overlay dos arquivos desta rodada, sem `deploy-remote.ps1`. Build `nGkE3UPGrKafCzBmyw0QA`. Durante o reload, `HEALTH_NON_200=0`. Gateway, frontend e marketplace em 200 |
| SSH | Aberto só para o IP atual no passo 0. Fechado no fim |
