# Prompt 28b — Commitar o que já foi alterado no Chamelleon (substitui o Prompt 28)

## Contexto

O Prompt 28 partiu de uma suposição errada minha — já está confirmado que o Chamelleon é parte do monorepo em `C:\Projetos`, branch `feat/satellite-1.6-payer-fields`, com 235 arquivos já rastreados e último commit `b48f9404`. **Não rode `git init`.** O que falta é só registrar os 79 caminhos alterados (o diff acumulado dos Prompts 17 em diante) como um ou mais commits, nesse mesmo repositório.

## O que fazer

1. Rode `git status` na raiz do monorepo (`C:\Projetos`) e confirme que as únicas mudanças pendentes são dentro de `chamelleon/` — se houver qualquer mudança pendente **fora** de `chamelleon/` (de outro app do monorepo, não relacionada a este trabalho), **não inclua no commit** — escopar o `git add` só a caminhos dentro de `chamelleon/`.
2. Decida entre um commit único pros 79 caminhos ou vários commits menores agrupados por prompt (ex.: um por Prompt 17, 18, 19... já que cada um tem um escopo e uma intenção diferentes) — sua escolha, mas prefira mensagens que deixem claro o que cada grupo resolveu, não um commit genérico tipo "fixes".
3. Confirme que nenhum arquivo de `.gitignore` (`.venv`, `node_modules`, `dist`, `.env`, `__pycache__`) está sendo adicionado por engano.
4. **Não faça push** — só commit local, no branch atual (`feat/satellite-1.6-payer-fields`).

## O que NÃO fazer

- Não rode `git init`.
- Não mexa em nenhum caminho fora de `chamelleon/` dentro do monorepo.
- Não faça push nem mude de branch.

## Relatório de volta esperado

Quantos commits foram criados, mensagens usadas, confirmação de que `git status` dentro de `chamelleon/` fica limpo depois, e confirmação de que nada fora de `chamelleon/` foi tocado.
