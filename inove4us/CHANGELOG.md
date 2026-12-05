# Changelog — inove4us

Todas as mudanças notáveis deste produto. Formato baseado em [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/).

Versão por app (`inove4us/vX.Y.Z`). Não usar versão única do monorepo.

## [Unreleased]

## [2.3.19] - 2026-12-05

### Added
- E-mail `SCHOOL_ACCESS_CODE` com o código de entrada do School, no visual do código do professor

### Changed
- `SCHOOL_GESTOR_CREDENTIALS` deixa de levar senha: a entrada é o e-mail e o código chega na hora

## [2.3.18] - 2026-12-02

### Added
- **Manual do gestor do School** público em `/escola`: 5 partes, 21 tarefas, 8 prints (Escola Modelo), com o Editor Pedagógico em destaque e botão «Entrar no School»

## [2.3.17] - 2026-12-01

### Added
- **Nina:** árvore com «Preciso de ajuda» (8 problemas + equipe), links para `/treinamento#…`, nós `dia_conteudo` / `desafio_pei` / `cadastro`; estações Acolhida–Fechamento

### Changed
- Manual: scroll até a âncora também quando `/treinamento` já está aberto

## [2.3.16] - 2026-12-01

### Added
- **Dia a Dia apresentacao:** gera sozinha o conteudo sugerido BNCC/ENEM que falta (1 credito/codigo), grava no cache compartilhado e preenche conteudo_essencial se estiver vazio

## [2.3.15] - 2026-12-01

### Added
- **Manual do professor** público em `/treinamento` (Cadastro, Dia a Dia, Desafio) com prints e âncoras para a Nina

## [2.3.14] - 2026-12-01

### Added
- **Dia a Dia apresentação:** slides a partir do vínculo BNCC/ENEM/ementa (`GET /conteudo-apresentacao`, só cache + texto oficial, sem IA)

### Fixed
- Aula sem `conteudo_essencial` salvo (ex.: aula 15) deixa de sair só com capa e metodologia

## [2.3.13] - 2026-12-01

### Fixed
- **Grafo do período:** nomes dentro das cápsulas, cartões «Aula N» e empilhamento sem sobreposição
- **Mesa da aula:** missão resumida + «Ver a missão completa», cards com «Ver como fazer», formulário novo ao registrar aulas e botão de apresentação
- **Registrar aulas:** preserva colunas do kanban ao acrescentar aulas; «Prosseguimento» quando o desafio já tem aulas

## [2.3.12] - 2026-12-01

### Added
- **Apresentação do Dia a Dia:** slides a partir do plano salvo (`/dia-a-dia/:id/apresentacao`), player `SlideDeck` compartilhado com o Desafio; botões no Dashboard e no Planner

## [2.3.11] - 2026-12-01

### Added
- **Apresentação da aula:** slides 16:9 + PDF (`/desafios/:id/aulas/:aulaId/apresentacao`), notas do professor (N), tela cheia (F) e botão na Mesa do Desafio

## [2.3.10] - 2026-12-01

### Fixed
- **Organizar em aulas:** remove prévia duplicada do «Como fazer» no card marcado; escopo da turma explicado e em 3 linhas
- **Mesa do Desafio:** título sem aspas corta em palavra inteira (até 80) e começa com maiúscula

## [2.3.9] - 2026-12-01

### Changed
- **Mesa do Desafio:** título curto, bloco «Sobre o desafio» (hipótese, problema recolhível, complemento, diretriz, etapas numeradas, papéis) e cards com resumo + painel «Ver detalhes»; botão «Organizar em aulas»

## [2.3.8] - 2026-12-01

### Changed
- **Organizar o desafio em aulas:** novo fluxo em `RegistrarAulasModal` — missão recolhível, montagem automática dos cards por duração, escopo pré-preenchido do "Como fazer", PEI por aula (não mais na lista de cards)

## [2.3.7] - 2026-12-01

