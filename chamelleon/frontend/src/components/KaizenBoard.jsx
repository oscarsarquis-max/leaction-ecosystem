import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { KAIZEN_STAGES } from '../constants/kaizen';
import { ROLE_SYSADMIN } from '../config/rbac';
import { useAuth } from '../context/AuthContext';
import { companyInitials, sectorStyle } from '../utils/sectorColors';
import { fetchKaizenKanban, updateKaizenTicket } from '../services/kaizenApi';
import { listOperationalSites, listOperationalUsers } from '../services/operationalApi';
import {
  assignNonConformity,
  listNonConformities,
  updateNonConformity,
} from '../services/complianceApi';
import SiteSelect from './operational/SiteSelect';
import { allUnitsLabel, getIndustryLabels, getLabelsFromSites } from '../utils/industryLabels';
import { emptyKanbanBoard } from '../utils/kaizenTicketMeta';
import { TdToast } from './td/TdSprintModal';
import FiveWhysModal from './kaizen/FiveWhysModal';
import KaizenStageTransitionModal from './kaizen/KaizenStageTransitionModal';
import KaizenTicketCard from './kaizen/KaizenTicketCard';
import RecurrenceAndCapPanel from './kaizen/RecurrenceAndCapPanel';

const GATED_STAGES = new Set(['Contencao', 'Cinco_Porques', 'Padronizacao', 'Concluido']);

