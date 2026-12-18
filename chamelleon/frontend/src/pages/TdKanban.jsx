import { useCallback, useEffect, useState } from 'react';
import KaizenOriginModal from '../components/kaizen/KaizenOriginModal';
import TdSprintModal from '../components/td/TdSprintModal';
import TdSprintRationaleModal, {
  TdSprintRationaleLink,
} from '../components/td/TdSprintRationaleModal';
import { hasValidSquad } from '../constants/capacity';
import {
  emptyTdKanbanBoard,
  formatSprintBlockLabel,
  humanSprintTitle,
  isEmergentSprint,
  TD_KANBAN_COLUMNS,
  TD_STAGE,
} from '../constants/td';
import { fetchTdKanban, updateTdSprint } from '../services/tdApi';
import { plainLabel } from '../utils/managerText';

function SprintCard({
  sprint,
  isDragging,
  onDragStart,
  onDragEnd,
  onOpen,
  onOpenOrigin,
  onOpenRationale,
}) {
  const emergent = isEmergentSprint(sprint);
  const block = formatSprintBlockLabel(sprint);
  const title = humanSprintTitle(sprint.title) || sprint.title;
  const method = String(sprint.goals_payload?.metodo || '').trim();
  const showMethod = method && method.toLowerCase() !== String(title).trim().toLowerCase();
  const showBlock =
    block?.dimBlock &&
    block.dimBlock.toLowerCase() !== String(title).trim().toLowerCase() &&
    block.dimBlock.toLowerCase() !== method.toLowerCase();
  const showOriginLink =
    sprint.origin_ref_id &&
    (sprint.kanban_stage === TD_STAGE.KAIZEN_ENTRADA || emergent);
  const inExecution = sprint.kanban_stage === TD_STAGE.EXECUCAO;
  const inPlanning = sprint.kanban_stage === TD_STAGE.PLANEJADA;
  const squadOk = hasValidSquad(sprint);
  const showExecButton = inExecution;
  const showSquadButton = inPlanning || inExecution;

  return (
    <article
      draggable
      onDragStart={(event) => onDragStart(event, sprint)}
      onDragEnd={onDragEnd}
      onDoubleClick={() => onOpen(sprint)}
      className={`cursor-grab rounded-xl border bg-white p-3 shadow-sm active:cursor-grabbing ${
        emergent
          ? 'border-red-300 ring-1 ring-red-200'
          : inExecution
            ? 'border-chameleon/40 ring-1 ring-chameleon/20'
            : 'border-slate-200'
      } ${isDragging ? 'opacity-50' : ''}`}
    >
      <div className="flex flex-col items-start gap-1.5">
        {emergent && (
          <span className="rounded-md bg-red-600 px-1.5 py-0.5 text-[10px] font-bold uppercase tracking-wide text-white">
            Emergente
          </span>
        )}
        {sprint.goals_payload?.recomendada_onda1 && inPlanning && (
          <span className="max-w-full whitespace-normal rounded-md bg-amber-100 px-1.5 py-0.5 text-[10px] font-semibold leading-snug text-amber-900">
            Recomendada pela DeXter para começar
          </span>
        )}
        <button
          type="button"
          className="w-full break-words text-left text-sm font-semibold text-slate-900 hover:underline"
          onClick={(e) => {
            e.stopPropagation();
            onOpen(sprint);
          }}
        >
          {title}
        </button>
      </div>
      {block?.pair && (
        <p className="mt-1 break-words text-[12px] font-medium text-slate-500">{block.pair}</p>
      )}
      {showMethod && (
          <p className="mt-1 break-words text-xs text-slate-600">Método: {method}</p>
        )}
      {showBlock && (
        <p className="mt-1 text-xs font-medium text-chameleon-dark">{block.dimBlock}</p>
      )}
      {block?.meta?.deliverableName &&
        plainLabel(humanSprintTitle(block.meta.deliverableName)).toLowerCase() !==
          String(title).trim().toLowerCase() && (
        <p className="mt-0.5 break-words text-[11px] text-slate-500">
          Entregável: {plainLabel(humanSprintTitle(block.meta.deliverableName))}
        </p>
      )}
      {sprint.description && (
        <p className="mt-2 line-clamp-2 text-xs text-slate-600">{sprint.description}</p>
      )}
      <TdSprintRationaleLink sprint={sprint} onOpen={onOpenRationale} />
      {(inPlanning || inExecution) && (
        <p
          className={`mt-2 text-[11px] font-semibold ${
            squadOk ? 'text-chameleon-dark' : 'text-amber-700'
          }`}
        >
          Time: {squadOk ? 'definido' : 'ainda falta quem conduz'}
        </p>
      )}
      {showSquadButton && !showExecButton && (
        <button
          type="button"
          className="mt-3 w-full rounded-lg border border-chameleon/40 bg-chameleon/10 px-2.5 py-1.5 text-[11px] font-semibold text-chameleon-dark hover:bg-chameleon/20"
          onClick={(event) => {
            event.stopPropagation();
            onOpen(sprint);
          }}
        >
          {squadOk ? 'Ajustar o time' : 'Definir quem conduz'}
        </button>
      )}
      {showExecButton && (
        <button
          type="button"
          className="mt-3 w-full rounded-lg bg-chameleon px-2.5 py-1.5 text-[11px] font-semibold text-white hover:bg-chameleon-dark"
          onClick={(event) => {
            event.stopPropagation();
            onOpen(sprint);
          }}
        >
          Acompanhar o desafio
        </button>
      )}
      {showOriginLink && (
        <button
          type="button"
          className="mt-2 text-left text-[11px] font-semibold text-orange-700 hover:text-orange-900 hover:underline"
          onClick={(event) => {
            event.stopPropagation();
            onOpenOrigin(sprint.origin_ref_id);
          }}
        >
          Ver origem no Gemba
        </button>
      )}
      {!emergent && sprint.origin_type === 'baseline' && !showExecButton && !showSquadButton && (
        <p className="mt-2 text-[10px] font-medium text-slate-400">Do diagnóstico</p>
      )}
    </article>
  );
}

