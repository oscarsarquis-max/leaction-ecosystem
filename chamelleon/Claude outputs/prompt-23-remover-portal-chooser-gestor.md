# Prompt 23 — Tirar a ponte errada pro Diário de Obra e a tela "onde vamos trabalhar hoje"

## Contexto — corrigindo uma suposição minha

Eu tinha escrito uma primeira versão deste prompt assumindo que o papel "Executor" do Chamelleon era quem registra no Diário de Obra (canteiro) ou no inove4us (escola). **Oscar corrigiu: são dois perfis completamente diferentes.** O Diário de Obra, o inove4us e qualquer outro sistema de campo têm **sua própria autenticação, independente do Chamelleon**. O "Executor" dentro do Chamelleon é outra coisa: é o usuário de execução interno, que deveria receber uma **fila de atividades de sprint atribuídas a ele** dentro do próprio sistema.

Ou seja: o mecanismo que existe hoje no Chamelleon — gerar um token e mandar o usuário pro Diário de Obra via SSO — **não deveria existir**, porque o Diário de Obra nunca devia depender do login do Chamelleon pra começo de conversa. Cada sistema de campo autentica por conta própria.

**Restrição: só mexa em `C:\Projetos\chamelleon`.**

## O que já existe (grounding, confirme antes de agir)

A ponte errada está isolada em só 3 arquivos (confirmei, não tem mais nenhuma referência em outro lugar do frontend nem do backend):

- `frontend/src/utils/appLauncher.js`: `canAccessDiarioObra`, `isConstructionSectorUser`, `buildSsoToken`, `getDiarioObraAuthUrl`, `redirectToDiarioObra`, e a lógica de SSO dentro de `resolvePostLoginTarget`/`applyPostLoginRedirect`.
- `frontend/src/pages/PortalLauncher.jsx`: a tela "Onde vamos trabalhar hoje?" com os dois cards.
- `frontend/src/pages/Acesso.jsx`: quem chama `applyPostLoginRedirect` depois do login.

Hoje, `resolvePostLoginTarget` manda quem **não é** Executor pro `/portal` (a tela de escolha) sempre, não importa o setor. E quem **é** Executor, se o tenant "tem Gemba" (por setor), é redirecionado automaticamente pro Diário de Obra externo via token.

O modelo `TdAtividade` (`backend/app/models/td_models.py`, ~linha 226) **ainda não tem nenhum campo de atribuição** (não existe `assigned_to_id`/`user_id` nem nada parecido) — só `sprint_id`, `key_result_id`, `title`, `description`, `status`. Ou seja, a fila de atividades do Executor que o Oscar descreveu **ainda não existe como funcionalidade** — isso fica pra um próximo prompt dedicado (vai precisar de campo novo, regra de atribuição por `SprintSquad`, e desenho da tela de fila). **Não construa a fila neste prompt** — isso é maior e merece prompt próprio.

## O que fazer neste prompt

1. **Remova a ponte de SSO pro Diário de Obra do Chamelleon inteiro**: `canAccessDiarioObra`, `isConstructionSectorUser`, `buildSsoToken`, `getDiarioObraAuthUrl`, `redirectToDiarioObra`, `getDiarioObraBaseUrl`, `CONSTRUCTION_FRAMEWORK_IDS` em `appLauncher.js` — confirme que não tem mais nenhum outro lugar usando isso antes de apagar (rode uma busca ampla, não só nos 3 arquivos que já achei) e remova.
2. **Simplifique `resolvePostLoginTarget`/`applyPostLoginRedirect`**: todo login bem-sucedido no Chamelleon vai direto pro `/` — não existe mais ramo "external" nem "/portal". Isso vale pra todos os papéis (Sysadmin, Lead/Gestor, Consultor, Executor) igualmente, já que nenhum deles depende de escolher ambiente dentro do Chamelleon.
3. **Remova a rota `/portal` e `PortalLauncher.jsx`**: sem a ponte de SSO, essa tela não tem mais razão de existir (confirme que nenhuma outra tela linka pra `/portal` antes de remover — já chequei e não achei nenhuma, mas confirme de novo depois das suas mudanças).
4. **Confirme em `Acesso.jsx`** que o fluxo pós-login continua funcionando (login → `/` diretamente), sem nenhum resquício de lógica condicional de Gemba/Executor ali.
5. Deixe registrado no relatório de fechamento, em poucas linhas, que a fila de atividades do Executor (fila de `TdAtividade` atribuídas a ele) é funcionalidade nova, ainda não implementada, e que vai depender de um campo de atribuição no modelo — pra eu já trazer isso como próximo prompt.

## O que NÃO fazer

- Não mexa em nada relacionado à autenticação do Diário de Obra, inove4us ou qualquer outro sistema de campo — eles continuam com login próprio, intocados (e ficam fora de `C:\Projetos\chamelleon` de qualquer forma).
- Não implemente a fila de atividades do Executor agora — só confirme que ela não existe ainda.
- Não mude nada fora de `C:\Projetos\chamelleon`.

## Smoke test esperado

| Caso | Resultado esperado |
|---|---|
| Login como Sysadmin | Vai direto pro `/` |
| Login como Gestor (Lead) | Vai direto pro `/` |
| Login como Executor | Vai direto pro `/` (mesmo destino dos outros, por enquanto) |
| Login como Consultor | Vai direto pro `/` |
| Acessar `/portal` diretamente pela URL | Rota não existe mais (404 ou redirecionamento pro `/`) |
| Buscar por `DiarioObra`/`getDiarioObraAuthUrl`/`canAccessDiarioObra` no projeto inteiro | Nenhuma ocorrência restante |
