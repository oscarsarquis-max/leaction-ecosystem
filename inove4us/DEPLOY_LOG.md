# Deploy log — inove4us (produção)

Registro operacional de deploys. Uma linha por promoção a produção.

| Data (UTC-3) | Versão | Tag Git | SHA | Ambiente | Resumo | Quem |
|--------------|--------|---------|-----|----------|--------|------|
| 2026-12-07 | 2.3.20 | (main) | 5e9584ad | prod | ECR `v2.3.20` -> ECS `:85` -> Curso Aberto (programa próprio) + mig `041`; health `git_sha=5e9584ad` | Cursor |
| 2026-12-02 | 2.3.18 | (main) | 3b408e1a | prod | ECR `v2.3.18` -> ECS `:83` -> manual do gestor School em /escola; health `git_sha=3b408e1a` | Cursor |
| 2026-12-01 | 2.3.17 | (main) | 94f3df0a | prod | ECR `v2.3.17` -> ECS `:82` -> Nina ajuda+manual anchors; health `git_sha=94f3df0a` | Cursor |
| 2026-12-01 | 2.3.16 | (main) | 0c071bde | prod | ECR `v2.3.16` -> ECS `:81` -> apresentacao gera/guarda conteudo sugerido; health `git_sha=0c071bde` | Cursor |
| 2026-12-01 | 2.3.15 | (main) | 7e1d1948 | prod | ECR `v2.3.15` -> ECS `:80` -> manual /treinamento + mime webp; health `git_sha=7e1d1948` | Cursor |
| 2026-12-01 | 2.3.14 | (main) | 545f79df | prod | ECR `v2.3.14` -> ECS `:78` -> apresentacao Dia a Dia pelo vinculo BNCC/ENEM/ementa; health `git_sha=545f79df` | Cursor |
| 2026-12-01 | 2.3.13 | (main) | aaaa6613 | prod | ECR `v2.3.13` -> ECS `:77` -> grafo sem sobreposicao + mesa aula formulario novo; health `git_sha=aaaa6613` | Cursor |
| 2026-12-01 | 2.3.12 | (main) | d9b29f70 | prod | ECR `v2.3.12` -> ECS `:76` -> apresentacao Dia a Dia + SlideDeck; health `git_sha=d9b29f70` | Cursor |
| 2026-12-01 | 2.3.11 | (main) | 00c3897a | prod | ECR `v2.3.11` -> ECS `:75` -> apresentacao da aula slides+PDF; health `git_sha=00c3897a` | Cursor |
| 2026-12-01 | 2.3.10 | (main) | f7966a1a | prod | ECR `v2.3.10` -> ECS `:74` -> escopo vs como fazer + titulo palavra inteira; health `git_sha=f7966a1a` | Cursor |
| 2026-12-01 | 2.3.9 | (main) | 34f7333c | prod | ECR `v2.3.9` -> ECS `:73` -> Mesa do Desafio legivel; health `git_sha=34f7333c` | Cursor |
| 2026-12-01 | 2.3.8 | (main) | dbd196c0 | prod | ECR `v2.3.8` -> ECS `:72` -> Organizar desafio em aulas; health `git_sha=dbd196c0` | Cursor |
| 2026-12-01 | 2.3.7 | (main) | 02b57cba | prod | ECR `v2.3.7` -> ECS `:71` -> telemetria Sponge restaurada; health `git_sha=02b57cba` | Cursor |
| 2026-12-01 | 2.3.6 | (main) | f0a297a5 | prod | ECR `v2.3.6` · ECS `:70` · estruturar pós barato + retry só estrutural; health `git_sha=f0a297a5` | Cursor |
| 2026-12-01 | 2.3.5 | (main) | e72eccfb | prod | ECR `v2.3.5` · ECS `:68` · Como fazer via Bedrock tool use; health `git_sha=e72eccfb` | Cursor |
| 2026-11-30 | 2.3.3 | (main) | fd91cb20 | prod | ECR `v2.3.3` · ECS `:67` · avisos-mesa OR Nina sem escola + RecadosMesa/ajuda; health `git_sha=fd91cb20` | Cursor |
| 2026-11-30 | 2.3.2 | (main) | b336ee8a | prod | ECR `v2.3.2` · ECS `:66` · Nina `/internal/feedbacks` + avisos Mesa + tipo `ajuda`; health `git_sha=b336ee8a` | Cursor |
| 2026-11-30 | 2.3.1 | (main) | 76c5f161 | prod | ECR `v2.3.1` · ECS `:65` · aceite com sessão aberta (`school_invite`); `vinculo_not_found`?403; health `git_sha=76c5f161` | Cursor |
| 2026-11-30 | 2.3.0 | (main) | ee4adfd1 | prod | ECR `v2.3.0` · ECS `:64` · mig `040` códigos de acesso; login sem `_grant` no check-email; aceite School só com pending + S2S; health `git_sha=ee4adfd1` | Cursor |
| 2026-08-12 | 2.2.0 | lancamento-2026-08-12 | 5c47834 | prod | ECR `v2.2.0` · ECS `:26` · N:N curso-disciplina (`033`) + chaves School na task; site trancado | Cursor |
| 2026-08-10 | 2.1.5 | (main) | 1732903 | prod | ECR `v2.1.5` · ECS `:25` · restaura Sonnet no wizard (reverte Haiku/SLA 30s) | Cursor |
| 2026-08-10 | 2.1.4 | (main) | fe303d3 | prod | ECR `v2.1.4` · ECS `:24` · pad wizard legível (sem colagem de fragmentos) | Cursor |
| 2026-08-10 | 2.1.3 | (main) | 4e7358b | prod | ECR `v2.1.3` · ECS `:23` · wizard SLA 30s (Haiku) + freemium Dia a Dia só navegação | Cursor |
| 2026-08-02 | 2.1.0 | (main) | fb703df | prod | ECR `v2.1.1` · ECS `:19` · RDS migrations `016`–`020` (PEI, Modo Aula, nina, feedback, colab card); health `git_sha=fb703df` | Cursor |
| 2026-07-28 | 2.1.0 | (main) | f23ccd0 | prod | RDS migrations `014`–`015` aplicadas (Fargate one-off); desafios + colaboradores OK | Cursor |
| 2026-07-28 | 2.1.0 | (main) | ebc3030 | prod | RDS migrations `008`–`013` aplicadas (Fargate one-off); schema pedagógico + `plan_tier` OK | Cursor |
| 2026-07-27 | 2.1.0 | (main) | ebc3030 | prod | ECS task :18 · imagem ECR `v2.1.0` · health OK | Cursor |
| 2026-07-23 | 2.0.0 | inove4us/v2.0.0 | 5b706a5 | prod | Dia a Dia + Kanban; público locked (homologação) | — |
| 2026-07-20 | 1.0.0 | inove4us/v1.0.0 | 967a268 | prod | Baseline versionamento go-live | — |