export default function TdKanban() {
  const [board, setBoard] = useState(emptyTdKanbanBoard);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [draggingId, setDraggingId] = useState(null);
  const [dropTarget, setDropTarget] = useState(null);
  const [selected, setSelected] = useState(null);
  const [originTicketId, setOriginTicketId] = useState(null);
  const [rationaleSprint, setRationaleSprint] = useState(null);
  const [savingModal, setSavingModal] = useState(false);

  const loadBoard = useCallback(async () => {
    setError('');
    try {
      const response = await fetchTdKanban();
      setBoard({ ...emptyTdKanbanBoard(), ...(response.kanban || {}) });
    } catch (err) {
      setError(err.message || 'Não foi possível carregar o Kanban de TD.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadBoard();
  }, [loadBoard]);

  useEffect(() => {
    function onModuladorDone(event) {
      const res = event.detail;
      if (res?.sprint) {
        setSelected(res.sprint);
        setBoard((prev) => {
          const next = { ...emptyTdKanbanBoard(), ...prev };
          for (const col of TD_KANBAN_COLUMNS) {
            next[col.id] = (next[col.id] || []).filter((item) => item.id !== res.sprint.id);
          }
          const stage = res.sprint.kanban_stage;
          if (next[stage]) {
            next[stage] = [res.sprint, ...next[stage]];
          }
          return next;
        });
      } else {
        loadBoard();
      }
    }
    window.addEventListener('td-sprint-modulador-done', onModuladorDone);
    return () => window.removeEventListener('td-sprint-modulador-done', onModuladorDone);
  }, [loadBoard]);

  function findSprintStage(sprintId) {
    return TD_KANBAN_COLUMNS.find((col) =>
      (board[col.id] || []).some((sprint) => sprint.id === sprintId),
    )?.id;
  }

  function moveSprintLocally(sprintId, fromStage, toStage) {
    if (fromStage === toStage) return;
    setBoard((prev) => {
      const next = { ...prev };
      const sprint = (next[fromStage] || []).find((item) => item.id === sprintId);
      if (!sprint) return prev;
      next[fromStage] = (next[fromStage] || []).filter((item) => item.id !== sprintId);
      next[toStage] = [
        { ...sprint, kanban_stage: toStage },
        ...(next[toStage] || []),
      ];
      return next;
    });
  }

  function handleDragStart(event, sprint) {
    event.dataTransfer.effectAllowed = 'move';
    event.dataTransfer.setData('text/plain', sprint.id);
    setDraggingId(sprint.id);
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
    const sprintId = event.dataTransfer.getData('text/plain');
    setDropTarget(null);
    setDraggingId(null);
    if (!sprintId) return;

    const fromStage = findSprintStage(sprintId);
    if (!fromStage || fromStage === targetStage) return;

    if (targetStage === TD_STAGE.EXECUCAO) {
      const sprint =
        (board[fromStage] || []).find((item) => item.id === sprintId) || null;
      if (!hasValidSquad(sprint)) {
        setError(
          'Antes de começar, defina quem conduz o desafio e quem acompanha o ritmo.',
        );
        return;
      }
    }

    moveSprintLocally(sprintId, fromStage, targetStage);

    try {
      await updateTdSprint(sprintId, { kanban_stage: targetStage });
    } catch (err) {
      setError(err.message || 'Não foi possível mover o desafio.');
      moveSprintLocally(sprintId, targetStage, fromStage);
    }
  }

  async function handleSaveSprint(payload) {
    if (!selected?.id) return;
    setSavingModal(true);
    setError('');
    try {
      const res = await updateTdSprint(selected.id, payload);
      const updated = res.sprint;
      setSelected(updated);
      setBoard((prev) => {
        const next = { ...prev };
        for (const col of TD_KANBAN_COLUMNS) {
          next[col.id] = (next[col.id] || []).map((item) =>
            item.id === updated.id ? updated : item,
          );
        }
        return next;
      });
    } catch (err) {
      setError(err.message || 'Não foi possível salvar o desafio.');
    } finally {
      setSavingModal(false);
    }
  }

  return (
    <div className="mx-auto max-w-[1400px] space-y-6">
      <header>
        <h1 className="text-2xl font-bold text-slate-900">Execução</h1>
        <p className="mt-1 max-w-2xl text-sm leading-relaxed text-slate-600">
          Arraste o desafio de uma coluna para outra. Para começar, defina quem conduz e quem acompanha o ritmo. No cartão, registre o que foi feito e marque quando o resultado está pronto.
        </p>
      </header>

      {error && (
        <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">
          {error}
        </div>
      )}

      {loading ? (
        <p className="text-sm text-slate-500">Carregando quadro…</p>
      ) : (
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
          {TD_KANBAN_COLUMNS.map((column) => {
            const items = board[column.id] || [];
            const isTarget = dropTarget === column.id;
            return (
              <section
                key={column.id}
                className={`flex min-h-[420px] flex-col rounded-2xl border bg-slate-50/80 ${
                  isTarget ? 'border-slate-400 ring-2 ring-slate-300' : 'border-slate-200'
                }`}
                onDragOver={(event) => handleDragOverColumn(event, column.id)}
                onDragLeave={() => setDropTarget(null)}
                onDrop={(event) => handleDropOnColumn(event, column.id)}
              >
                <header className="border-b border-slate-200 px-4 py-3">
                  <div className="flex items-center justify-between gap-2">
                    <h2 className="text-sm font-semibold text-slate-900">{column.label}</h2>
                    <span className="rounded-full bg-white px-2 py-0.5 text-[11px] font-medium text-slate-600">
                      {items.length}
                    </span>
                  </div>
                  <p className="mt-0.5 text-[11px] text-slate-500">{column.hint}</p>
                </header>
                <div className="flex flex-1 flex-col gap-3 p-3">
                  {items.length === 0 && (
                    <p className="px-1 py-6 text-center text-xs text-slate-400">
                      Solte o desafio aqui
                    </p>
                  )}
                  {items.map((sprint) => (
                    <SprintCard
                      key={sprint.id}
                      sprint={sprint}
                      isDragging={draggingId === sprint.id}
                      onDragStart={handleDragStart}
                      onDragEnd={handleDragEnd}
                      onOpen={setSelected}
                      onOpenOrigin={setOriginTicketId}
                      onOpenRationale={setRationaleSprint}
                    />
                  ))}
                </div>
              </section>
            );
          })}
        </div>
      )}

      <TdSprintModal
        sprint={selected}
        onClose={() => setSelected(null)}
        onSave={
          selected?.kanban_stage === TD_STAGE.EXECUCAO ||
          selected?.kanban_stage === TD_STAGE.PLANEJADA
            ? handleSaveSprint
            : undefined
        }
        saving={savingModal}
        onSquadChange={(squad) => {
          if (!selected?.id) return;
          const next = { ...selected, squad };
          setSelected(next);
          setBoard((prev) => {
            const updated = { ...prev };
            for (const col of TD_KANBAN_COLUMNS) {
              updated[col.id] = (updated[col.id] || []).map((item) =>
                item.id === next.id ? next : item,
              );
            }
            return updated;
          });
        }}
      />
      <KaizenOriginModal ticketId={originTicketId} onClose={() => setOriginTicketId(null)} />
      <TdSprintRationaleModal
        sprint={rationaleSprint}
        onClose={() => setRationaleSprint(null)}
      />
    </div>
  );
}
