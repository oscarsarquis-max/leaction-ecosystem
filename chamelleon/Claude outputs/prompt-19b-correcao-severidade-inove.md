# Prompt 19b — Correção: severidade do evento inove4us fora da escala real

## Contexto

No Prompt 19, assumi (e sinalizei como decisão a revisar) que `aula interrompida` e `substituição` virariam severidade `Alerta`/`Atencao`. Isso foi um erro meu: não conferi a escala real de severidade já em uso no `KaizenTicket` antes de inventar dois valores novos. A escala real do resto do quadro Kaizen é **Crítica / Alta / Média / Baixa** (confirmada nos Prompts 13/14 — ex.: acidente/EPI = Crítica).

## O que corrigir

Em `GembaIngestionService.ingest_inove_event`, troque o mapeamento de severidade pra usar a escala real:
- `interrompida` → **Alta** (disrupção ativa em andamento, exige atenção em curto prazo, mas não é risco de segurança como os eventos que já usam Crítica)
- `substituicao` → **Média** (lacuna administrativa, já tem algum encaminhamento — menos urgente que uma aula ativamente interrompida)

Isso é a minha melhor suposição, não conhecimento de domínio educacional — **se a gravidade relativa entre os dois fizer mais sentido invertida, ou se algum desses casos merecer Crítica (ex.: se "interrompida" cobrir também evacuação/emergência), ajuste e me avise o motivo**, pra eu já levar isso em conta na próxima vez que eu propuser um mapeamento de severidade.

Confirme que não há nenhum outro ponto do código (frontend do Kaizen, filtros, badges de cor) que hoje espera literalmente os valores `Alerta`/`Atencao` — se houver, ajuste junto pra não quebrar com a troca de enum.

## Smoke test esperado

| Caso | Resultado esperado |
|---|---|
| Aula `interrompida` sincronizada | Ticket com severidade `Alta` |
| Aula `substituicao` sincronizada | Ticket com severidade `Média` |
| Badge/filtro do Kaizen pros dois casos | Aparece igual aos demais tickets `Alta`/`Média` do sistema, sem tratamento especial |
