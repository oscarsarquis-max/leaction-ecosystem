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

const EDUCATION_SECTORS = new Set(['educacao', 'education', 'edu', 'ensino']);

/** Educação quando o framework é o canônico ou o setor da empresa já é de escola. */
export function usesEducationNav(frameworkId, sector) {
  if ((frameworkId || '').toLowerCase() === 'educacao-v1') return true;
  const text = (sector || '')
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase()
    .trim();
  return EDUCATION_SECTORS.has(text);
}

function child(to, label, roles, extra = {}) {
  return { to, label, roles, ...extra };
}

/**
 * Menu do líder: um item-pai por tema, com subitens. Educação troca os rótulos;
 * os outros setores ficam com os rótulos de hoje. Nada se repete.
 */
function planningItem(gemba) {
  if (!gemba?.planning_view || !gemba?.planning_menu_label) return null;
  return child(
    '/operational/planning',
    gemba.planning_menu_label,
    ROUTE_PERMISSIONS['/operational/planning'],
  );
}

export function buildLeadNavGroups(journey, systemRole = ROLE_LED, options = {}) {
  const role = systemRole || ROLE_LED;
  const education = Boolean(options.education);
  const planning = planningItem(options.gemba);
  const submissionId = journey?.latest_submission_id || null;
  const parents = [
    {
      label: education ? 'Painel' : 'Cockpit',
      to: '/',
      end: true,
      icon: 'painel',
      roles: ROUTE_PERMISSIONS['/'],
    },
    {
      label: 'Desafios',
      to: '/desafios',
      icon: 'desafios',
      roles: ROUTE_PERMISSIONS['/desafios'],
    },
    {
      label: 'Diagnóstico',
      icon: 'diagnostico',
      children: [
        ...(submissionId
          ? [child(`/relatorio/${submissionId}`, 'Relatório da rodada', ROUTE_PERMISSIONS['/my-assessment'])]
          : []),
        child(
          '/my-assessment',
          education ? 'Avaliação da escola' : 'Avaliação da empresa',
          ROUTE_PERMISSIONS['/my-assessment'],
        ),
      ],
    },
    {
      label: 'Estratégia',
      icon: 'estrategia',
      children: [
        child(
          '/strategic-planning',
          'Objetivos e resultados-chave',
          ROUTE_PERMISSIONS['/strategic-planning'],
        ),
      ],
    },
    {
      label: 'Roadmap',
      icon: 'roadmap',
      children: [
        child('/td/plan', 'Plano de transformação', ROUTE_PERMISSIONS['/td/plan']),
        child(
          '/td/kanban',
          education ? 'Execução das sprints' : 'Execução',
          ROUTE_PERMISSIONS['/td/kanban'],
        ),
        ...(education
          ? [child('/professionals-manager', 'Time da transformação', ROUTE_PERMISSIONS['/professionals-manager'])]
          : []),
      ],
    },
    {
      label: 'Gemba',
      icon: 'gemba',
      children: [
        ...(planning ? [planning] : []),
        ...(education
          ? [
              child('/operational/reports', 'Turmas e ocorrências', ROUTE_PERMISSIONS['/operational/reports']),
              child('/kaizen', 'Kaizen', ROUTE_PERMISSIONS['/kaizen']),
            ]
          : [
              child('/kaizen', 'Kaizen', ROUTE_PERMISSIONS['/kaizen']),
              child('/operational/reports', 'Ocorrências', ROUTE_PERMISSIONS['/operational/reports']),
            ]),
      ],
    },
    {
      label: 'Organização',
      icon: 'organizacao',
      children: [
        child(
          '/settings/organization',
          education ? 'A escola e suas turmas' : 'Empresa e unidades',
          ROUTE_PERMISSIONS['/settings/organization'],
        ),
        child(
          '/meus-dados',
          education ? 'Contexto da escola' : 'Contexto do negócio',
          ROUTE_PERMISSIONS['/meus-dados'],
        ),
        ...(education
          ? []
          : [
              child(
                '/operational/sites',
                'Unidades operacionais',
                ROUTE_PERMISSIONS['/operational/sites'],
              ),
            ]),
        ...(education
          ? []
          : [child('/professionals-manager', 'Equipe', ROUTE_PERMISSIONS['/professionals-manager'])]),
      ],
    },
  ];

  return parents
    .map((item) => {
      if (!item.children) return hasRole(role, item.roles) ? item : null;
      const children = item.children.filter((childItem) => hasRole(role, childItem.roles));
      return children.length ? { ...item, children } : null;
    })
    .filter(Boolean);
}

export function leadHeaderPath(pathname, items, tenantName) {
  const parents = items || [];
  let parent = null;
  let leaf = null;
  const ranked = parents.flatMap((item) =>
    (item.children || []).map((childItem) => ({ ...childItem, parent: item.label })),
  );
  ranked.sort((a, b) => (b.to || '').length - (a.to || '').length);
  const match = ranked.find((item) => item.to && (pathname === item.to || pathname.startsWith(`${item.to}/`)));
  if (match) {
    parent = match.parent;
    leaf = match.label;
  } else if (pathname === '/') {
    parent = parents.find((item) => item.to === '/')?.label || 'Painel';
  } else {
    const top = parents.find((item) => item.to && (pathname === item.to || pathname.startsWith(`${item.to}/`)));
    if (top) leaf = top.label;
  }
  return [tenantName, parent, leaf].filter(Boolean).join(' · ');
}

export function buildLeadNavItems(journeyFlags, journey, systemRole = ROLE_LED, options = {}) {
  return buildLeadNavGroups(journey, systemRole, options).flatMap((item) =>
    item.children?.length ? item.children : [item],
  );
}
