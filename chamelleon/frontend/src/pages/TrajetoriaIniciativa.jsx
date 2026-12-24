import { useEffect, useMemo, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import TdSprintSquadSection from '../components/td/TdSprintSquadSection';
import { apiRequest } from '../services/api';
import { updateOkrKeyResult } from '../services/okrApi';
import { formatDecimal, formatMeasure, formatPath } from '../utils/managerText';
import {
  createTdAtividade,
  evaluateTdModulador,
  listTdAtividades,
  updateTdAtividade,
  updateTdSprint,
} from '../services/tdApi';

const STATUS = {
  Backlog: 'A fazer',
  Em_Andamento: 'Em andamento',
  Concluida: 'Concluída',
  Bloqueada: 'Bloqueada',
};

function when(value) {
  if (!value) return '';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return '';
  return date.toLocaleDateString('pt-BR');
}

function concludeLines(conclusion) {
  const activitiesTotal = conclusion?.activities_total || 0;
  const criteriaTotal = conclusion?.criteria_total || 0;
  return {
    owner: conclusion?.has_owner ? 'Há quem conduza.' : 'Ainda sem quem conduza.',
    activities: activitiesTotal === 0 ? 'Nenhuma atividade cadastrada.' : `${conclusion?.open_activities || 0} atividades abertas.`,
    criteria: criteriaTotal === 0 ? 'Nenhum critério de pronto cadastrado.' : `${conclusion?.unchecked_criteria || 0} critérios não marcados de ${criteriaTotal}.`,
    checkin: `Último check-in: ${conclusion?.last_checkin ? when(conclusion.last_checkin) : 'ainda não houve'}.`,
  };
}

export default function TrajetoriaIniciativa() {
  const { id } = useParams();
  const navigate = useNavigate();
  const [detail, setDetail] = useState(null);
  const [activities, setActivities] = useState([]);
  const [tab, setTab] = useState('Todas');
  const [error, setError] = useState('');
  const [draft, setDraft] = useState('');
  const [checkin, setCheckin] = useState('');
  const [evidence, setEvidence] = useState('');
  const [note, setNote] = useState('');
  const [busy, setBusy] = useState(false);
  const [concludeOpen, setConcludeOpen] = useState(false);
  const [reason, setReason] = useState('');
  const [acceptOpen, setAcceptOpen] = useState(false);
  const [proposal, setProposal] = useState({ title: '', question: '', metric: '' });

  async function load() {
    const data = await apiRequest(`/td/desafios/${id}`);
    setDetail(data);
    if (data.execution_open) {
      const listed = await listTdAtividades(id);
      setActivities(listed.atividades || listed.items || []);
    } else {
      setActivities([]);
    }
  }

  useEffect(() => {
    load().catch((err) => setError(err.message || 'Não foi possível abrir a iniciativa.'));
  }, [id]);

  const card = detail?.card;
  const sprint = detail?.sprint;
  const goals = sprint?.goals_payload || {};
  const editable = card?.column === 'fazendo';
  const dod = goals.dod || {};
  const checks = goals.dod_checks || {};
  const criteria = [
    ...(Array.isArray(dod.required) ? dod.required.map((text) => ({ group: 'required', text })) : []),
    ...(Array.isArray(dod.context_education) ? dod.context_education.map((text) => ({ group: 'context_education', text })) : []),
  ];
  const doneCriteria = criteria.filter((item) => checks[item.group]?.[item.text]).length;
  const visibleActs = activities.filter((item) => tab === 'Todas' || STATUS[item.status] === tab || item.status === tab);
  const history = useMemo(() => {
    const rows = [];
    if (sprint?.created_at) rows.push({ text: 'Nasceu no plano da trajetória.', at: sprint.created_at });
    for (const item of goals.cerimonias || []) {
      rows.push({ text: item.notas || 'Registro da equipe.', at: item.data });
    }
    for (const item of detail?.kr?.checkins || []) {
      rows.push({ text: `Check-in do resultado-chave: ${formatDecimal(item.value)}`, at: item.recorded_at });
    }
    if (goals.modulador_feedback?.feedback) {
      rows.push({ text: goals.modulador_feedback.feedback, at: sprint?.updated_at });
    }
    return rows;
  }, [detail, goals, sprint]);

  async function saveGoals(patch) {
    setBusy(true);
    setError('');
    try {
      await updateTdSprint(id, { goals_payload: { ...goals, ...patch } });
      await load();
    } catch (err) {
      setError(err.message || 'Não foi possível salvar.');
    } finally {
      setBusy(false);
    }
  }

  async function move(target, motivo = '') {
    if (target === 'fazer') {
      const ok = window.confirm('Voltar para A fazer?');
      if (!ok) return;
    }
    setBusy(true);
    try {
      await apiRequest(`/td/desafios/${id}/mover`, {
        method: 'POST',
        body: JSON.stringify({ target, confirm: true, reason: motivo }),
      });
      navigate('/trajetoria');
    } catch (err) {
      setError(err.message || 'Não foi possível mudar a coluna.');
    } finally {
      setBusy(false);
    }
  }

  async function proposeValue(again = false) {
    setBusy(true);
    setError('');
    try {
      const data = await apiRequest(`/td/desafios/${id}/proposta`, {
        method: 'POST',
        body: JSON.stringify({ again }),
      });
      const next = data.proposal || {};
      setProposal({
        title: next.title || card?.title || '',
        question: next.question || '',
        metric: next.metric || '',
      });
      await load();
    } catch (err) {
      setError(err.message || 'A DeXter não conseguiu propor o título.');
    } finally {
      setBusy(false);
    }
  }

  function writeOwn() {
    setProposal({ title: card?.title || '', question: card?.question || '', metric: card?.metric || '' });
    setAcceptOpen(true);
  }

  if (!detail && !error) {
    return <p className="px-6 py-8 text-sm text-[#4b5a52]">Abrindo a iniciativa…</p>;
  }

  return (
    <div className="mx-auto flex w-full max-w-[1180px] flex-col gap-5 px-4 py-6 text-[#0c1a13] md:px-8">
      <Link to="/trajetoria" className="text-sm font-bold text-[#0f5132]">Voltar ao quadro</Link>
      {error && <p className="rounded-xl border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-800">{error}</p>}
      {card && (
        <section className="flex flex-wrap items-end justify-between gap-4">
          <div className="max-w-3xl">
            {(card.priority_reason || (detail.priority_rule && card.origin === 'Diagnóstico')) && (
              <div className="rounded-lg bg-[#fff7ed] px-3 py-2 text-sm text-[#92400e]">
                {card.priority_reason && <p>{card.priority_reason}</p>}
                {detail.priority_rule && card.origin === 'Diagnóstico' && <p className={card.priority_reason ? 'mt-1' : ''}>{detail.priority_rule}</p>}
              </div>
            )}
            <div className="mt-3 flex flex-wrap gap-2">
              <span className="rounded-full bg-[#dbeafe] px-2 py-0.5 text-[11px] font-bold text-[#1d4ed8]">{card.origin}</span>
              <span className="rounded-full bg-[#ccfbf1] px-2 py-0.5 text-[11px] font-bold text-[#115e59]">{card.column === 'feito' ? 'Feito' : card.column === 'fazendo' ? 'Fazendo' : 'A fazer'}</span>
            </div>
            <h1 className="mt-2 font-display text-3xl tracking-tight">{card.title}</h1>
            {card.block && <p className="mt-1 text-sm text-[#0f5132]"><strong>Bloco de construção:</strong> {card.block}</p>}
            {card.question && <p className="mt-2">{card.question}</p>}
            {card.metric && <p className="text-sm text-[#4b5a52]">Métrica de sucesso: {card.metric}</p>}
            {(card.needs_value_copy || !card.question || !card.metric) && (
              <div className="mt-3 rounded-xl border border-[#cfe3d5] bg-[#f0f7f2] p-3 text-sm">
                <p>A DeXter pode propor o título pelo valor, a pergunta e a métrica</p>
                {card.proposed_title ? (
                  <div className="mt-2">
                    <p className="font-bold">A DeXter propõe</p>
                    <p>{card.proposed_title}</p>
                    <p>{card.proposed_question}</p>
                    <p>{card.proposed_metric}</p>
                    <div className="mt-2 flex flex-wrap gap-2">
                      <button
                        type="button"
                        className="rounded-[10px] bg-[#15803d] px-3 py-2 text-[12.5px] font-bold text-white"
                        onClick={() => {
                          setProposal({
                            title: card.proposed_title || card.title,
                            question: card.proposed_question || '',
                            metric: card.proposed_metric || '',
                          });
                          setAcceptOpen(true);
                        }}
                      >
                        Aceitar ou editar
                      </button>
                      <button type="button" disabled={busy} className="rounded-[10px] border border-[#cfe3d5] bg-white px-3 py-2 text-[12.5px] font-bold text-[#0f5132]" onClick={() => proposeValue(true)}>
                        Pedir outra
                      </button>
                    </div>
                  </div>
                ) : card.proposal_unavailable ? (
                  <div className="mt-2">
                    <p>A DeXter ainda não tem uma boa proposta para esta iniciativa</p>
                    <div className="mt-2 flex flex-wrap gap-2">
                      <button type="button" className="rounded-[10px] bg-[#15803d] px-3 py-2 text-[12.5px] font-bold text-white" onClick={writeOwn}>
                        Escrever eu mesma
                      </button>
                      <button type="button" disabled={busy} className="rounded-[10px] border border-[#cfe3d5] bg-white px-3 py-2 text-[12.5px] font-bold text-[#0f5132]" onClick={() => proposeValue(true)}>
                        Pedir outra
                      </button>
                    </div>
                  </div>
                ) : (
                  <button type="button" disabled={busy} className="mt-2 rounded-[10px] border border-[#cfe3d5] bg-white px-3 py-2 text-[12.5px] font-bold text-[#0f5132]" onClick={() => proposeValue(false)}>
                    {busy ? 'A DeXter está escrevendo a proposta…' : 'Pedir título pelo valor'}
                  </button>
                )}
              </div>
            )}
            <p className="mt-2 text-sm text-[#4b5a52]">Dono: {card.owner}</p>
          </div>
          {card.column === 'fazendo' && (
            <div className="flex flex-wrap gap-2">
              <button type="button" className="rounded-[10px] border border-[#cfe3d5] px-3 py-2 text-[12.5px] font-bold text-[#0f5132]" onClick={() => move('fazer')}>Voltar para A fazer</button>
              <button type="button" className="rounded-[10px] bg-[#15803d] px-3 py-2 text-[12.5px] font-bold text-white" onClick={() => setConcludeOpen(true)}>Concluir iniciativa</button>
            </div>
          )}
        </section>
      )}

      {detail && !detail.execution_open && (
        <section className="rounded-2xl border border-[#e2e7e1] bg-white p-5 text-sm text-[#4b5a52]">
          <p>{card?.from}</p>
          <p className="mt-2">{card?.kr}</p>
          <p className="mt-3">A execução abre quando a iniciativa está em Fazendo ou Feito. Por agora, o quadro mostra o porquê, o resultado-chave e o que falta para começar.</p>
        </section>
      )}

      {detail?.execution_open && (
        <>
          <section className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
            <article className="rounded-2xl border border-[#e2e7e1] bg-white p-4">
              <p className="text-[11px] font-bold uppercase tracking-wide text-[#5d6b63]">Atividades</p>
              <p className="font-display text-2xl font-bold text-[#0f766e]">{activities.filter((item) => item.status === 'Concluida').length} de {activities.length}</p>
            </article>
            <article className="rounded-2xl border border-[#e2e7e1] bg-white p-4">
              <p className="text-[11px] font-bold uppercase tracking-wide text-[#5d6b63]">Resultado-chave</p>
              <p className="font-display text-2xl font-bold text-[#15803d]">{detail.kr ? formatPath(detail.kr.current_value, detail.kr.target_value, detail.kr.progress_pct) : '—'}</p>
              <p className="text-sm text-[#4b5a52]">{detail.kr?.description || card?.kr}</p>
            </article>
            <article className="rounded-2xl border border-[#e2e7e1] bg-white p-4">
              <p className="text-[11px] font-bold uppercase tracking-wide text-[#5d6b63]">Critérios de pronto</p>
              <p className="font-display text-2xl font-bold">{doneCriteria} de {criteria.length}</p>
            </article>
            <article className="rounded-2xl border border-[#e2e7e1] bg-white p-4">
              <p className="text-[11px] font-bold uppercase tracking-wide text-[#5d6b63]">Último check-in</p>
              <p className="font-display text-2xl font-bold">{detail.kr?.checkins?.length ? when(detail.kr.checkins[detail.kr.checkins.length - 1].recorded_at) : '—'}</p>
            </article>
          </section>

          <section className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_340px]">
            <div className="flex flex-col gap-4">
              <div className="overflow-hidden rounded-2xl border border-[#e2e7e1] bg-white">
                <div className="flex flex-wrap items-center justify-between gap-2 p-4">
                  <h2 className="font-display text-lg font-bold">Atividades</h2>
                  <div className="flex flex-wrap gap-1">
                    {['Todas', 'Em andamento', 'Concluída', 'A fazer'].map((item) => (
                      <button key={item} type="button" className={`rounded-full px-3 py-1 text-xs font-bold ${tab === item ? 'bg-[#0c1a13] text-white' : 'bg-[#f1f3f0]'}`} onClick={() => setTab(item)}>{item}</button>
                    ))}
                  </div>
                </div>
                {visibleActs.map((item) => (
                  <div key={item.id} className="grid gap-2 border-t border-[#eef1ed] px-4 py-3 md:grid-cols-[minmax(0,1fr)_140px]">
                    <p className="text-sm">{item.title}</p>
                    {editable ? (
                      <select
                        className="rounded-lg border px-2 py-1 text-sm"
                        value={item.status}
                        onChange={async (event) => {
                          await updateTdAtividade(item.id, { status: event.target.value });
                          await load();
                        }}
                      >
                        {Object.entries(STATUS).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
                      </select>
                    ) : (
                      <span className="text-sm">{STATUS[item.status] || item.status}</span>
                    )}
                  </div>
                ))}
                {editable && (
                  <form
                    className="flex flex-wrap gap-2 border-t border-[#eef1ed] p-4"
                    onSubmit={async (event) => {
                      event.preventDefault();
                      if (!draft.trim() || !card.kr_id) return;
                      await createTdAtividade(id, { title: draft.trim(), status: 'Backlog', key_result_id: card.kr_id });
                      setDraft('');
                      await load();
                    }}
                  >
                    <input className="min-w-[220px] flex-1 rounded-lg border px-3 py-2 text-sm" value={draft} onChange={(event) => setDraft(event.target.value)} placeholder="Nova atividade" />
                    <button type="submit" className="rounded-[10px] border border-[#cfe3d5] px-3 py-2 text-[12.5px] font-bold text-[#0f5132]">Adicionar</button>
                  </form>
                )}
              </div>

              <div className="rounded-2xl border border-[#e2e7e1] bg-white p-4">
                <h2 className="font-display text-lg font-bold">Critérios de pronto</h2>
                {criteria.length === 0 && <p className="mt-2 text-sm text-[#4b5a52]">Ainda sem critérios registrados.</p>}
                {criteria.map((item) => (
                  <label key={`${item.group}-${item.text}`} className="mt-2 flex items-start gap-2 text-sm">
                    <input
                      type="checkbox"
                      disabled={!editable || busy}
                      checked={Boolean(checks[item.group]?.[item.text])}
                      onChange={() => {
                        const next = {
                          ...checks,
                          [item.group]: { ...(checks[item.group] || {}), [item.text]: !checks[item.group]?.[item.text] },
                        };
                        saveGoals({ dod_checks: next });
                      }}
                    />
                    <span>{item.text}</span>
                  </label>
                ))}
              </div>

              <div className="rounded-2xl border border-[#e2e7e1] bg-white p-4">
                <h2 className="font-display text-lg font-bold">Por que esta iniciativa</h2>
                <p className="mt-2 text-sm leading-relaxed text-[#33433a]">{card?.from}</p>
              </div>

              <div className="rounded-2xl border border-[#e2e7e1] bg-white p-4">
                <h2 className="font-display text-lg font-bold">Entrega e bloco de construção</h2>
                <p className="mt-2 text-sm"><strong>Entrega:</strong> {detail.deliverable || 'Ainda sem entrega descrita.'}</p>
                <p className="mt-1 text-sm"><strong>Como se faz:</strong> {detail.method || 'Ainda sem descrição.'}</p>
              </div>

              <div className="rounded-2xl border border-[#e2e7e1] bg-white p-4">
                <h2 className="font-display text-lg font-bold">Evidência para a DeXter</h2>
                <textarea className="mt-2 w-full rounded-lg border px-3 py-2 text-sm" rows={4} value={evidence} onChange={(event) => setEvidence(event.target.value)} disabled={!editable} />
                {editable && (
                  <button
                    type="button"
                    className="mt-2 rounded-[10px] bg-[#15803d] px-3 py-2 text-[12.5px] font-bold text-white"
                    disabled={evidence.trim().length < 10}
                    onClick={async () => {
                      setBusy(true);
                      try {
                        await evaluateTdModulador(id, evidence);
                        await load();
                      } catch (err) {
                        setError(err.message || 'A DeXter não conseguiu ler a evidência.');
                      } finally {
                        setBusy(false);
                      }
                    }}
                  >
                    Enviar evidência
                  </button>
                )}
                {goals.modulador_feedback?.feedback && <p className="mt-2 text-sm">{goals.modulador_feedback.feedback}</p>}
              </div>
            </div>

            <div className="flex flex-col gap-4">
              <div className="rounded-2xl border border-[#e2e7e1] bg-white p-4">
                <h2 className="font-display text-lg font-bold">Resultado-chave</h2>
                <p className="mt-2 text-sm font-bold">{detail.kr?.description || card?.kr}</p>
                {detail.kr && (
                  <p className="mt-1 text-sm text-[#4b5a52]">
                    Hoje {formatMeasure(detail.kr.current_value, detail.kr.metric_unit)} · meta {formatMeasure(detail.kr.target_value, detail.kr.metric_unit)}
                  </p>
                )}
                {(detail.kr?.checkins || []).map((item) => (
                  <p key={`${item.recorded_at}-${item.value}`} className="mt-1 text-xs text-[#5d6b63]">{when(item.recorded_at)} · {formatDecimal(item.value)}</p>
                ))}
                {editable && detail.kr && (
                  <form
                    className="mt-3 flex gap-2"
                    onSubmit={async (event) => {
                      event.preventDefault();
                      await updateOkrKeyResult(detail.kr.id, { current_value: Number(checkin) });
                      setCheckin('');
                      await load();
                    }}
                  >
                    <input className="w-full rounded-lg border px-3 py-2 text-sm" value={checkin} onChange={(event) => setCheckin(event.target.value)} placeholder="Novo valor" />
                    <button type="submit" className="rounded-[10px] bg-[#15803d] px-3 py-2 text-[12.5px] font-bold text-white">Registrar check-in</button>
                  </form>
                )}
              </div>

              <TdSprintSquadSection plain sprintId={id} initialSquad={sprint?.squad || null} onError={setError} />

              <div className="rounded-2xl border border-[#e2e7e1] bg-white p-4">
                <h2 className="font-display text-lg font-bold">Histórico</h2>
                {history.map((item) => (
                  <p key={`${item.at}-${item.text}`} className="mt-2 text-sm">{item.text}<span className="block text-xs text-[#5d6b63]">{when(item.at)}</span></p>
                ))}
                {editable && (
                  <form
                    className="mt-3 flex flex-col gap-2"
                    onSubmit={(event) => {
                      event.preventDefault();
                      if (!note.trim()) return;
                      const next = [{ id: `c-${Date.now()}`, data: new Date().toISOString().slice(0, 10), notas: note.trim() }, ...(goals.cerimonias || [])];
                      setNote('');
                      saveGoals({ cerimonias: next });
                    }}
                  >
                    <textarea className="rounded-lg border px-3 py-2 text-sm" rows={3} value={note} onChange={(event) => setNote(event.target.value)} placeholder="Aprendizado ou combinado da equipe" />
                    <button type="submit" className="self-start rounded-[10px] border border-[#cfe3d5] px-3 py-2 text-[12.5px] font-bold text-[#0f5132]">Registrar no histórico</button>
                  </form>
                )}
              </div>
            </div>
          </section>
        </>
      )}

      {concludeOpen && (
        <div className="fixed inset-0 z-40 flex items-end justify-center bg-black/30 p-4 md:items-center">
          <form
            className="w-full max-w-md rounded-2xl bg-white p-5"
            onSubmit={(event) => {
              event.preventDefault();
              if (!reason.trim()) return;
              move('feito', reason.trim());
            }}
          >
            <h3 className="font-display text-lg font-bold">Concluir a iniciativa?</h3>
            <ul className="mt-3 list-disc space-y-1 pl-5 text-sm text-[#4b5a52]">
              <li>{concludeLines(detail?.conclusion).owner}</li>
              <li>{concludeLines(detail?.conclusion).activities}</li>
              <li>{concludeLines(detail?.conclusion).criteria}</li>
              <li>{concludeLines(detail?.conclusion).checkin}</li>
            </ul>
            <label className="mt-3 block text-sm font-semibold">Motivo
              <textarea className="mt-1 w-full rounded-lg border px-3 py-2" rows={3} value={reason} onChange={(event) => setReason(event.target.value)} required />
            </label>
            <div className="mt-4 flex justify-end gap-2">
              <button type="button" className="rounded-lg px-3 py-2 text-sm" onClick={() => setConcludeOpen(false)}>Cancelar</button>
              <button type="submit" disabled={busy || !reason.trim()} className="rounded-lg bg-[#15803d] px-3 py-2 text-sm font-bold text-white">Confirmar conclusão</button>
            </div>
          </form>
        </div>
      )}

      {acceptOpen && (
        <div className="fixed inset-0 z-40 flex items-end justify-center bg-black/30 p-4 md:items-center">
          <form
            className="w-full max-w-md rounded-2xl bg-white p-5"
            onSubmit={async (event) => {
              event.preventDefault();
              setBusy(true);
              try {
                await apiRequest(`/td/desafios/${id}/aceitar-proposta`, { method: 'POST', body: JSON.stringify(proposal) });
                setAcceptOpen(false);
                await load();
              } catch (err) {
                setError(err.message || 'Não foi possível aceitar a proposta.');
              } finally {
                setBusy(false);
              }
            }}
          >
            <h3 className="font-display text-lg font-bold">Aceitar o título pelo valor</h3>
            <label className="mt-3 block text-sm font-semibold">Título pelo valor
              <input className="mt-1 w-full rounded-lg border px-3 py-2" value={proposal.title} onChange={(event) => setProposal({ ...proposal, title: event.target.value })} required />
            </label>
            <label className="mt-3 block text-sm font-semibold">Como poderíamos…?
              <input className="mt-1 w-full rounded-lg border px-3 py-2" value={proposal.question} onChange={(event) => setProposal({ ...proposal, question: event.target.value })} />
            </label>
            <label className="mt-3 block text-sm font-semibold">Métrica de sucesso
              <input className="mt-1 w-full rounded-lg border px-3 py-2" value={proposal.metric} onChange={(event) => setProposal({ ...proposal, metric: event.target.value })} />
            </label>
            <div className="mt-4 flex justify-end gap-2">
              <button type="button" className="rounded-lg px-3 py-2 text-sm" onClick={() => setAcceptOpen(false)}>Cancelar</button>
              <button type="submit" disabled={busy} className="rounded-lg bg-[#15803d] px-3 py-2 text-sm font-bold text-white">Confirmar</button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
}
