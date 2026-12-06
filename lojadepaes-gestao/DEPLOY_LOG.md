# Gestão — publicações

Uma linha por deploy, daqui para frente.

- 2026-12-04 — imagem `lojadepaes-gestao:035b-20261204` (GESTAO-035B).
- 2026-12-05 — imagem `lojadepaes-gestao:036-20261205`, commit `67c7b2da` (GESTAO-036, planos lidos do catálogo do Hub).
- 2026-12-05 — revisão `0018_plano_do_catalogo` no banco `gestao`. Dump antes: `/opt/lojadepaes-gestao/backups/gestao-20261205T214012Z.dump`.
- 2026-12-05 — republicação de `lojadepaes-gestao:036-20261205` com `gestao-api-a` e `gestao-api-b`, sem queda. Tag `gestao-deploy-sem-queda`.
- 2026-12-05 — imagem `lojadepaes-gestao:037-20261205`, commit `35a93618` (HIDRA-03, teor de água na hidratação). Migração `0019_umidade`. Dump antes: `/opt/lojadepaes-gestao/backups/gestao-20261206T000642Z.dump`. Sonda do Gestão e da Loja durante a troca: zero respostas diferentes de 200. Teor gravado só no Leite integral e nos Ovos da demo.
- 2026-12-06 — script passa a falhar com erro se não for root, se não ler os env, ou se os contêineres não ficarem healthy na imagem pedida.