export default function KaizenBoard() {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const ticketFromUrl = searchParams.get('ticket');
  const openedTicketRef = useRef(null);
  const { systemRole, activeTenant } = useAuth();
  const isSysadmin = systemRole === ROLE_SYSADMIN;
  const [board, setBoard] = useState(emptyKanbanBoard);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [draggingId, setDraggingId] = useState(null);
  const [dropTarget, setDropTarget] = useState(null);
  const [investigationTicket, setInvestigationTicket] = useState(null);
  const [pendingTransition, setPendingTransition] = useState(null);
  const [toastMessage, setToastMessage] = useState('');
  const [sites, setSites] = useState([]);
  const [siteFilter, setSiteFilter] = useState('');
  const [pointFilter, setPointFilter] = useState(() => searchParams.get('point') || '');
  const [viewTab, setViewTab] = useState('board');
  const [nonConformities, setNonConformities] = useState([]);
  const [savingNcId, setSavingNcId] = useState(null);
  const [tenantUsers, setTenantUsers] = useState([]);

  const loadBoard = useCallback(async () => {
    setError('');
    try {
      const [response, ncRes] = await Promise.all([
        fetchKaizenKanban({
          operationalSiteId: siteFilter || undefined,
        }),
        listNonConformities({
          operationalSiteId: siteFilter || undefined,
        }).catch(() => ({ non_conformities: [] })),
      ]);
      const ncs = ncRes.non_conformities || [];
      setNonConformities(ncs);
      const ncTicketIds = new Set(
        ncs.map((nc) => nc.source_kaizen_ticket_id).filter(Boolean),
      );
      const raw = { ...emptyKanbanBoard(), ...(response.kanban || {}) };
      const enriched = {};
      for (const stage of KAIZEN_STAGES) {
        enriched[stage.id] = (raw[stage.id] || []).map((ticket) => ({
          ...ticket,
          has_non_conformity: ncTicketIds.has(ticket.id),
        }));
      }
      setBoard(enriched);
    } catch (err) {
      setError(err.message || 'Não foi possível carregar o quadro Kaizen.');
    } finally {
      setLoading(false);
    }
  }, [siteFilter]);

  useEffect(() => {
    loadBoard();
  }, [loadBoard]);

  useEffect(() => {
    if (!ticketFromUrl || loading) return;
    if (openedTicketRef.current === ticketFromUrl) return;
    for (const stage of KAIZEN_STAGES) {
      const ticket = (board[stage.id] || []).find(
        (item) => String(item.id) === String(ticketFromUrl),
      );
      if (!ticket) continue;
      openedTicketRef.current = ticketFromUrl;
      setInvestigationTicket(ticket);
      return;
    }
  }, [ticketFromUrl, board, loading]);

  useEffect(() => {
    listOperationalSites()
      .then((res) => setSites((res.sites || []).filter((s) => s.is_active !== false)))
      .catch(() => setSites([]));
    listOperationalUsers()
      .then((res) => setTenantUsers(res.users || []))
      .catch(() => setTenantUsers([]));
  }, []);

  const pointProfile = useMemo(() => {
    const relevant = sites.filter(
      (site) => !siteFilter || String(site.id) === String(siteFilter),
    );
    return relevant.find((site) => site.gemba?.level === 'point')?.gemba || null;
  }, [sites, siteFilter]);

  const pointOptions = useMemo(() => {
    if (pointProfile?.level !== 'point') return [];
    const options = new Map();
    for (const stage of KAIZEN_STAGES) {
      for (const ticket of board[stage.id] || []) {
        if (!ticket.gemba_point_id) continue;
        if (siteFilter && String(ticket.operational_site_id) !== String(siteFilter)) continue;
        options.set(ticket.gemba_point_id, ticket.gemba_point_name || 'Sem nome');
      }
    }
    return [...options.entries()];
  }, [board, pointProfile, siteFilter]);

  function ticketsForStage(stageId) {
    return (board[stageId] || []).filter((ticket) => {
      if (!pointFilter) return true;
      return String(ticket.gemba_point_id) === String(pointFilter);
    });
  }

  const unitLabels = useMemo(() => {
    if (siteFilter) {
      const site = sites.find((item) => String(item.id) === String(siteFilter));
      return getIndustryLabels(site?.industry_type);
    }
    return getLabelsFromSites(sites);
  }, [sites, siteFilter]);

  const ncByTicket = useMemo(() => {
    const map = {};
    for (const nc of nonConformities) {
      if (nc.source_kaizen_ticket_id) map[nc.source_kaizen_ticket_id] = nc;
    }
    return map;
  }, [nonConformities]);

  async function handleNcUpdate(ncId, patch) {
    setSavingNcId(ncId);
    setError('');
    try {
      const res = await updateNonConformity(ncId, patch);
      const updated = res.non_conformity || res;
      setNonConformities((prev) =>
        prev.map((nc) => (nc.id === ncId ? { ...nc, ...updated } : nc)),
      );
    } catch (err) {
      setError(err.message || 'Erro ao atualizar não conformidade.');
    } finally {
      setSavingNcId(null);
    }
  }

  async function handleNcAssign(ncId, patch) {
    setSavingNcId(ncId);
    setError('');
    try {
      const res = await assignNonConformity(ncId, patch);
      const updated = res.non_conformity || res;
      setNonConformities((prev) =>
        prev.map((nc) => (nc.id === ncId ? { ...nc, ...updated } : nc)),
      );
    } catch (err) {
      setError(err.message || 'Erro ao atribuir responsável/prazo.');
    } finally {
      setSavingNcId(null);
    }
  }

  function findTicketById(ticketId) {
    for (const stage of KAIZEN_STAGES) {
      const found = (board[stage.id] || []).find((ticket) => ticket.id === ticketId);
      if (found) return found;
    }
    return null;
  }

  function findTicketStage(ticketId) {
    return KAIZEN_STAGES.find((stage) =>
      (board[stage.id] || []).some((ticket) => ticket.id === ticketId),
    )?.id;
  }

  function moveTicketLocally(ticketId, fromStage, toStage, patch = {}) {
    if (fromStage === toStage) return;
    setBoard((prev) => {
      const next = { ...prev };
      const ticket = (next[fromStage] || []).find((item) => item.id === ticketId);
      if (!ticket) return prev;
      next[fromStage] = (next[fromStage] || []).filter((item) => item.id !== ticketId);
      next[toStage] = [
        { ...ticket, ...patch, workflow_stage: toStage },
        ...(next[toStage] || []),
      ];
      return next;
    });
  }

  function handleDragStart(event, ticket) {
    event.dataTransfer.effectAllowed = 'move';
    event.dataTransfer.setData('text/plain', ticket.id);
    setDraggingId(ticket.id);
  }

  function handleDragEnd() {
    setDraggingId(null);
    setDropTarget(null);
  }

  function handleDragOverColumn(event, stageId) {
    event.preventDefault();
    event.dataTransfer.dropEffect = 'move';
    setDropTarget(stageId);
  }

  async function handleDropOnColumn(event, targetStage) {
    event.preventDefault();
    const ticketId = event.dataTransfer.getData('text/plain');
    setDropTarget(null);
    setDraggingId(null);
    if (!ticketId) return;

    const fromStage = findTicketStage(ticketId);
    if (!fromStage || fromStage === targetStage) return;

    const ticket = findTicketById(ticketId);
    if (!ticket) return;

    if (GATED_STAGES.has(targetStage)) {
      setPendingTransition({ ticket, fromStage, toStage: targetStage });
      return;
    }

    moveTicketLocally(ticketId, fromStage, targetStage);

    try {
      const response = await updateKaizenTicket(ticketId, { workflow_stage: targetStage });
      handleTicketUpdated(response.ticket || response);
    } catch (err) {
      setError(err.message || 'Erro ao mover o card.');
      await loadBoard();
    }
  }

  function cancelPendingTransition() {
    setPendingTransition(null);
  }

  function handleTransitionCompleted({ ticket, fromStage, toStage }) {
    moveTicketLocally(ticket.id, fromStage, toStage, ticket);
    handleTicketUpdated(ticket);
    setPendingTransition(null);
  }

  async function handleFiveWhysTransitionSaved(savedTicket) {
    if (!pendingTransition) return;
    const { fromStage, toStage, ticket } = pendingTransition;
    try {
      const response = await updateKaizenTicket(ticket.id, { workflow_stage: toStage });
      const merged = { ...(response.ticket || response), ...savedTicket };
      moveTicketLocally(ticket.id, fromStage, toStage, merged);
      handleTicketUpdated(merged);
      setPendingTransition(null);
    } catch (err) {
      setError(err.message || 'Análise salva, mas não foi possível avançar a fase.');
      await loadBoard();
      setPendingTransition(null);
    }
  }

  function handleEscalated(response) {
    const ticket = response.ticket;
    if (!ticket) return;

    const fromStage = pendingTransition?.fromStage || findTicketStage(ticket.id);
    if (fromStage && fromStage !== 'Concluido') {
      moveTicketLocally(ticket.id, fromStage, 'Concluido', ticket);
    } else {
      handleTicketUpdated(ticket);
    }

    setPendingTransition(null);
    setInvestigationTicket(null);
    setToastMessage(
      'Problema escalado! Uma nova Sprint foi gerada no Kanban de Transformação Digital.',
    );
  }

  function handleCardClick(ticket, stageId) {
    if (stageId === 'Cinco_Porques') {
      setInvestigationTicket(ticket);
    }
  }

  function handleTicketUpdated(updatedTicket) {
    setBoard((prev) => {
      const next = { ...prev };
      for (const stage of KAIZEN_STAGES) {
        next[stage.id] = (next[stage.id] || []).map((ticket) =>
          ticket.id === updatedTicket.id ? { ...ticket, ...updatedTicket } : ticket,
        );
      }
      return next;
    });
  }

  const totalTickets = KAIZEN_STAGES.reduce(
    (sum, stage) => sum + ticketsForStage(stage.id).length,
    0,
  );

  const showFiveWhysTransition =
    pendingTransition?.toStage === 'Cinco_Porques' && pendingTransition?.ticket;
  const showStageTransition =
    pendingTransition &&
    ['Contencao', 'Padronizacao', 'Concluido'].includes(pendingTransition.toStage);

  const companyStyle = sectorStyle(activeTenant?.industry);

  return (
    <div className="space-y-6">
      {isSysadmin && (
        <div className="flex flex-col gap-3 rounded-2xl border border-slate-200 bg-white px-4 py-3 shadow-sm sm:flex-row sm:items-center sm:justify-between">
          <div className="flex min-w-0 items-center gap-3">
            <span
              className="flex h-10 w-10 shrink-0 items-center justify-center rounded-[10px] text-sm font-bold"
              style={{ background: companyStyle.tint, color: companyStyle.color }}
            >
              {companyInitials(activeTenant?.name)}
            </span>
            <h2 className="truncate text-base font-semibold text-slate-900">
              Quadro Kaizen — {activeTenant?.name}
            </h2>
          </div>
          <button
            type="button"
            onClick={() => navigate('/kaizen')}
            className="shrink-0 rounded-lg border border-slate-200 px-3 py-1.5 text-sm font-semibold text-slate-700 hover:bg-slate-50"
          >
            ← Voltar ao portfólio
          </button>
        </div>
      )}
      <header className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <p className="text-xs font-semibold uppercase tracking-wider text-chameleon">
            Gemba · Melhoria Contínua
          </p>
          <h1 className="text-2xl font-bold text-slate-900">Quadro Kaizen</h1>
          <p className="mt-1 max-w-2xl text-sm text-slate-500">
            Alertas do Gemba entram automaticamente. Arraste os cards para avançar na
            jornada Lean — cada fase exige o preenchimento dos dados obrigatórios.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <label className="flex items-center gap-2 text-xs text-slate-600">
            <span className="font-semibold">{unitLabels.unit}</span>
            <SiteSelect
              sites={sites}
              value={siteFilter}
              labels={unitLabels}
              allowAll
              emptyLabel={allUnitsLabel(unitLabels)}
              className="rounded-lg border border-slate-200 bg-white px-2 py-1.5 text-xs font-medium text-slate-700"
              onChange={(nextId) => {
                setLoading(true);
                setSiteFilter(nextId);
                setPointFilter('');
              }}
            />
          </label>
          {pointProfile?.level === 'point' && (
            <label className="flex items-center gap-2 text-xs text-slate-600">
              <span className="font-semibold">
                {pointProfile.point_label || 'Ponto'}
              </span>
              <select
                value={pointFilter}
                onChange={(event) => setPointFilter(event.target.value)}
                className="rounded-lg border border-slate-200 bg-white px-2 py-1.5 text-xs font-medium text-slate-700"
              >
                <option value="">
                  {pointProfile.point_label_plural
                    ? `Todas as ${pointProfile.point_label_plural.toLowerCase()}`
                    : 'Todos'}
                </option>
                {pointOptions.map(([id, name]) => (
                  <option key={id} value={id}>
                    {pointProfile.point_label ? `${pointProfile.point_label} ${name}` : name}
                  </option>
                ))}
              </select>
            </label>
          )}
          <span className="rounded-full bg-slate-100 px-3 py-1 text-xs font-semibold text-slate-600">
            {totalTickets} ticket{totalTickets === 1 ? '' : 's'}
          </span>
          <button
            type="button"
            onClick={() => {
              setLoading(true);
              loadBoard();
            }}
            className="rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-semibold text-slate-600 hover:bg-white"
          >
            Atualizar
          </button>
        </div>
      </header>

      {error && (
        <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
          {error}
        </div>
      )}

      <div className="flex gap-2 border-b border-slate-200 pb-2">
        <button
          type="button"
          onClick={() => setViewTab('board')}
          className={`rounded-lg px-3 py-1.5 text-xs font-semibold ${
            viewTab === 'board'
              ? 'bg-slate-900 text-white'
              : 'bg-slate-100 text-slate-600 hover:bg-slate-200'
          }`}
        >
          Quadro Kaizen
        </button>
        <button
          type="button"
          onClick={() => setViewTab('nc')}
          className={`rounded-lg px-3 py-1.5 text-xs font-semibold ${
            viewTab === 'nc'
              ? 'bg-slate-900 text-white'
              : 'bg-slate-100 text-slate-600 hover:bg-slate-200'
          }`}
        >
          Não Conformidades ({nonConformities.length})
        </button>
        <button
          type="button"
          onClick={() => setViewTab('recurrence')}
          className={`rounded-lg px-3 py-1.5 text-xs font-semibold ${
            viewTab === 'recurrence'
              ? 'bg-slate-900 text-white'
              : 'bg-slate-100 text-slate-600 hover:bg-slate-200'
          }`}
        >
          Recorrências
        </button>
        <button
          type="button"
          onClick={() => setViewTab('cap')}
          className={`rounded-lg px-3 py-1.5 text-xs font-semibold ${
            viewTab === 'cap'
              ? 'bg-slate-900 text-white'
              : 'bg-slate-100 text-slate-600 hover:bg-slate-200'
          }`}
        >
          Ação corretiva
        </button>
      </div>

      {loading ? (
        <div className="flex min-h-[320px] items-center justify-center rounded-xl border border-dashed border-slate-200 bg-white text-sm text-slate-500">
          Carregando quadro...
        </div>
      ) : viewTab === 'nc' ? (
        <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white shadow-sm">
          <table className="w-full min-w-[720px] text-left text-sm">
            <thead>
              <tr className="border-b border-slate-200 text-xs uppercase tracking-wide text-slate-500">
                <th className="px-3 py-2">Título</th>
                <th className="px-3 py-2">{unitLabels.unit}</th>
                <th className="px-3 py-2">Categoria</th>
                <th className="px-3 py-2">Severidade</th>
                <th className="px-3 py-2">Status</th>
                <th className="px-3 py-2">Responsável</th>
                <th className="px-3 py-2">Prazo</th>
                <th className="px-3 py-2">Normas</th>
                <th className="px-3 py-2">Ação corretiva</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {nonConformities.length === 0 && (
                <tr>
                  <td colSpan={9} className="px-3 py-6 text-slate-500">
                    Nenhuma não conformidade registrada.
                  </td>
                </tr>
              )}
              {nonConformities.map((nc) => (
                <tr key={nc.id}>
                  <td className="px-3 py-3 align-top font-medium text-slate-800">{nc.title}</td>
                  <td className="px-3 py-3 align-top text-xs text-slate-600">
                    {nc.operational_site_name || '—'}
                  </td>
                  <td className="px-3 py-3 align-top text-xs">{nc.category || '—'}</td>
                  <td className="px-3 py-3 align-top text-xs">{nc.severity || '—'}</td>
                  <td className="px-3 py-3 align-top">
                    <select
                      className="rounded border border-slate-200 px-2 py-1 text-xs"
                      value={nc.status}
                      disabled={savingNcId === nc.id}
                      onChange={(e) => handleNcUpdate(nc.id, { status: e.target.value })}
                    >
                      <option value="Aberta">Aberta</option>
                      <option value="Em_Tratativa">Em tratativa</option>
                      <option value="Fechada">Fechada</option>
                    </select>
                  </td>
                  <td className="px-3 py-3 align-top">
                    <div className="space-y-0.5">
                      <select
                        className="w-full min-w-[120px] rounded border border-slate-200 px-2 py-1 text-xs"
                        value={nc.owner_user_id || ''}
                        disabled={savingNcId === nc.id}
                        onChange={(e) =>
                          handleNcAssign(nc.id, {
                            owner_user_id: e.target.value || null,
                            due_date: nc.due_date || null,
                          })
                        }
                      >
                        <option value="">— Sem responsável —</option>
                        {tenantUsers.map((u) => (
                          <option key={u.user_id} value={u.user_id}>
                            {u.name}
                            {u.system_role ? ` (${u.system_role})` : ''}
                          </option>
                        ))}
                      </select>
                      {nc.owner_source === 'Manual' && (
                        <span className="text-[10px] text-slate-400">manual</span>
                      )}
                    </div>
                  </td>
                  <td className="px-3 py-3 align-top">
                    <div className="space-y-0.5">
                      <input
                        type="date"
                        className="rounded border border-slate-200 px-2 py-1 text-xs"
                        value={nc.due_date || ''}
                        disabled={savingNcId === nc.id}
                        onChange={(e) =>
                          handleNcAssign(nc.id, {
                            owner_user_id: nc.owner_user_id || null,
                            due_date: e.target.value || null,
                          })
                        }
                      />
                      {nc.owner_source === 'Manual' && (
                        <span className="block text-[10px] text-slate-400">manual</span>
                      )}
                    </div>
                  </td>
                  <td className="px-3 py-3 align-top text-xs">
                    {(nc.norm_refs || []).join(', ') || '—'}
                  </td>
                  <td className="px-3 py-3 align-top">
                    <input
                      className="w-full min-w-[140px] rounded border border-slate-200 px-2 py-1 text-xs"
                      defaultValue={nc.corrective_action || ''}
                      disabled={savingNcId === nc.id}
                      onBlur={(e) => {
                        const value = e.target.value.trim();
                        if (value !== (nc.corrective_action || '')) {
                          handleNcUpdate(nc.id, { corrective_action: value || null });
                        }
                      }}
                      placeholder="Descrever ação…"
                    />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : viewTab === 'recurrence' || viewTab === 'cap' ? (
        <RecurrenceAndCapPanel
          siteFilter={siteFilter}
          unitLabel={unitLabels.unit}
          subTab={viewTab === 'cap' ? 'projects' : 'signals'}
          onError={setError}
          onToast={setToastMessage}
        />
      ) : (
        <div className="-mx-1 overflow-x-auto pb-2">
          <div className="flex min-w-[1100px] gap-3 px-1">
            {KAIZEN_STAGES.map((stage) => {
              const tickets = ticketsForStage(stage.id);
              const isTarget = dropTarget === stage.id;

              return (
                <section
                  key={stage.id}
                  onDragOver={(event) => handleDragOverColumn(event, stage.id)}
                  onDragLeave={() => setDropTarget(null)}
                  onDrop={(event) => handleDropOnColumn(event, stage.id)}
                  className={[
                    'flex w-72 shrink-0 flex-col rounded-2xl border shadow-sm transition',
                    stage.columnClass,
                    isTarget ? `ring-2 ${stage.accentClass}` : '',
                  ].join(' ')}
                >
                  <header
                    className={`rounded-t-2xl border-b px-4 py-3 ${stage.headerClass}`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <h2 className={`text-sm font-bold ${stage.titleClass}`}>{stage.label}</h2>
                      <span
                        className={`rounded-full px-2 py-0.5 text-xs font-bold ${stage.titleClass} bg-white/70`}
                      >
                        {tickets.length}
                      </span>
                    </div>
                  </header>

                  <div className="flex min-h-[420px] flex-1 flex-col gap-2 p-3">
                    {tickets.length === 0 ? (
                      <p className="flex flex-1 items-center justify-center rounded-xl border border-dashed border-slate-200/80 px-3 py-8 text-center text-xs text-slate-400">
                        Arraste cards para cá
                      </p>
                    ) : (
                      tickets.map((ticket) => (
                        <KaizenTicketCard
                          key={ticket.id}
                          ticket={{
                            ...ticket,
                            has_non_conformity:
                              ticket.has_non_conformity || Boolean(ncByTicket[ticket.id]),
                          }}
                          stageId={stage.id}
                          isDragging={draggingId === ticket.id}
                          onDragStart={handleDragStart}
                          onDragEnd={handleDragEnd}
                          onClick={(item) => handleCardClick(item, stage.id)}
                        />
                      ))
                    )}
                  </div>
                </section>
              );
            })}
          </div>
        </div>
      )}

      <FiveWhysModal
        open={Boolean(investigationTicket)}
        ticket={investigationTicket}
        onClose={() => setInvestigationTicket(null)}
        onSaved={handleTicketUpdated}
        onEscalated={handleEscalated}
      />

      <FiveWhysModal
        open={Boolean(showFiveWhysTransition)}
        ticket={pendingTransition?.ticket}
        onClose={cancelPendingTransition}
        onSaved={handleFiveWhysTransitionSaved}
        onEscalated={handleEscalated}
        requireComplete
      />

      {showStageTransition && (
        <KaizenStageTransitionModal
          transition={pendingTransition}
          onClose={cancelPendingTransition}
          onCompleted={handleTransitionCompleted}
          onEscalated={handleEscalated}
        />
      )}

      <TdToast message={toastMessage} tone="success" onClose={() => setToastMessage('')} />
    </div>
  );
}
