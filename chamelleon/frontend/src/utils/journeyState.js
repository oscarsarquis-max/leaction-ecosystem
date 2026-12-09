import { hasRole, ROLE_LED, ROUTE_PERMISSIONS } from '../config/rbac';

/** Máquina de estados da jornada — espelho PanelDX index.ejs */

export const JOURNEY_STATUS = {
  AGUARDANDO_CONTEXTO: 'AGUARDANDO CONTEXTO',
  PRESURVEY_OK: 'PRESURVEY OK',
  PROJETO_OK: 'PROJETO OK',
  CONTEXTO_OK: 'CONTEXTO OK',
  AVALIACAO_OK: 'AVALIACAO OK',
  PENDENTE: 'PENDENTE',
  PROCESSANDO: 'PROCESSANDO',
  CONCLUIDO: 'CONCLUIDO',
  ERRO_IA: 'ERRO_IA',
};

export function resolveJourneyFlags(journey) {
  const flags = journey?.flags || {};
  const statusIa = (journey?.status_ia || '').toUpperCase();

  return {
    statusIa,
    ...flags,
    isAguardandoContexto: flags.is_aguardando_contexto ?? statusIa === JOURNEY_STATUS.AGUARDANDO_CONTEXTO,
    isProjetoOk: flags.is_projeto_ok ?? false,
    isContextoOk: flags.is_contexto_ok ?? false,
    isAvaliacaoOk: flags.is_avaliacao_ok ?? false,
    isEmProcessamento: flags.is_em_processamento ?? false,
    isPlanoConcluido: flags.is_plano_concluido ?? statusIa === JOURNEY_STATUS.CONCLUIDO,
    isErroIa: flags.is_erro_ia ?? statusIa === JOURNEY_STATUS.ERRO_IA,
    podeGerarPlano: flags.pode_gerar_plano ?? false,
    podeAtualizarPlano: flags.pode_atualizar_plano ?? false,
    mostrarBotaoGenese: flags.mostrar_botao_genese ?? false,
    planoAtivado: flags.plano_ativado ?? false,
    steps: journey?.steps || [],
    kanbanColumns: journey?.kanban_columns || [],
  };
}

/**
 * Menu do gestor por pergunta. Só entra tela que já existe.
 * O consultor fica com o que ROUTE_PERMISSIONS já libera dentro de cada grupo.
 */
export function buildLeadNavGroups(journey, systemRole = ROLE_LED) {
  const role = systemRole || ROLE_LED;
  const submissionId = journey?.latest_submission_id || null;
  const groups = [
    {
      label: 'Painel',
      items: [
        {
          to: '/',
          label: 'Cockpit',
          headerTitle: 'Cockpit da Transformação',
          end: true,
          roles: ROUTE_PERMISSIONS['/'],
        },
      ],
    },
    {
      label: 'Diagnóstico',
      items: [
        ...(submissionId
          ? [
              {
                to: `/relatorio/${submissionId}`,
                label: 'Relatório da rodada',
                roles: ROUTE_PERMISSIONS['/my-assessment'],
              },
            ]
          : []),
        {
          to: '/my-assessment',
          label: 'Avaliação da empresa',
          roles: ROUTE_PERMISSIONS['/my-assessment'],
        },
      ],
    },
    {
      label: 'Estratégia',
      items: [
        {
          to: '/strategic-planning',
          label: 'Objetivos e resultados-chave',
          roles: ROUTE_PERMISSIONS['/strategic-planning'],
        },
      ],
    },
    {
      label: 'Roadmap',
      items: [
        {
          to: '/td/plan',
          label: 'Plano de transformação',
          roles: ROUTE_PERMISSIONS['/td/plan'],
        },
        {
          to: '/td/kanban',
          label: 'Execução',
          roles: ROUTE_PERMISSIONS['/td/kanban'],
        },
      ],
    },
    {
      label: 'Gemba',
      items: [
        {
          to: '/operational/planning',
          label: 'Planejamento semanal',
          roles: ROUTE_PERMISSIONS['/operational/planning'],
        },
        {
          to: '/kaizen',
          label: 'Kaizen',
          roles: ROUTE_PERMISSIONS['/kaizen'],
        },
        {
          to: '/operational/reports',
          label: 'Ocorrências',
          roles: ROUTE_PERMISSIONS['/operational/reports'],
        },
      ],
    },
    {
      label: 'Organização',
      items: [
        {
          to: '/settings/organization',
          label: 'Empresa e unidades',
          roles: ROUTE_PERMISSIONS['/settings/organization'],
        },
        {
          to: '/meus-dados',
          label: 'Contexto do negócio',
          roles: ROUTE_PERMISSIONS['/meus-dados'],
        },
        {
          to: '/operational/sites',
          label: 'Unidades operacionais',
          roles: ROUTE_PERMISSIONS['/operational/sites'],
        },
        {
          to: '/professionals-manager',
          label: 'Equipe',
          roles: ROUTE_PERMISSIONS['/professionals-manager'],
        },
      ],
    },
  ];

  return groups
    .map((group) => ({
      ...group,
      items: group.items.filter((item) => hasRole(role, item.roles)),
    }))
    .filter((group) => group.items.length > 0);
}

export function buildLeadNavItems(journeyFlags, journey, systemRole = ROLE_LED) {
  return buildLeadNavGroups(journey, systemRole).flatMap((group) => group.items);
}
