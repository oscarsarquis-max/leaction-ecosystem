# Prompt 27 — Reinstalar o frontend e finalmente ver as telas de verdade

## Contexto

`frontend/dist/index.html` está datado de 10 de julho. Pelo menos 66 arquivos de código-fonte do frontend foram alterados depois dessa data — ou seja, praticamente todo o trabalho dos Prompts 17 a 26 nunca foi compilado no que está sendo exibido no navegador. É por isso que uma captura de tela recente ainda mostrava texto e comportamento de antes dessas correções (ex.: a tela "Onde vamos trabalhar hoje?", que o Prompt 23 já tinha removido do código).

**Restrição: só mexa em `C:\Projetos\chamelleon`.**

## O que fazer

1. Em `frontend/`, apague `node_modules` e `package-lock.json`.
2. Rode `npm install` do zero.
3. Rode `npm run build` (ou suba `npm run dev`, o que for mais prático pra você usar daqui pra frente) e confirme que termina sem erro.
4. **Abra o sistema de verdade no navegador** — login como Gestor (Lead) e como Sysadmin — e confirme visualmente, não só por script de backend:
   - Não aparece mais a tela "Onde vamos trabalhar hoje?" (Prompt 23).
   - O quadro Kaizen mostra o rótulo certo por setor, não "Canteiro" fixo (Prompt 25).
   - O Painel de Maturidade mostra a 5ª dimensão com nota real, não zerada (Prompt 22).
   - Nenhum texto "PanelDX" aparece nas telas do cliente (Prompt 20).
   - Credenciais em Usuários aparecem mascaradas por padrão (Prompt 21).
5. Registre no relatório de fechamento: data/hora do novo build, e uma confirmação explícita, tela por tela, de que cada item acima foi realmente visto no navegador — não assumido.

## O que NÃO fazer

- Não mude nada fora de `C:\Projetos\chamelleon`.
- Não pule a abertura no navegador — é exatamente isso que faltou em todos os relatórios anteriores.

## Relatório de volta esperado

Confirmação, uma linha por item do passo 4, com o que foi visto na tela (não só "parece ok" — descreva o que apareceu).
