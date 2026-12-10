# BLOG-024g — retorno

**Branch:** `feat/blog-025`  
**Captura:** `C:\Projetos\claude\2026-11-08-lepain-blog\evidencias\BLOG-024g\cms-link-erro.png`  
**Publicada:** Broa de fubá (Wikipédia), par 66/67. As outras três de hoje continuam na fila.

## 1. Diagnóstico

A checagem em produção era um `GET` (não `HEAD`), com User-Agent de Chrome, timeout de 15 s e redirecionamento. Só HTTP 200 passava. O Publicar devolvia o texto fixo "link indisponível (HTTP ≠ 200)" no topo da página, sem o card e sem o código.

Na geração, as três matérias de feed só entram na fila se esse `GET` devolve 200. A curiosidade da Wikipédia não passa por essa checagem: o verbete é gravado direto. Por isso a Broa chegou na fila e o Publicar foi o primeiro a medir o link.

Medido de novo no Hub, com o mesmo `GET` e o mesmo User-Agent, e um `HEAD` só para comparar (o código não usa `HEAD`):

| Sugestão | Link | Geração | Publicar (`GET`) | `HEAD` |
|---|---|---|---|---|
| Rabanada de forno (Catraca Livre) | https://catracalivre.com.br/gastronomia/rabanada-forno-sem-fritura-pao-amanhecido-calda-leite/ | 200 (senão não entrava) | 200 | 200 |
| Mãe e filha, padaria em Umuarama (OBemdito) | https://obemdito.com.br/noticia/479688/padaria-mae-e-filha-umuarama | 200 | 200 | 200 |
| Panificadora Buriti, Prêmio Baker Top (GazetaMT) | https://gazetamt.com.br/28/11/2026/panificadora-rondonopolitana-recebe-premio-baker-top-brasil-como-destaque-de-2026/ | 200 | 200 | 200 |
| Broa de fubá (Wikipédia) | https://pt.wikipedia.org/wiki/Broa_de_milho | não checado | **429** | 200 |

O clique que o Oscar viu bate com a Broa: o `GET` levou 429 (a Wikipédia recusou o volume), o código exigia 200, e a tela não dizia qual card. O `HEAD` dessa URL responde 200, mas não é o método da checagem.

## 2. Correção

Geração, Trazer para a fila e Publicar usam a mesma função. `GET`, redirecionamento, timeout de 10 s, User-Agent de navegador. Em `*.wikipedia.org`, `LePainBot/1.0 (https://lepain.lojadepaes.com.br)`.

Bloqueia 404, 410, 5xx, DNS e falha de conexão. 401, 403, 405 e 429 seguem e o código fica no log. Se bloquear de verdade, o motivo aparece no card ("o link responde 404"), com o link clicável e o botão **Publicar mesmo assim**.

## Verificação

| Item | Resultado |
|---|---|
| Testes | `cms-sugestoes.test.js` 44 pass. 200, 403 e 429 seguem; 404, 410 e 5xx bloqueiam com o motivo; redirecionamento chega no 200; Publicar mesmo assim grava o par |
| Produção | Broa de fubá publicada. No ar em `/pt/right-now` e `/en/right-now` |
| Captura | Card da Rabanada com o link forçado em 404: motivo, link e Publicar mesmo assim. O link original foi restaurado; ela continua sugestão |
| Deploy | Overlay, sem `deploy-remote.ps1`. Build `_9If8M9tFHrIJQ2frUU2A`. `HEALTH_NON_200=0`. Gateway, frontend e marketplace em 200 |
| SSH | Aberto só para o IP atual. Fechado no fim |