### Fixed
- **Telemetria Sponge:** restaura no front os `trackEvent` apagados no `ec9789c9` (`desafio_criar`, `wizard_gerar`, `credito_consumir`, `kanban_card_mover`, `aula_executar`/`fechar`/`cancelar`, `desafio_encerrar`, `pei_aplicar`, `ia_fallback`, `aula_agendar_conflito`)

## [2.3.6] - 2026-12-01

### Fixed
- **Estruturar (latência):** índice pré-calculado do corpus de referência (tokens/n-gramas + invertido) no lugar do `SequenceMatcher` — pós-processamento de ~3 s para dezenas de ms
- **Retry por vazamento falso:** a 2ª chamada Bedrock fica só para falha estrutural (&lt; 3 causas); vazamento localizado continua na barreira/pad determinísticos

## [2.3.5] - 2026-12-01

### Fixed
- **"Como fazer" do Desafio:** usa Bedrock Converse *tool use* (JSON estruturado) e, se falhar, uma nova tentativa com parse tolerante — evita cair no catálogo por aspas sem escape na resposta da IA

## [2.3.3] - 2026-11-30

### Fixed
- `GET /api/avisos-mesa` volta a devolver devolutiva Nina (`resposta_feedback_nina`) para o professor com ou sem escola (ramo perdido no `ec9789c9`)

### Changed
- Mesa: faixas **"Da sua escola"** / **"Da equipe inove4us"** no topo (`RecadosMesa`)
- Nina: "Preciso de ajuda" padrão; caixa multilinha e "Enviar para a equipe"

## [2.3.2] - 2026-11-30

### Fixed
- Restaura o canal Nina ↔ Hub (`GET/PATCH /internal/feedbacks`, isenção gatekeeper `/internal/`) perdido no reconcile `ec9789c9`
- Tipo de feedback `ajuda` ("Preciso de ajuda") e devolutiva via aviso na Mesa
- Lista "Avisos para você" na Mesa do Inovador
- Handlers School `TEACHER_INVITE_REMINDER` e `SCHOOL_GESTOR_DAILY_DIGEST` no webhook

## [2.3.1] - 2026-11-30

### Fixed
- **Convite com sessão aberta:** `/acesso?school_invite=1` aceita o convite antes de redirecionar (não pula mais o aceite)
- **`vinculo_not_found` do School:** responde 403 `convite_nao_encontrado` (sem bind) e marca o pending; 502 só para falha de rede/HTTP

## [2.3.0] - 2026-11-30

### Security
- **Login por código:** `POST /api/auth/check-email` e `register-lead` (conta existente) deixam de abrir sessão; enviam código de acesso
- **Código de acesso (migration 040):** uso único (`usado_em`), expiração 15 min, bloqueio após 5 tentativas
- **Aceite de convite School:** usa só o e-mail da sessão; exige `TEACHER_INVITE` pendente; bind só após School confirmar (`handled`); 403/502 sem bind

### Changed
- Tela `/acesso`: etapa de código para conta existente, reenvio 60 s, dica do convite e aviso se o vínculo falhar

## [2.0.0] - 2026-07-23

> Baseline congelada antes da Estruturação Pedagógica. Ver `inove4us_docs/VERSAO-2.0.0-BASELINE.md`.

### Added
- Vetor **Dia a Dia**: planejamento de aula em ciclo rápido (~50 min)
- API `/api/daily/*` (CRUD + sugerir dinâmicas) com proteção `schema_pending` (503)
- UI: dashboard, planner com form + Kanban (4 estações) e modal obrigatório na migração
- Vínculo automático com a Agenda executiva (`tipo=aula_dia`, cards verdes)
- Cache local de dinâmicas sem designações autorais proibidas

### Changed
- Agenda: cores por vetor (Desafio âmbar × Dia a Dia verde)
- Mesa: atalho **Dia a Dia** ao lado de **+ Desafio**

## [1.0.0] - 2026-07-20

### Added
- Baseline de versionamento de go-live: `VERSION`, `CHANGELOG.md`, `DEPLOY_LOG.md`
- `/api/health` passa a expor `version` e `git_sha`
