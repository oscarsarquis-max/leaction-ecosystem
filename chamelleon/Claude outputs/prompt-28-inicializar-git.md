# Prompt 28 — Inicializar git no Chamelleon (sem isso não tem como tratar regressão)

## Contexto

Confirmei: `C:\Projetos\chamelleon` não é um repositório git. Existe um `.gitignore` já escrito (`backend/.venv/`, `frontend/node_modules/`, `frontend/dist/`, `.env`, `backend/.env`, `__pycache__/`, `*.pyc`, `.pytest_cache/`) mas nunca foi feito `git init`. Resultado: nenhuma mudança dos últimos prompts tem histórico, ponto de reversão ou diff — se algo quebrar, não tem como isolar o que mudou nem voltar atrás.

**Restrição: só mexa em `C:\Projetos\chamelleon`.**

## O que fazer

1. Confirme mais uma vez que não existe `.git` em nenhum nível (`git status` no diretório raiz do projeto e um nível acima, se fizer sentido) antes de inicializar — pra não duplicar ou atropelar algo que eu não vi.
2. Revise o `.gitignore` existente: confirme que cobre tudo que realmente não deveria ir pro repositório (chaves, segredos, uploads temporários, builds) — adicione o que estiver faltando, sem remover o que já existe.
3. `git init`.
4. `git add` + **um commit inicial** com todo o estado atual do projeto (esse commit é o "estado conhecido" a partir de agora — mesmo que ele já contenha as mudanças dos Prompts 17 a 27, tudo bem, o ponto é começar a rastrear a partir de agora).
5. A partir deste prompt em diante, **todo prompt futuro meu termina com um commit seu**, com mensagem curta referenciando o número do prompt (ex.: `fix(prompt-29): ...`). Não precisa de branch nem PR — é só pra ter diff e reversão disponíveis.
6. Me diga no relatório: quantos arquivos entraram no commit inicial, e se algum arquivo sensível (chave, `.env` com valor real, certificado) quase foi incluído e você teve que ajustar o `.gitignore` antes de commitar — se sim, qual.

## O que NÃO fazer

- Não faça push pra nenhum remoto — isso é só local, por enquanto.
- Não inclua `node_modules`, `dist`, `.venv`, arquivos `.env` com valor real, nem nada do `.gitignore` no commit.
- Não mude nada fora de `C:\Projetos\chamelleon`.

## Relatório de volta esperado

Confirmação do `git init`, conteúdo final do `.gitignore`, número de arquivos no commit inicial, hash do commit, e confirmação de que `git log` e `git status` funcionam normalmente depois.
