# Prompt 21 — Credenciais deixam de aparecer em texto puro

## Contexto

Auditoria de UX encontrou três pontos onde credencial (senha ou código de acesso) fica visível sem fricção:
- `Usuarios.jsx` (~linhas 101-108, 329-340): `showAccess` exibe a senha/código de qualquer usuário em texto puro com um clique, sem mascaramento nem confirmação.
- `Acesso.jsx` (~linhas 56, 88) e `Cadastro.jsx` (~linhas 64-66): mostram "Código atual (dev): ..." / "Código (dev): ..." diretamente na tela — login e cadastro são telas públicas.

**Restrição: só mexa em `C:\Projetos\chamelleon`.**

## Parte A — `Usuarios.jsx`: mascaramento por padrão

Hoje `showAccess` revela a credencial de qualquer usuário assim que acionado. Troque para: a credencial some mascarada por padrão (ex.: `••••••••`), e revelar exige uma ação explícita por linha (não um estado global que revela tudo de uma vez) — ao revelar, mostre um aviso visual leve de que a informação está sensível na tela (ex.: borda ou ícone de alerta) e esconda de novo automaticamente depois de alguns segundos ou ao trocar de linha/navegar. Não precisa de reautenticação pra isso neste prompt — só elimine a exposição involuntária (print de tela acidental, alguém olhando por cima do ombro).

Nessa mesma tela:
- Troque o `window.confirm` nativo (~linha 146, usado pra desativar usuário) pelo componente de modal próprio já usado no resto do sistema pra ações destrutivas — confirme qual é (investigue antes de escolher) e reaproveite, não crie um terceiro padrão de confirmação.
- Remova a frase "equivalente à gestão administrativa do legado" (~linha 176) — referência ao sistema legado sem função pro usuário.
- Troque "Utilizador" (variante PT-PT) por "usuário" (PT-BR), consistente com o resto do sistema.

## Parte B — dev-code em telas públicas: investigue a origem antes de esconder

**Isso pode ser mais sério que só UI.** Antes de mexer no frontend, confirme: o valor "código (dev)" que aparece em `Acesso.jsx`/`Cadastro.jsx` vem de um campo que o backend só inclui quando o ambiente é de desenvolvimento (ex.: checagem de `FLASK_ENV`/`ENVIRONMENT` antes de popular o campo na resposta da API), ou o backend sempre manda esse valor e é só o frontend que decide mostrar ou não?

- Se o backend **já** gate isso por ambiente: o frontend só precisa deixar de renderizar esse bloco quando não for ambiente de dev (confirme como o frontend sabe disso hoje — variável de build, flag na resposta da API, etc.).
- Se o backend **sempre envia** o valor, independente de ambiente: esconder só no frontend não resolve nada — qualquer um vendo a aba de rede do navegador vê a credencial de qualquer forma. Nesse caso, mova a checagem de ambiente pro backend, de forma que o campo simplesmente não exista na resposta da API fora de desenvolvimento. Isso é a correção que importa de verdade; a de frontend é só a segunda camada.

## O que NÃO fazer

- Não exija reautenticação pra revelar credencial neste prompt — fica pra uma iteração futura se o usuário pedir.
- Não mexa em nenhum repositório fora de `C:\Projetos\chamelleon`.
- Não remova a funcionalidade de dev-code em ambiente de desenvolvimento real — só garanta que não vaza fora dele.

## Smoke test esperado

| Caso | Resultado esperado |
|---|---|
| Abrir Usuarios.jsx, ver lista | Nenhuma credencial visível por padrão |
| Clicar em revelar numa linha | Só aquela linha mostra, com aviso visual |
| Desativar usuário | Abre o modal padrão do sistema, não `window.confirm` |
| Buscar "legado" ou "Utilizador" na tela | Nenhuma ocorrência |
| Rodar com variável de ambiente de produção | Resposta da API de login/cadastro não inclui o código de dev (confirme via chamada direta à API, não só pela tela) |
| Rodar em ambiente de desenvolvimento | Código de dev continua aparecendo normalmente, sem regressão pro fluxo de teste local |
