# Gestão — publicações

Uma linha por deploy, daqui para frente.

- 2026-12-04 — imagem `lojadepaes-gestao:035b-20261204` (GESTAO-035B).
- 2026-12-05 — imagem `lojadepaes-gestao:036-20261205`, commit `67c7b2da` (GESTAO-036, planos lidos do catálogo do Hub).
- 2026-12-05 — revisão `0018_plano_do_catalogo` no banco `gestao`. Dump antes: `/opt/lojadepaes-gestao/backups/gestao-20261205T214012Z.dump`.
- 2026-12-05 — republicação de `lojadepaes-gestao:036-20261205` com `gestao-api-a` e `gestao-api-b`, sem queda. Tag `gestao-deploy-sem-queda`.
- 2026-12-05 — imagem `lojadepaes-gestao:037-20261205`, commit `35a93618` (HIDRA-03, teor de água na hidratação). Migração `0019_umidade`. Dump antes: `/opt/lojadepaes-gestao/backups/gestao-20261206T000642Z.dump`. Sonda do Gestão e da Loja durante a troca: zero respostas diferentes de 200. Teor gravado só no Leite integral e nos Ovos da demo.
- 2026-12-06 — script passa a falhar com erro se não for root, se não ler os env, ou se os contêineres não ficarem healthy na imagem pedida.
- 2026-12-06 — imagem `lojadepaes-gestao:central01-20261206`, commit `480f17bf` (CENTRAL-01). CORS só no GET `/api/v1/planos`, origens `https://centraldopadeiro.com.br` e `https://www.centraldopadeiro.com.br`, sem credencial. Troca sem queda; imagem anterior `lojadepaes-gestao:037-20261205`. Sonda do Gestão e da Loja durante a troca: 36 respostas, zero diferentes de 200.
- 2026-12-15 — imagem `lojadepaes-gestao:integ01-20261215` (INTEG-01). Pedido já concluído na Loja entra na demanda e pode virar ordem de produção. Sem migração.
- 2026-12-15 — imagem `lojadepaes-gestao:ficha01-20261215`, commit `fec40a13`, tag `gestao-prod-2026-12-15-ficha01` (FICHA-01). Migração `0020_funcoes`, só a tabela `organizacao_funcoes`. Imagem anterior `lojadepaes-gestao:integ01-20261215`. Dump antes: `/opt/lojadepaes-gestao/backups/gestao-20261215T134410Z-ficha01.dump`. Gabaritos em `/opt/lojadepaes-gestao/gabaritos/`. Comparar: iguais. Sonda do Gestão e da Loja durante a troca: 88 respostas, zero diferentes de 200. Chave `ficha_tecnica` ligada só na demo.
- 2026-12-15 — imagem `lojadepaes-gestao:ficha02-20261215`, commit `ba768180`, tag `gestao-prod-2026-12-15-ficha02` (FICHA-02). Sem migração. Imagem anterior `lojadepaes-gestao:ficha01-20261215`. Gabaritos em `/opt/lojadepaes-gestao/gabaritos/` (os do FICHA-01 ficaram como `antes-ficha01.json` e `depois-ficha01.json`). Comparar: iguais. Sonda do Gestão e da Loja durante a troca: 428 respostas, zero diferentes de 200. Chave `ficha_tecnica` continua só na demo.
- 2026-12-15 — imagem `lojadepaes-gestao:ficha03-20261215`, commit `b9d40538`, tag `gestao-prod-2026-12-15-ficha03` (FICHA-03). Sem migração. Imagem anterior `lojadepaes-gestao:ficha02-20261215`. Comparar: iguais. Sonda do Gestão e da Loja durante a troca: 158 respostas, zero diferentes de 200. Chave `ficha_tecnica` continua só na demo.
