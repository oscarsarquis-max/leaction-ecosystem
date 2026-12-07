# Prompt 25 — Levar o dicionário semântico pro Kaizen e pra sincronização operacional

## Contexto

Item 4 da ordem de ataque da auditoria de UX. O Chamelleon já tem um dicionário de rótulos por setor (`frontend/src/utils/industryLabels.js`, `getIndustryLabels(industryType)`), usado corretamente em `OperationalSitesManager.jsx` e `OperationalPlanning.jsx` pra trocar "Canteiro"/"Loja"/"Unidade Escolar" conforme o setor do tenant. Mas esse padrão não chegou em todo lugar: o quadro Kaizen ainda fala "Canteiro" direto, sem checar o setor — vai ficar visivelmente errado assim que dado de educação (via inove4us) ou de outro setor começar a aparecer ali.

**Restrição: só mexa em `C:\Projetos\chamelleon`.**

## O que já achei (grounding, confirme o resto antes de agir)

Ocorrências hardcoded de "Canteiro"/"Diário de Obra" fora do contexto de construção civil:

1. `frontend/src/components/KaizenBoard.jsx`:
   - Linha 283 e 379: coluna/rótulo "Canteiro" fixo — deveria usar `getIndustryLabels(...).unit` ou `.nameColumn`, igual já é feito em `OperationalSitesManager.jsx`.
   - Linha 277: "Alertas do Diário de Obra entram automaticamente..." — nomeia o canal de origem específico de construção. O próprio cabeçalho dessa tela já usa o termo genérico "GEMBA · MELHORIA CONTÍNUA" — prefira esse termo guarda-chuva aqui também, em vez de nomear um canal específico de um único setor.
2. `frontend/src/components/kaizen/RecurrenceAndCapPanel.jsx`: linhas 173, 216, 280, 292 — mesma coisa, "Canteiro" fixo em cabeçalho de tabela e em texto de apoio ("Sem canteiro", "padrão categoria + canteiro").
3. `frontend/src/utils/kaizenTicketMeta.js` (linha 33): fallback `'Ocorrência registrada no Diário de Obra'` quando o ticket não tem descrição — isso aparece pra qualquer ticket, inclusive os que vêm do inove4us (educação). Ajuste pro termo genérico ou condicione à origem real do ticket.

## O que investigar e decidir (não dá pra assumir sem checar)

4. `frontend/src/pages/OperationalSitesManager.jsx` (linhas 112, 148, 165) e `frontend/src/pages/OperationalPlanning.jsx` (linhas 228, 233, 246-247, 309): mensagens de sincronização que nomeiam "Diário de Obra" especificamente (ex.: `${labels.unit} criado(a) e sincronizado(a) com o Diário de Obra`) **aparecem pra qualquer setor**, não só construção — confirmei que essas duas telas não têm nenhum filtro por `industry_type` que esconda esse botão/mensagem fora da construção civil. Investigue no backend: essa sincronização (`apps\start-diario-obra.ps1`, endpoint de sync) é uma integração que só existe/faz sentido pra construção civil, ou é um mecanismo genérico que algum dia vai ter equivalente pra outros setores?
   - Se for **só de construção**: esconda o botão/mensagem de sincronização quando `industry_type` não for construção (mesma lógica condicional que já existe pro campo de `inove_instituicao_id`, linha ~285 de `OperationalSitesManager.jsx` — siga o mesmo padrão).
   - Se for um mecanismo que **deveria existir** pra outros setores também (ex.: educação sincronizando com alguma coisa equivalente no futuro): não invente a integração agora — só generalize o texto (algo como "sincronizado com o sistema de campo") e registre no relatório que a integração em si ainda não existe pra outros setores.

## O que NÃO fazer

- Não mexa na integração real com o Diário de Obra nem com o inove4us — só na camada de texto/exibição.
- Não invente nenhuma sincronização nova pra outros setores.
- Não mude nada fora de `C:\Projetos\chamelleon`.

## Smoke test esperado

| Caso | Resultado esperado |
|---|---|
| Quadro Kaizen de um tenant de construção | Continua mostrando "Canteiro" normalmente |
| Quadro Kaizen de um tenant de educação (ou qualquer outro setor) | Mostra o rótulo certo do setor (ex.: "Unidade Escolar"), não "Canteiro" |
| Texto de introdução do quadro Kaizen | Usa o termo genérico "Gemba", não nomeia um canal de um único setor |
| Ticket Kaizen sem descrição, de origem inove4us | Fallback não diz "Diário de Obra" |
| Tela de Unidades/Planejamento de um tenant não-construção | Botão/mensagem de sincronização com Diário de Obra some ou usa texto genérico, conforme o que você confirmar no backend |
