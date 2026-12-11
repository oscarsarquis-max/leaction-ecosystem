import { useEffect, useMemo, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { createCommitment, updateCommitment } from '../services/operationalApi';
import { createSchoolChallenge, getSchoolWeek } from '../services/schoolWeekApi';

function isoWeek(value) {
  const date = new Date(value);
  const utc = new Date(Date.UTC(date.getFullYear(), date.getMonth(), date.getDate()));
  const day = utc.getUTCDay() || 7;
  utc.setUTCDate(utc.getUTCDate() + 4 - day);
  const yearStart = new Date(Date.UTC(utc.getUTCFullYear(), 0, 1));
  const week = Math.ceil(((utc - yearStart) / 86400000 + 1) / 7);
  return `${utc.getUTCFullYear()}-W${String(week).padStart(2, '0')}`;
}

function shiftDate(value, weeks) {
  const next = new Date(value);
  next.setDate(next.getDate() + weeks * 7);
  return next;
}

const card = 'rounded-[18px] border border-[#e2e7e1] bg-white';

export default function SchoolWeek() {
  const [searchParams] = useSearchParams();
  const siteId = searchParams.get('siteId') || '';
  const pointId = searchParams.get('point') || '';
  const [anchor, setAnchor] = useState(() => new Date());
  const [payload, setPayload] = useState(null);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);
  const [selectedId, setSelectedId] = useState('');
  const [creating, setCreating] = useState(false);
  const [draft, setDraft] = useState({ description: '', responsible_name: '', date: '' });
  const [causeFor, setCauseFor] = useState(null);
  const [cause, setCause] = useState('Falta de substituto');
  const [note, setNote] = useState('');
  const [notice, setNotice] = useState('');
  const week = isoWeek(anchor);

  async function load() {
    setLoading(true);
    setError('');
    try {
      const response = await getSchoolWeek({ week, siteId: siteId || undefined });
      const body = response.week || response;
      setPayload(body);
      setSelectedId((current) => {
        if (pointId && (body.grid || []).some((row) => row.point_id === pointId)) return pointId;
        return current || body.grid?.[0]?.point_id || '';
      });
      setDraft((current) => ({ ...current, date: body.days?.[0]?.date || '' }));
    } catch (err) {
      setError(err.message || 'Não foi possível abrir a semana da escola.');
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [week, siteId, pointId]);

  const selected = useMemo(
    () => (payload?.grid || []).find((row) => row.point_id === selectedId) || payload?.grid?.[0] || null,
    [payload, selectedId],
  );

  async function mark(commitment, completed) {
    if (!completed) {
      setCauseFor(commitment.id);
      setCause(payload?.causes_list?.[0] || 'Outro');
      setNote('');
      return;
    }
    setNotice('');
    try {
      await updateCommitment(commitment.id, { is_completed: true });
      await load();
    } catch (err) {
      setNotice(err.message || 'Não foi possível marcar o compromisso.');
    }
  }

  async function saveCause() {
    setNotice('');
    try {
      await updateCommitment(causeFor, {
        is_completed: false,
        non_completion_cause: cause,
        non_completion_note: note,
      });
      setCauseFor(null);
      await load();
    } catch (err) {
      setNotice(err.message || 'Informe a causa.');
    }
  }

  async function saveCommitment(event) {
    event.preventDefault();
    setNotice('');
    try {
      const created = await createCommitment({
        site_id: payload.site_id,
        description: draft.description,
        responsible_name: draft.responsible_name,
        date: draft.date,
      });
      setCreating(false);
      setDraft({ description: '', responsible_name: '', date: payload.days?.[0]?.date || '' });
      setNotice('');
      await load();
      return created;
    } catch (err) {
      setNotice(err.message || 'Não foi possível criar o compromisso.');
      return null;
    }
  }

  async function openChallenge() {
    const top = payload?.causes?.[0]?.label;
    if (!top) return;
    setNotice('');
    try {
      const created = await createSchoolChallenge(top);
      const title = created.sprint?.title || `Reduzir: ${top}`;
      setNotice(`Desafio criado: ${title}`);
    } catch (err) {
      setNotice(err.message || 'Não foi possível criar o desafio.');
    }
  }

  if (loading && !payload) {
    return <p className="p-6 text-sm text-[#4b5a52]">Carregando a semana da escola…</p>;
  }
  if (error && !payload) {
    return <p className="p-6 text-sm text-red-700">{error}</p>;
  }
  if (!payload || payload.planning_view !== 'semana_escola') {
    return <p className="p-6 text-sm text-[#4b5a52]">Esta unidade usa o planejamento do canteiro.</p>;
  }

  const tiles = [
    payload.indicators.given,
    payload.indicators.active_method,
    payload.indicators.interrupted,
    payload.indicators.commitments,
  ];
  const tileValue = [
    payload.indicators.given.pct == null ? '—' : `${payload.indicators.given.pct}%`,
    payload.indicators.active_method.pct == null ? '—' : `${payload.indicators.active_method.pct}%`,
    String(payload.indicators.interrupted.count),
    payload.indicators.commitments.due
      ? `${payload.indicators.commitments.done} de ${payload.indicators.commitments.due}`
      : '—',
  ];
  const tileColor = ['#15803d', '#0f5132', '#b91c1c', '#1d4ed8'];
  const maxBar = Math.max(...(payload.series?.bars || []).map((bar) => bar.pct || 0), 1);

  return (
    <div className="mx-auto flex w-full max-w-[1280px] flex-col gap-6 px-4 py-7 sm:px-8">
      <section className="flex flex-wrap items-end justify-between gap-4">
        <div className="max-w-3xl">
          <h1 className="m-0 font-['Space_Grotesk'] text-3xl tracking-tight text-[#0c1a13]">Semana da escola</h1>
          <p className="mt-1.5 text-sm leading-relaxed text-[#4b5a52]">
            O que aconteceu em sala e o que a coordenação combinou para a semana. As aulas vêm do inove4us; os compromissos são da equipe de gestão.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2.5">
          {payload.connected ? (
            <span className="inline-flex items-center gap-1.5 rounded-full border border-[#e2e7e1] bg-white px-3 py-1.5 text-xs text-[#4b5a52]">
              <span className="h-2 w-2 rounded-full bg-[#15803d]" />
              {payload.sync_label}
            </span>
          ) : (
            <Link to={payload.connect_href} className="inline-flex items-center gap-1.5 rounded-full border border-[#e2e7e1] bg-white px-3 py-1.5 text-xs font-semibold text-[#0f5132]">
              <span className="h-2 w-2 rounded-full bg-[#94a3b8]" />
              não conectado ao inove4us
            </Link>
          )}
          <div className="flex items-center gap-1 rounded-xl border border-[#e2e7e1] bg-white p-1">
            <button type="button" className="px-2 py-1 text-sm font-bold" aria-label="Semana anterior" onClick={() => setAnchor((value) => shiftDate(value, -1))}>‹</button>
            <span className="px-1.5 text-sm font-bold">{payload.week_label}</span>
            <button type="button" className="px-2 py-1 text-sm font-bold" aria-label="Próxima semana" onClick={() => setAnchor((value) => shiftDate(value, 1))}>›</button>
          </div>
        </div>
      </section>

      <section className="grid gap-3.5 sm:grid-cols-2 xl:grid-cols-4">
        {tiles.map((tile, index) => (
          <article key={tile.label} className={`${card} flex flex-col gap-1.5 px-4 py-4`}>
            <p className="m-0 text-[11px] font-bold uppercase tracking-wider text-[#5d6b63]">{tile.label}</p>
            <p className="m-0 font-['Space_Grotesk'] text-3xl font-bold" style={{ color: tileColor[index] }}>{tileValue[index]}</p>
            <p className="m-0 text-xs leading-snug text-[#4b5a52]">{tile.hint}</p>
          </article>
        ))}
      </section>

      {!payload.connected ? (
        <section className={`${card} px-5 py-5`}>
          <p className="m-0 text-sm text-[#4b5a52]">
            Esta escola ainda não está conectada ao inove4us. A grade de aulas aparece depois da conexão. Os compromissos da gestão continuam abaixo.
          </p>
          <Link to={payload.connect_href} className="mt-3 inline-flex text-sm font-semibold text-[#15803d]">Conectar ao inove4us</Link>
        </section>
      ) : (
        <section className="flex flex-wrap items-start gap-4">
          <div className={`${card} min-w-0 w-full basis-full px-5 py-5 min-[720px]:w-auto min-[720px]:flex-[999] min-[720px]:basis-0`}>
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <p className="m-0 text-[11px] font-bold uppercase tracking-wider text-[#0c1a13]">Aulas por turma</p>
                <p className="mt-1 text-sm text-[#4b5a52]">Aulas dadas sobre planejadas em cada dia. Clique numa turma para ver as aulas e as ocorrências.</p>
              </div>
              <div className="flex flex-wrap gap-3 text-[11.5px] text-[#4b5a52]">
                {(payload.legend || []).map((item) => (
                  <span key={item.key} className="inline-flex items-center gap-1.5">
                    <span className="h-2.5 w-2.5 rounded-sm border" style={{ background: item.bg, borderColor: item.bd }} />
                    {item.label}
                  </span>
                ))}
              </div>
            </div>
            {payload.empty_lessons ? (
              <p className="mt-4 text-sm text-[#4b5a52]">Nenhuma aula nesta semana.</p>
            ) : (
              <div className="mt-3 overflow-x-auto">
                <div className="flex min-w-[640px] flex-col gap-1.5">
                  <div className="grid grid-cols-[120px_repeat(5,minmax(0,1fr))_92px_78px] gap-1.5 px-0.5">
                    <span />
                    {payload.days.map((day) => (
                      <span key={day.date} className="text-center text-[11px] font-bold" style={{ color: day.is_today ? '#0f5132' : '#4b5a52' }}>{day.label}</span>
                    ))}
                    <span className="text-center text-[11px] font-bold text-[#4b5a52]">Dadas</span>
                    <span className="text-center text-[11px] font-bold text-[#4b5a52]">Ativa</span>
                  </div>
                  {(payload.grid || []).map((row) => {
                    const on = selected?.point_id === row.point_id;
                    return (
                      <button
                        key={row.point_id}
                        type="button"
                        onClick={() => setSelectedId(row.point_id)}
                        className="grid grid-cols-[120px_repeat(5,minmax(0,1fr))_92px_78px] items-center gap-1.5 rounded-[10px] px-0.5 py-1 text-left"
                        style={{ background: on ? '#f6faf7' : '#fff', border: on ? '1.5px solid #15803d' : '1px solid transparent' }}
                      >
                        <span className="pl-2 text-sm font-bold">{row.name}</span>
                        {row.cells.map((cell) => (
                          <span key={cell.date} className="flex h-8 items-center justify-center rounded-md border text-xs font-bold" style={{ background: cell.bg, borderColor: cell.bd, color: cell.fg }} title={`${row.name}: ${cell.text}`}>{cell.text}</span>
                        ))}
                        <span className="text-center text-sm font-bold" style={{ color: row.done_short ? '#b45309' : '#15803d' }}>{row.done}</span>
                        <span className="text-center text-sm font-bold text-[#0f5132]">{row.active}</span>
                      </button>
                    );
                  })}
                </div>
              </div>
            )}
          </div>

          <aside className={`${card} w-full basis-full px-5 py-4 min-[720px]:max-w-[400px] min-[720px]:flex-1 min-[720px]:basis-[280px]`}>
            {selected ? (
              <>
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <p className="m-0 text-[11px] font-bold uppercase tracking-wider text-[#5d6b63]">Turma</p>
                    <p className="m-0 mt-1 font-['Space_Grotesk'] text-[22px] font-bold">{selected.name}</p>
                    <p className="m-0 mt-0.5 text-xs text-[#5d6b63]">
                      {[selected.shift, selected.reference_teacher ? `professora referência: ${selected.reference_teacher}` : null].filter(Boolean).join(' · ') || 'Turma do inove4us'}
                    </p>
                  </div>
                  <span className="rounded-full px-2 py-0.5 text-[11px] font-bold" style={{ background: selected.interruptions ? '#fee2e2' : '#dcfce7', color: selected.interruptions ? '#991b1b' : '#166534' }}>
                    {selected.interruptions ? `${selected.interruptions} interrupções` : 'Semana normal'}
                  </span>
                </div>
                <div className="mt-3 grid grid-cols-3 gap-2">
                  {[
                    ['Dadas', selected.done, selected.done_short ? '#b45309' : '#15803d'],
                    ['Metod. ativa', selected.active, '#0f5132'],
                    ['Ocorrências', String(selected.interruptions), selected.interruptions ? '#b91c1c' : '#0c1a13'],
                  ].map(([label, value, color]) => (
                    <div key={label} className="rounded-[10px] border border-[#eef1ed] bg-[#fbfcfa] px-2.5 py-2">
                      <p className="m-0 text-[10px] font-bold uppercase tracking-wider text-[#5d6b63]">{label}</p>
                      <p className="m-0 mt-0.5 font-['Space_Grotesk'] text-lg font-bold" style={{ color }}>{value}</p>
                    </div>
                  ))}
                </div>
                <p className="mb-0 mt-3 text-xs font-bold text-[#33433a]">Aulas da semana</p>
                <div className="flex flex-col">
                  {selected.lessons.map((lesson) => (
                    <div key={lesson.id} className="grid grid-cols-[36px_minmax(0,1fr)_auto] items-center gap-2 border-t border-[#f1f3f0] py-1.5">
                      <span className="text-[11.5px] font-bold text-[#5d6b63]">{lesson.day}</span>
                      <span className="text-xs leading-snug">
                        <strong className="font-semibold">{lesson.subject}</strong>
                        <span className="text-[#5d6b63]"> · {lesson.teacher}</span>
                        <span className="block text-[11.5px]" style={{ color: lesson.status === 'Interrompida' ? '#991b1b' : '#5d6b63' }}>{lesson.note}</span>
                      </span>
                      <span className="rounded-full px-2 py-0.5 text-[11px] font-bold" style={{ background: lesson.bg, color: lesson.fg }}>{lesson.status}</span>
                    </div>
                  ))}
                </div>
                <Link to={`/kaizen?point=${selected.point_id}`} className="mt-3 inline-flex rounded-[10px] border border-[#cfe3d5] px-3 py-2 text-xs font-bold text-[#0f5132]">
                  Abrir ocorrências no Kaizen
                </Link>
              </>
            ) : (
              <p className="text-sm text-[#4b5a52]">Nenhuma turma com aula nesta semana.</p>
            )}
          </aside>
        </section>
      )}

      <section className="flex flex-wrap items-start gap-4">
        <div className={`${card} min-w-0 w-full basis-full px-5 py-5 min-[720px]:w-auto min-[720px]:flex-[999] min-[720px]:basis-0`}>
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <p className="m-0 text-[11px] font-bold uppercase tracking-wider text-[#0c1a13]">Compromissos da gestão</p>
              <p className="mt-1 text-sm text-[#4b5a52]">O que direção e coordenação combinaram para a semana. Quem não cumpriu diz o porquê, e a causa aparece ao lado.</p>
            </div>
            <button type="button" className="rounded-[10px] bg-[#15803d] px-3 py-2 text-xs font-bold text-white" onClick={() => setCreating((value) => !value)}>
              Novo compromisso
            </button>
          </div>
          {creating && (
            <form className="mt-3 grid gap-2 sm:grid-cols-[minmax(0,1fr)_160px_120px_auto]" onSubmit={saveCommitment}>
              <input className="rounded-lg border border-[#e2e7e1] px-3 py-2 text-sm" placeholder="O que foi combinado" value={draft.description} onChange={(event) => setDraft({ ...draft, description: event.target.value })} required />
              <input className="rounded-lg border border-[#e2e7e1] px-3 py-2 text-sm" placeholder="Responsável" value={draft.responsible_name} onChange={(event) => setDraft({ ...draft, responsible_name: event.target.value })} />
              <select className="rounded-lg border border-[#e2e7e1] px-2 py-2 text-sm" value={draft.date} onChange={(event) => setDraft({ ...draft, date: event.target.value })}>
                {(payload.days || []).map((day) => (
                  <option key={day.date} value={day.date}>{day.label}</option>
                ))}
              </select>
              <button type="submit" className="rounded-[10px] border border-[#cfe3d5] px-3 py-2 text-xs font-bold text-[#0f5132]">Salvar</button>
            </form>
          )}
          {payload.empty_commitments && !creating ? (
            <p className="mt-4 text-sm text-[#4b5a52]">Nenhum compromisso nesta semana.</p>
          ) : (
            <div className="mt-3 overflow-x-auto">
              <div className="min-w-[640px]">
                <div className="grid grid-cols-[minmax(0,1fr)_140px_64px_180px] gap-2.5 border-b border-[#eef1ed] px-1 pb-1.5 text-[10px] font-bold uppercase tracking-wider text-[#5d6b63]">
                  <span>Compromisso</span><span>Responsável</span><span>Dia</span><span>Situação</span>
                </div>
                {(payload.commitments || []).map((item) => (
                  <div key={item.id} className="grid grid-cols-[minmax(0,1fr)_140px_64px_180px] items-center gap-2.5 border-b border-[#f1f3f0] px-1 py-2">
                    <span className="text-sm leading-snug">
                      <strong className="font-semibold">{item.description}</strong>
                      {item.why ? <span className="block text-[11.5px]" style={{ color: item.status === 'Não feito' ? '#991b1b' : '#5d6b63' }}>{item.why}</span> : null}
                    </span>
                    <span className="inline-flex items-center gap-1.5 text-xs">
                      <span className="flex h-6 w-6 items-center justify-center rounded-full bg-[#e7f3ea] text-[10px] font-bold text-[#0f5132]">{item.initials}</span>
                      {item.responsible_name}
                    </span>
                    <span className="text-xs text-[#4b5a52]">{item.day}</span>
                    <span className="flex flex-wrap items-center gap-1">
                      <span className="rounded-full px-2 py-0.5 text-[11px] font-bold" style={{ background: item.bg, color: item.fg }}>{item.status}</span>
                      {item.is_completed !== true && (
                        <button type="button" className="text-[11px] font-bold text-[#166534]" onClick={() => mark(item, true)}>Feito</button>
                      )}
                      {item.is_completed !== false && (
                        <button type="button" className="text-[11px] font-bold text-[#991b1b]" onClick={() => mark(item, false)}>Não feito</button>
                      )}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          )}
          {causeFor && (
            <form className="mt-3 flex flex-wrap items-end gap-2" onSubmit={(event) => { event.preventDefault(); void saveCause(); }}>
              <label className="text-xs font-bold text-[#33433a]">
                Por que não aconteceu
                <select className="mt-1 block rounded-lg border border-[#e2e7e1] px-2 py-2 text-sm font-normal" value={cause} onChange={(event) => setCause(event.target.value)}>
                  {(payload.causes_list || []).map((item) => <option key={item}>{item}</option>)}
                </select>
              </label>
              <input className="rounded-lg border border-[#e2e7e1] px-3 py-2 text-sm" placeholder="Nota curta" value={note} onChange={(event) => setNote(event.target.value)} maxLength={240} />
              <button type="submit" className="rounded-[10px] bg-[#15803d] px-3 py-2 text-xs font-bold text-white">Registrar</button>
            </form>
          )}
        </div>

        <div className="flex w-full basis-full flex-col gap-4 min-[720px]:max-w-[400px] min-[720px]:flex-1 min-[720px]:basis-[280px]">
          <div className={`${card} px-5 py-4`}>
            <p className="m-0 text-[11px] font-bold uppercase tracking-wider text-[#0c1a13]">Compromissos cumpridos · 8 semanas</p>
            <div className="mt-2 flex items-baseline gap-2">
              <span className="font-['Space_Grotesk'] text-[28px] font-bold text-[#15803d]">
                {payload.series?.current_pct == null ? '—' : `${payload.series.current_pct}%`}
              </span>
              <span className="text-xs text-[#4b5a52]">nesta semana, dos que já venceram</span>
            </div>
            <div className="mt-3 flex h-[90px] items-end gap-1.5">
              {(payload.series?.bars || []).map((bar) => (
                <div key={bar.label} className="flex flex-1 flex-col items-center gap-1" title={bar.tip}>
                  <div className="w-full rounded-t" style={{ height: `${((bar.pct || 0) / maxBar) * 72}px`, background: bar.current ? '#15803d' : '#bbf7d0', minHeight: bar.pct ? 4 : 0 }} />
                  <span className="text-[10px] text-[#5d6b63]">{bar.label}</span>
                </div>
              ))}
            </div>
          </div>
          <div className={`${card} px-5 py-4`}>
            <p className="m-0 text-[11px] font-bold uppercase tracking-wider text-[#0c1a13]">Por que não aconteceu</p>
            <p className="mt-1 text-xs text-[#4b5a52]">Causas das aulas perdidas e dos compromissos não cumpridos, nas últimas 4 semanas.</p>
            <div className="mt-3 flex flex-col gap-2">
              {(payload.causes || []).length === 0 ? (
                <p className="text-sm text-[#4b5a52]">Nenhuma causa nestas semanas.</p>
              ) : payload.causes.map((item) => (
                <div key={item.label} className="grid grid-cols-[120px_minmax(0,1fr)_24px] items-center gap-2">
                  <span className="text-xs">{item.label}</span>
                  <div className="h-2 rounded-full bg-[#f1f3f0]">
                    <div className="h-full rounded-full bg-[#d97706]" style={{ width: `${item.width}%` }} />
                  </div>
                  <span className="text-right text-xs font-bold">{item.count}</span>
                </div>
              ))}
            </div>
            <button type="button" className="mt-3 rounded-[10px] border border-[#cfe3d5] px-3 py-2 text-xs font-bold text-[#0f5132] disabled:opacity-50" disabled={!payload.causes?.length} onClick={() => void openChallenge()}>
              Transformar a maior causa em desafio
            </button>
          </div>
        </div>
      </section>
      {notice ? <p className="text-sm text-[#0f5132]">{notice}</p> : null}
      {error ? <p className="text-sm text-red-700">{error}</p> : null}
    </div>
  );
}
