import { useEffect, useMemo, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { apiRequest } from '../services/api';

const COLUMNS = [
  { key: 'kaizen', name: 'Kaizen · a analisar', dot: '#b45309', hint: 'O que sobe do Gemba, o Kaizen ainda aberto e as sugestões à DeXter.' },
  { key: 'fazer', name: 'A fazer', dot: '#1d4ed8', hint: 'As 5 primeiras da trajetória e o que a escola trouxe do backlog.' },
  { key: 'fazendo', name: 'Fazendo', dot: '#0f766e', hint: 'Quem conduz já está definido e o trabalho anda.' },
  { key: 'feito', name: 'Feito', dot: '#64748b', hint: 'Tudo o que já foi concluído. Os mais recentes ficam à vista.' },
];

const ORIGIN = {
  Diagnóstico: ['#dbeafe', '#1d4ed8'],
  Gemba: ['#fef3c7', '#b45309'],
  Sugestão: ['#dcfce7', '#166534'],
  Gestão: ['#f1f3f0', '#33433a'],
};

function colors(origin) {
  return ORIGIN[origin] || ORIGIN.Gestão;
}

function concludeLines(conclusion) {
  const activitiesTotal = conclusion?.activities_total || 0;
  const criteriaTotal = conclusion?.criteria_total || 0;
  return {
    owner: conclusion?.has_owner ? 'Há quem conduza.' : 'Ainda sem quem conduza.',
    activities: activitiesTotal === 0 ? 'Nenhuma atividade cadastrada.' : `${conclusion?.open_activities || 0} atividades abertas.`,
    criteria: criteriaTotal === 0 ? 'Nenhum critério de pronto cadastrado.' : `${conclusion?.unchecked_criteria || 0} critérios não marcados de ${criteriaTotal}.`,
    checkin: `Último check-in: ${conclusion?.last_checkin ? new Date(conclusion.last_checkin).toLocaleDateString('pt-BR') : 'ainda não houve'}.`,
  };
}

export default function Desafios() {
  const navigate = useNavigate();
  const [board, setBoard] = useState(null);
  const [error, setError] = useState('');
  const [origin, setOrigin] = useState('Todos');
  const [selectedId, setSelectedId] = useState(null);
  const [columnTab, setColumnTab] = useState('kaizen');
  const [backlogOpen, setBacklogOpen] = useState(false);
  const [showAllDone, setShowAllDone] = useState(false);
  const [dialog, setDialog] = useState(null);
  const [busy, setBusy] = useState(false);

  async function load() {
    const data = await apiRequest('/td/desafios');
    setBoard(data);
    return data;
  }

  useEffect(() => {
    load().catch((err) => setError(err.message || 'Não foi possível abrir a trajetória.'));
  }, []);

  const filters = board?.filters || [];
  const visible = useMemo(() => {
    const cards = board?.cards || [];
    if (origin === 'Todos') return cards;
    return cards.filter((card) => card.origin === origin);
  }, [board, origin]);
  const selected = (board?.cards || []).find((card) => card.id === selectedId)
    || (board?.backlog || []).find((card) => card.id === selectedId)
    || null;

  async function run(action) {
    setBusy(true);
    setError('');
    try {
      await action();
      await load();
      setDialog(null);
    } catch (err) {
      setError(err.message || 'Não foi possível concluir a ação.');
    } finally {
      setBusy(false);
    }
  }

  function openCard(card) {
    if (card.kind === 'sprint' && (card.column === 'fazendo' || card.column === 'feito')) {
      navigate(`/trajetoria/${card.id}`);
      return;
    }
    setSelectedId(card.id);
  }

  function onDrop(target) {
    return async (event) => {
      event.preventDefault();
      const raw = event.dataTransfer.getData('text/plain');
      if (!raw) return;
      const card = JSON.parse(raw);
      if (card.column === 'kaizen' || card.kind === 'suggestion' || card.kind === 'kaizen') {
        setError('Do Kaizen, a iniciativa só sai pela análise.');
        return;
      }
      if (card.column === 'fazendo' && target === 'fazer') {
        setDialog({ type: 'confirm-move', card, target });
        return;
      }
      if (card.column === 'fazendo' && target === 'feito') {
        const detail = await apiRequest(`/td/desafios/${card.id}`);
        setDialog({ type: 'confirm-move', card, target, conclusion: detail.conclusion });
        return;
      }
      if (card.column === 'fazer' && target === 'fazendo') {
        await run(() => apiRequest(`/td/desafios/${card.id}/comecar`, { method: 'POST' }));
      }
    };
  }

  const tiles = useMemo(() => {
    const indicators = board?.indicators;
    if (!indicators) return [];
    return [
      { label: 'Fazendo', value: indicators.execution.value, hint: indicators.execution.hint, color: '#0f766e' },
      { label: 'A fazer', value: indicators.planned.value, hint: indicators.planned.hint, color: '#1d4ed8' },
      { label: 'Sugestões da semana', value: indicators.suggestions_week.value, hint: indicators.suggestions_week.hint, color: '#15803d' },
      { label: 'Feitas no mês', value: indicators.concluded_month.value, hint: indicators.concluded_month.hint, color: '#64748b' },
      { label: 'Sem resultado-chave', value: indicators.missing_kr.value, hint: indicators.missing_kr.hint, color: '#b45309' },
    ];
  }, [board]);

  return (
    <div className="mx-auto flex w-full max-w-[1280px] flex-col gap-5 px-4 py-6 text-[#0c1a13] md:px-8">
      <section className="flex flex-wrap items-end justify-between gap-4">
        <div className="max-w-3xl">
          <h1 className="font-display text-3xl tracking-tight">Trajetória da transformação digital</h1>
          <p className="mt-1.5 text-sm leading-relaxed text-[#4b5a52]">
            O kanban: tudo o que está sendo transformado passa por aqui, da entrada até o feito. O que sobe do Gemba e as sugestões entram pelo Kaizen; do plano da trajetória entram as 5 prioridades da DeXter, e o restante espera no backlog.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Link to="/td/plan" className="rounded-[10px] border border-[#cfe3d5] bg-white px-3 py-2 text-[12.5px] font-bold text-[#0f5132]">Plano da trajetória</Link>
          <button type="button" className="rounded-[10px] bg-[#15803d] px-3 py-2 text-[12.5px] font-bold text-white" onClick={() => setDialog({ type: 'new' })}>
            Nova iniciativa
          </button>
        </div>
      </section>

      {error && <p className="rounded-xl border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-800">{error}</p>}
      {board?.focus_alert && (
        <p className="rounded-xl border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-900">
          A DeXter pede foco: há mais de {board.focus_limit} iniciativas em A fazer e Fazendo.
        </p>
      )}

      <section className="grid grid-cols-2 gap-2 xl:grid-cols-5 xl:gap-3">
        {tiles.map((tile) => (
          <article key={tile.label} className="rounded-2xl border border-[#e2e7e1] bg-white px-3 py-3 xl:px-4 xl:py-4">
            <p className="text-[10px] font-bold uppercase tracking-[0.08em] text-[#5d6b63] xl:text-[11px]">{tile.label}</p>
            <p className="font-display text-2xl font-bold xl:text-3xl" style={{ color: tile.color }}>{tile.value}</p>
            <p className="text-[11.5px] leading-snug text-[#4b5a52] xl:text-[12.5px]">{tile.hint}</p>
          </article>
        ))}
      </section>

      <section className="rounded-2xl border border-[#e2e7e1] bg-[#fbfcfa] p-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <p className="text-sm font-bold">Backlog da trajetória · {board?.backlog_count || 0} iniciativas</p>
            <p className="text-[12.5px] text-[#4b5a52]">Na ordem de importância da DeXter. Leve ao quadro o que a escola quer atacar agora.</p>
          </div>
          <button type="button" className="rounded-[10px] border border-[#cfe3d5] bg-white px-3 py-2 text-[12.5px] font-bold text-[#0f5132]" onClick={() => setBacklogOpen((open) => !open)}>
            {backlogOpen ? 'Fechar o backlog' : 'Abrir o backlog'}
          </button>
        </div>
        {backlogOpen && (
          <div className="mt-3 overflow-x-auto rounded-xl border border-[#e2e7e1] bg-white">
            {(board?.backlog || []).map((item) => (
              <div key={item.id} className="grid gap-2 border-t border-[#eef1ed] px-3 py-3 md:grid-cols-[48px_minmax(0,1fr)_auto]">
                <span className="font-display text-sm font-bold text-[#1d4ed8]">{item.priority_rank || '—'}</span>
                <button type="button" className="text-left" onClick={() => setSelectedId(item.id)}>
                  {item.priority_reason && <p className="text-[12px] font-semibold text-[#92400e]">{item.priority_reason}</p>}
                  <p className="text-sm font-bold">{item.title}</p>
                  {item.block && <p className="text-[12px] text-[#0f5132]"><strong>Bloco de construção:</strong> {item.block}</p>}
                </button>
                <button
                  type="button"
                  className="rounded-[10px] border border-[#cfe3d5] px-3 py-2 text-[12.5px] font-bold text-[#0f5132]"
                  onClick={() => run(() => apiRequest(`/td/desafios/${item.id}/quadro`, { method: 'POST', body: JSON.stringify({ on_board: true }) }))}
                >
                  Levar ao quadro
                </button>
              </div>
            ))}
          </div>
        )}
      </section>

      <section className="flex flex-wrap gap-2">
        {filters.map((item) => (
          <button
            key={item.key}
            type="button"
            onClick={() => setOrigin(item.key)}
            className={`rounded-full border px-3 py-1.5 text-[12.5px] font-semibold ${origin === item.key ? 'border-[#0c1a13] bg-[#0c1a13] text-white' : 'border-[#d6ddd5] bg-white text-[#334155]'}`}
          >
            {item.label} · {item.count}
          </button>
        ))}
      </section>

      <div className="flex gap-2 md:hidden">
        {COLUMNS.map((column) => (
          <button key={column.key} type="button" className={`rounded-full px-3 py-1.5 text-xs font-bold ${columnTab === column.key ? 'bg-[#0c1a13] text-white' : 'bg-white'}`} onClick={() => setColumnTab(column.key)}>
            {column.name}
          </button>
        ))}
      </div>

      <section className="min-w-0 overflow-x-auto">
        <div className="grid gap-3 md:min-w-[820px] md:grid-cols-4">
          {COLUMNS.map((column) => {
            let cards = visible.filter((card) => card.column === column.key);
            if (column.key === 'feito' && !showAllDone) {
              cards = [...cards].sort((a, b) => String(b.updated_at || b.created_at || '').localeCompare(String(a.updated_at || a.created_at || ''))).slice(0, board?.feito_recentes || 6);
            }
            return (
              <Column
                key={column.key}
                column={column}
                cards={cards}
                total={column.key === 'feito' ? (board?.feito_total || cards.length) : cards.length}
                selectedId={selected?.id}
                onSelect={openCard}
                onDrop={onDrop(column.key)}
                active={column.key === columnTab}
                footer={column.key === 'feito' && (board?.feito_total || 0) > (board?.feito_recentes || 6) ? (
                  <button type="button" className="text-left text-[12.5px] font-bold text-[#0f5132]" onClick={() => setShowAllDone((value) => !value)}>
                    {showAllDone ? 'Mostrar os mais recentes' : `Ver todos os feitos (${board.feito_total})`}
                  </button>
                ) : null}
              />
            );
          })}
        </div>
      </section>

      {selected && (
        <div className="fixed inset-y-0 right-0 z-40 w-full overflow-auto border-l border-[#e2e7e1] bg-white p-5 shadow-[-18px_0_50px_rgba(12,59,34,0.16)] sm:max-w-[400px]">
          <button type="button" className="mb-2 text-sm font-bold text-[#0f5132]" onClick={() => setSelectedId(null)}>Fechar</button>
          <Detail
            card={selected}
            rule={board?.priority_rule}
            onAnalyze={() => navigate(`/trajetoria/kaizen/${selected.id}`)}
            onStart={() => run(() => apiRequest(`/td/desafios/${selected.id}/comecar`, { method: 'POST' }))}
            onBacklog={() => run(() => apiRequest(`/td/desafios/${selected.id}/quadro`, { method: 'POST', body: JSON.stringify({ on_board: false }) }))}
            onPropose={(again = false) => run(() => apiRequest(`/td/desafios/${selected.id}/proposta`, { method: 'POST', body: JSON.stringify({ again }) }))}
            onAccept={() => setDialog({ type: 'accept', card: selected })}
            onWriteOwn={() => setDialog({ type: 'accept', card: { ...selected, proposed_title: selected.title, proposed_question: selected.question || '', proposed_metric: selected.metric || '' } })}
          />
        </div>
      )}

      {dialog && (
        <Dialog
          dialog={dialog}
          krs={board?.krs || []}
          blocks={board?.blocks || []}
          busy={busy}
          onClose={() => setDialog(null)}
          onSubmit={(body) => {
            if (dialog.type === 'new') {
              return run(() => apiRequest('/td/desafios', { method: 'POST', body: JSON.stringify(body) }));
            }
            if (dialog.type === 'accept') {
              return run(() => apiRequest(`/td/desafios/${dialog.card.id}/aceitar-proposta`, { method: 'POST', body: JSON.stringify(body) }));
            }
            if (dialog.type === 'confirm-move') {
              return run(() => apiRequest(`/td/desafios/${dialog.card.id}/mover`, { method: 'POST', body: JSON.stringify({ target: dialog.target, confirm: true, reason: body.reason || '' }) }));
            }
            return null;
          }}
        />
      )}
    </div>
  );
}

function Column({ column, cards, total, selectedId, onSelect, onDrop, active, footer }) {
  return (
    <div
      className={`min-h-[280px] flex-col gap-2 rounded-2xl bg-[#eef2ed] p-2.5 ${active ? 'flex' : 'hidden'} md:flex`}
      onDragOver={(event) => event.preventDefault()}
      onDrop={onDrop}
    >
      <div className="flex items-center justify-between px-1.5">
        <span className="flex items-center gap-2 text-[13px] font-extrabold">
          <span className="h-2 w-2 rounded-full" style={{ background: column.dot }} />
          {column.name}
        </span>
        <span className="font-display text-[13px] font-bold text-[#5d6b63]">{total}</span>
      </div>
      <p className="px-1.5 text-[11.5px] leading-snug text-[#5d6b63]">{column.hint}</p>
      {cards.map((card) => (
        <CardButton key={card.id} card={card} selected={card.id === selectedId} onSelect={onSelect} />
      ))}
      {footer}
    </div>
  );
}

function CardButton({ card, selected, onSelect }) {
  const [bg, fg] = colors(card.origin);
  return (
    <button
      type="button"
      draggable={card.kind === 'sprint' && card.column !== 'kaizen'}
      onDragStart={(event) => event.dataTransfer.setData('text/plain', JSON.stringify({ id: card.id, kind: card.kind, column: card.column }))}
      onClick={() => onSelect(card)}
      className="flex flex-col gap-1.5 rounded-xl bg-white p-3 text-left"
      style={{ border: selected ? '2px solid #15803d' : '1px solid #e2e7e1' }}
    >
      {card.priority_reason && <span className="rounded-lg bg-[#fff7ed] px-2 py-1 text-[11.5px] leading-snug text-[#92400e]">{card.priority_reason}</span>}
      <div className="flex flex-wrap items-center gap-1.5">
        <span className="rounded-full px-2 py-0.5 text-[11px] font-bold" style={{ background: bg, color: fg }}>{card.origin}</span>
        {card.flag && <span className="text-[11px] font-bold text-[#5d6b63]">{card.flag}</span>}
        {card.recomendada && card.column === 'fazer' && (
          <span className="rounded-full bg-[#dcfce7] px-2 py-0.5 text-[11px] font-bold text-[#166534]">Recomendada pela DeXter para começar</span>
        )}
      </div>
      <strong className="break-words text-[13.5px] leading-snug">{card.title}</strong>
      {card.block && <span className="text-[11.5px] text-[#0f5132]"><strong>Bloco de construção:</strong> {card.block}</span>}
      {card.question && <span className="text-[11.5px] text-[#4b5a52]">{card.question}</span>}
      {card.metric && <span className="text-[11.5px] text-[#4b5a52]">Métrica: {card.metric}</span>}
      {(card.needs_value_copy || (!card.question && !card.metric && card.kind === 'sprint')) && (
        <span className="text-[11.5px] text-[#92400e]">A DeXter pode propor o título pelo valor, a pergunta e a métrica</span>
      )}
      <span className={`text-[11.5px] leading-snug ${card.kr_missing ? 'text-amber-700' : 'text-[#4b5a52]'}`}>{card.kr}</span>
    </button>
  );
}

function Detail({ card, rule, onAnalyze, onStart, onBacklog, onPropose, onAccept, onWriteOwn }) {
  const [bg, fg] = colors(card.origin);
  return (
    <aside>
      <div className="flex items-center justify-between gap-2">
        <span className="rounded-full px-2 py-0.5 text-[11px] font-bold" style={{ background: bg, color: fg }}>{card.origin}</span>
      </div>
      {(card.priority_reason || (rule && card.origin === 'Diagnóstico')) && (
        <div className="mt-3 rounded-lg bg-[#fff7ed] px-3 py-2 text-[12.5px] text-[#92400e]">
          {card.priority_reason && <p>{card.priority_reason}</p>}
          {rule && card.origin === 'Diagnóstico' && <p className={card.priority_reason ? 'mt-1' : ''}>{rule}</p>}
        </div>
      )}
      <h2 className="mt-3 font-display text-lg font-bold leading-snug">{card.title}</h2>
      {card.block && <p className="mt-1 text-[13px] text-[#0f5132]"><strong>Bloco de construção:</strong> {card.block}</p>}
      {card.question && <p className="mt-2 text-[13px]">{card.question}</p>}
      {card.metric && <p className="mt-1 text-[13px] text-[#4b5a52]">Métrica de sucesso: {card.metric}</p>}
      {(card.needs_value_copy || !card.question || !card.metric) && card.kind === 'sprint' && (
        <p className="mt-2 text-[13px] text-[#92400e]">A DeXter pode propor o título pelo valor, a pergunta e a métrica</p>
      )}
      <p className="mt-3 text-[13px] leading-snug">{card.from}</p>
      <p className={`mt-2 text-[13px] ${card.kr_missing ? 'text-amber-700' : ''}`}>{card.kr}</p>
      {card.proposed_title && (
        <div className="mt-3 rounded-xl border border-[#cfe3d5] bg-[#f0f7f2] p-3 text-[13px]">
          <p className="font-bold">A DeXter propõe</p>
          <p>{card.proposed_title}</p>
          <p>{card.proposed_question}</p>
          <p>{card.proposed_metric}</p>
          <div className="mt-2 flex flex-wrap gap-2">
            <button type="button" className="rounded-[10px] bg-[#15803d] px-3 py-2 text-[12.5px] font-bold text-white" onClick={onAccept}>Aceitar ou editar</button>
            <button type="button" className="rounded-[10px] border border-[#cfe3d5] px-3 py-2 text-[12.5px] font-bold text-[#0f5132]" onClick={() => onPropose(true)}>Pedir outra</button>
          </div>
        </div>
      )}
      {card.proposal_unavailable && !card.proposed_title && (
        <div className="mt-3 rounded-xl border border-[#cfe3d5] bg-[#f0f7f2] p-3 text-[13px]">
          <p>A DeXter ainda não tem uma boa proposta para esta iniciativa</p>
          <div className="mt-2 flex flex-wrap gap-2">
            <button type="button" className="rounded-[10px] bg-[#15803d] px-3 py-2 text-[12.5px] font-bold text-white" onClick={onWriteOwn}>Escrever eu mesma</button>
            <button type="button" className="rounded-[10px] border border-[#cfe3d5] px-3 py-2 text-[12.5px] font-bold text-[#0f5132]" onClick={() => onPropose(true)}>Pedir outra</button>
          </div>
        </div>
      )}
      <div className="mt-3 flex flex-wrap gap-2">
        {card.column === 'kaizen' && (
          <button type="button" className="rounded-[10px] bg-[#15803d] px-3 py-2 text-[12.5px] font-bold text-white" onClick={onAnalyze}>Analisar</button>
        )}
        {card.kind === 'sprint' && card.column === 'fazer' && (
          <button type="button" className="rounded-[10px] bg-[#15803d] px-3 py-2 text-[12.5px] font-bold text-white" onClick={onStart}>Começar</button>
        )}
        {card.kind === 'sprint' && card.column === 'fazer' && card.origin === 'Diagnóstico' && (
          <button type="button" className="rounded-[10px] border border-[#cfe3d5] px-3 py-2 text-[12.5px] font-bold text-[#0f5132]" onClick={onBacklog}>Devolver ao backlog</button>
        )}
        {card.kind === 'sprint' && !card.proposed_title && !card.proposal_unavailable && (
          <button type="button" className="rounded-[10px] border border-[#cfe3d5] px-3 py-2 text-[12.5px] font-bold text-[#0f5132]" onClick={() => onPropose(false)}>Pedir título pelo valor</button>
        )}
      </div>
    </aside>
  );
}

function Dialog({ dialog, krs, blocks, busy, onClose, onSubmit }) {
  const [title, setTitle] = useState(dialog.card?.proposed_title || dialog.card?.title || '');
  const [question, setQuestion] = useState(dialog.card?.proposed_question || '');
  const [metric, setMetric] = useState(dialog.card?.proposed_metric || '');
  const [krId, setKrId] = useState('');
  const [blockId, setBlockId] = useState('');
  const [owner, setOwner] = useState('');
  const [reason, setReason] = useState('');
  const heading = {
    new: 'Nova iniciativa',
    accept: 'Aceitar o título pelo valor',
    'confirm-move': dialog.target === 'feito' ? 'Concluir a iniciativa?' : 'Voltar para A fazer?',
  }[dialog.type];
  return (
    <div className="fixed inset-0 z-40 flex items-end justify-center bg-black/30 p-4 md:items-center">
      <form
        className="w-full max-w-md rounded-2xl bg-white p-5"
        onSubmit={(event) => {
          event.preventDefault();
          if (dialog.type === 'confirm-move') onSubmit({ reason });
          else onSubmit({ title, question, metric, kr_id: krId, block_id: blockId, owner_name: owner });
        }}
      >
        <h3 className="font-display text-lg font-bold">{heading}</h3>
        {dialog.type !== 'confirm-move' && (
          <>
            <label className="mt-3 block text-sm font-semibold">Título pelo valor
              <input className="mt-1 w-full rounded-lg border px-3 py-2" value={title} onChange={(event) => setTitle(event.target.value)} required />
            </label>
            <label className="mt-3 block text-sm font-semibold">Como poderíamos…?
              <input className="mt-1 w-full rounded-lg border px-3 py-2" value={question} onChange={(event) => setQuestion(event.target.value)} />
            </label>
            <label className="mt-3 block text-sm font-semibold">Métrica de sucesso
              <input className="mt-1 w-full rounded-lg border px-3 py-2" value={metric} onChange={(event) => setMetric(event.target.value)} />
            </label>
            {dialog.type === 'new' && (
              <>
                <label className="mt-3 block text-sm font-semibold">Bloco de construção
                  <select className="mt-1 w-full rounded-lg border px-3 py-2" value={blockId} onChange={(event) => setBlockId(event.target.value)} required>
                    <option value="">Escolha o bloco</option>
                    {blocks.map((block) => <option key={block.id} value={block.id}>{block.name}</option>)}
                  </select>
                </label>
                <label className="mt-3 block text-sm font-semibold">Resultado-chave
                  <select className="mt-1 w-full rounded-lg border px-3 py-2" value={krId} onChange={(event) => setKrId(event.target.value)}>
                    <option value="">Sem resultado-chave ainda</option>
                    {krs.map((group) => (
                      <optgroup key={group.id} label={group.label}>
                        {group.items.map((item) => <option key={item.id} value={item.id}>{item.label}</option>)}
                      </optgroup>
                    ))}
                  </select>
                </label>
                <label className="mt-3 block text-sm font-semibold">Dono
                  <input className="mt-1 w-full rounded-lg border px-3 py-2" value={owner} onChange={(event) => setOwner(event.target.value)} />
                </label>
              </>
            )}
          </>
        )}
        {dialog.type === 'confirm-move' && dialog.target !== 'feito' && <p className="mt-2 text-sm text-[#4b5a52]">A mudança segue a regra do quadro.</p>}
        {dialog.type === 'confirm-move' && dialog.target === 'feito' && (
          <>
            <ul className="mt-3 list-disc space-y-1 pl-5 text-sm text-[#4b5a52]">
              <li>{concludeLines(dialog.conclusion).owner}</li>
              <li>{concludeLines(dialog.conclusion).activities}</li>
              <li>{concludeLines(dialog.conclusion).criteria}</li>
              <li>{concludeLines(dialog.conclusion).checkin}</li>
            </ul>
            <label className="mt-3 block text-sm font-semibold">Motivo
              <textarea className="mt-1 w-full rounded-lg border px-3 py-2" rows={3} value={reason} onChange={(event) => setReason(event.target.value)} required />
            </label>
          </>
        )}
        <div className="mt-4 flex justify-end gap-2">
          <button type="button" className="rounded-lg px-3 py-2 text-sm" onClick={onClose}>Cancelar</button>
          <button type="submit" disabled={busy} className="rounded-lg bg-[#15803d] px-3 py-2 text-sm font-bold text-white">Confirmar</button>
        </div>
      </form>
    </div>
  );
}