Ao promover: atualize esta tabela **e** confira `https://inove4us.com.br/api/health` (`version` + `git_sha`).

### Go-live comunidade (obrigatório)

> **Antes de abrir o público:** eliminar dados transacionais de homologação e **iniciar do zero**.
> Manter schema (migrations aplicadas) + seeds mínimos (ex.: conta operador/admin se necessário).
> Limpar: clientes de teste, aulas/agenda/importações, instituições/cursos/disciplinas de smoke,
> créditos/notices de teste, sessões — não reaproveitar base “suja” de homologação.

Ordem sugerida: migrations `008`–`012` ? wipe transacional ? deploy imagem `2.1.0` ? smoke ? unlock gatekeeper.

### Limpeza local de smoke (grafo)

Script: `infra/scripts/wipe-smoke-local.sql` — remove clientes/eventos/importações de smoke,
normaliza período `2026` (ano todo, em curso) e mantém desafios EduScrum reais.
Rodar no DB `inove4us` (Docker `leaction_db`).

### Homologação (público bloqueado)

- Gatekeeper: `system_locked=true` (site em manutenção para o público)
- Bypass tester: `GET /gatekeeper/bypass?secret=<PRODUCTION_MASTER_KEY>`
- Status: `GET /gatekeeper/status` ? `{ "locked": true }`
