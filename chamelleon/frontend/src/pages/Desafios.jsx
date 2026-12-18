import { useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { apiRequest } from '../services/api';
import { usesEducationNav } from '../utils/journeyState';

const COLUMNS = [
  { key: 'sugestoes', name: 'Sugestões', dot: '#16a34a', hint: 'Ideias da equipe enviadas à DeXter. A gestão decide o que vira desafio.' },
  { key: 'planejado', name: 'Planejado', dot: '#1d4ed8', hint: 'Com dono e resultado-chave, esperando quem conduz ou o início.' },
  { key: 'execucao', name: 'Em execução', dot: '#0f766e', hint: 'Quem conduz já está definido e o trabalho anda.' },
  { key: 'concluido', name: 'Concluído', dot: '#64748b', hint: 'Fechados no mês.' },
];

const ORIGIN = {
  Roadmap: ['#dbeafe', '#1d4ed8'],
  Gemba: ['#fef3c7', '#b45309'],
  Sugestão: ['#dcfce7', '#166534'],
  Gestão: ['#f1f3f0', '#33433a'],
};

const STATUS_COLOR = {
  Backlog: '#5d6b63',
  Bloqueada: '#dc2626',
  'Em andamento': '#1d4ed8',
  'Concluída': '#15803d',
};

function colors(origin) {
  return ORIGIN[origin] || ORIGIN.Gestão;
}

export default function Desafios() {
  const [board, setBoard] = useState(null);
  const [error, setError] = useState('');
  const [origin, setOrigin] = useState('Todos');
  const [selectedId, setSelectedId] = useState(null);
  const [columnTab, setColumnTab] = useState('sugestoes');
  const [dialog, setDialog] = useState(null);
  const [busy, setBusy] = useState(false);
  const { sector, frameworkId } = useAuth();
  const place = usesEducationNav(frameworkId, sector) ? 'escola' : 'empresa';

  async function load() {
    const data = await apiRequest('/td/desafios');
    setBoard(data);
    return data;
  }

  useEffect(() => {
    load().catch((err) => setError(err.message || 'Não foi possível abrir os desafios.'));
  }, []);

  const cards = board?.cards || [];
  const visible = cards.filter((card) => origin === 'Todos' || card.origin === origin);
  const selected = cards.find((card) => card.id === selectedId) || null;

  const filters = board?.filters || [];
  const indicators = board?.indicators;

  async function run(action) {
    setBusy(true);
    setError('');
    try {
      await action();
      const data = await load();
      setDialog(null);
      if (data?.cards?.length && !data.cards.some((card) => card.id === selectedId)) {
        setSelectedId(data.cards[0].id);
      }
    } catch (err) {
      setError(err.message || 'Não foi possível concluir a ação.');
    } finally {
      setBusy(false);
    }
  }

  function onDrop(target) {
    return async (event) => {
      event.preventDefault();
      const raw = event.dataTransfer.getData('text/plain');
      if (!raw) return;
      const card = JSON.parse(raw);
      if (card.kind === 'suggestion') {
        if (target === 'execucao' || target === 'concluido') {
          setError('Não dá para pular de Sugestões para Em execução.');
          return;
        }
        if (target === 'planejado') setDialog({ type: 'transform', card });
        return;
      }
      if (card.column === 'execucao' && (target === 'planejado' || target === 'concluido')) {
        setDialog({ type: 'confirm-move', card, target });
        return;
      }
      if (card.column === 'planejado' && target === 'execucao') {
        await run(() => apiRequest(`/td/desafios/${card.id}/comecar`, { method: 'POST' }));
      }
    };
  }

  const tiles = useMemo(() => {
    if (!indicators) return [];
    return [
      { label: 'Em execução', value: indicators.execution.value, hint: indicators.execution.hint, color: '#0f766e' },
      { label: 'Planejados', value: indicators.planned.value, hint: indicators.planned.hint, color: '#1d4ed8' },
      { label: 'Sugestões novas', value: indicators.suggestions_week.value, hint: indicators.suggestions_week.hint, color: '#15803d' },
      { label: 'Concluídos no mês', value: indicators.concluded_month.value, hint: indicators.concluded_month.hint, color: '#64748b' },
      { label: 'Sem resultado-chave', value: indicators.missing_kr.value, hint: indicators.missing_kr.hint, color: '#b45309' },
    ];
  }, [indicators]);

  return (
    <div className="mx-auto flex w-full max-w-[1280px] flex-col gap-5 px-4 py-6 text-[#0c1a13] md:px-8">
      <section className="flex flex-wrap items-end justify-between gap-4">
        <div className="max-w-3xl">
          <h1 className="font-display text-3xl tracking-tight">Desafios</h1>
          <p className="mt-1.5 text-sm leading-relaxed text-[#4b5a52]">
            Todos os desafios da {place} num lugar só: os que nascem do roadmap, os que sobem do Gemba e as sugestões que a equipe manda à DeXter. Cada um sabe de onde veio e que resultado-chave move.
          </p>
        </div>
        <button type="button" className="rounded-[10px] bg-[#15803d] px-3 py-2 text-[12.5px] font-bold text-white" onClick={() => setDialog({ type: 'new' })}>
          Novo desafio
        </button>
      </section>

      {error && <p className="rounded-xl border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-800">{error}</p>}

      <section className="grid grid-cols-2 gap-2 xl:grid-cols-5 xl:gap-3">
        {tiles.map((tile) => (
          <article key={tile.label} className="rounded-2xl border border-[#e2e7e1] bg-white px-3 py-3 xl:px-4 xl:py-4">
            <p className="text-[10px] font-bold uppercase tracking-[0.08em] text-[#5d6b63] xl:text-[11px]">{tile.label}</p>
            <p className="font-display text-2xl font-bold xl:text-3xl" style={{ color: tile.color }}>{tile.value}</p>
            <p className="text-[11.5px] leading-snug text-[#4b5a52] xl:text-[12.5px]">{tile.hint}</p>
          </article>
        ))}
      </section>

      <section className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap gap-2">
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
        </div>
        <span className="text-xs text-[#5d6b63]">Arraste entre as colunas ou use os botões do cartão.</span>
      </section>

      <div className="flex gap-2 md:hidden">
        {COLUMNS.map((column) => (
          <button key={column.key} type="button" className={`rounded-full px-3 py-1.5 text-xs font-bold ${columnTab === column.key ? 'bg-[#0c1a13] text-white' : 'bg-white'}`} onClick={() => setColumnTab(column.key)}>
            {column.name}
          </button>
        ))}
      </div>

      <section>
        <div className="min-w-0 overflow-x-auto">
          <div className="grid gap-3 md:min-w-[720px] md:grid-cols-4">
            {COLUMNS.map((column) => (
              <Column
                key={column.key}
                column={column}
                cards={visible.filter((card) => card.column === column.key)}
                selectedId={selected?.id}
                onSelect={setSelectedId}
                onDrop={onDrop(column.key)}
                active={column.key === columnTab}
              />
            ))}
          </div>
        </div>
      </section>
      {selected && (
        <div className="fixed inset-y-0 right-0 z-40 w-full overflow-auto border-l border-[#e2e7e1] bg-white p-5 shadow-[-18px_0_50px_rgba(12,59,34,0.16)] sm:max-w-[400px]">
          <button type="button" className="mb-2 text-sm font-bold text-[#0f5132]" onClick={() => setSelectedId(null)}>Fechar</button>
          <Detail
            card={selected}
            onTransform={() => setDialog({ type: 'transform', card: selected })}
            onDiscard={() => setDialog({ type: 'discard', card: selected })}
            onStart={() => run(() => apiRequest(`/td/desafios/${selected.id}/comecar`, { method: 'POST' }))}
            onConclude={() => setDialog({ type: 'confirm-move', card: selected, target: 'concluido' })}
          />
        </div>
      )}

      {(board?.backlog_count || 0) > 0 && (
        <Link to="/td/plan" className="text-sm font-semibold text-[#15803d]">
          Mais {board.backlog_count} no roadmap
        </Link>
      )}

      {dialog && (
        <Dialog
          dialog={dialog}
          krs={board?.krs || []}
          busy={busy}
          onClose={() => setDialog(null)}
          onSubmit={(body) => {
            if (dialog.type === 'transform') {
              return run(() => apiRequest(`/td/desafios/sugestoes/${dialog.card.id}/transformar`, { method: 'POST', body: JSON.stringify(body) }));
            }
            if (dialog.type === 'discard') {
              return run(() => apiRequest(`/td/desafios/sugestoes/${dialog.card.id}/descartar`, { method: 'POST', body: JSON.stringify(body) }));
            }
            if (dialog.type === 'new') {
              return run(() => apiRequest('/td/desafios', { method: 'POST', body: JSON.stringify(body) }));
            }
            if (dialog.type === 'confirm-move') {
              return run(() => apiRequest(`/td/desafios/${dialog.card.id}/mover`, { method: 'POST', body: JSON.stringify({ target: dialog.target, confirm: true }) }));
            }
            return null;
          }}
        />
      )}
    </div>
  );
}

function Column({ column, cards, selectedId, onSelect, onDrop, active }) {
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
        <span className="font-display text-[13px] font-bold text-[#5d6b63]">{cards.length}</span>
      </div>
      <p className="px-1.5 text-[11.5px] leading-snug text-[#5d6b63]">{column.hint}</p>
      {cards.map((card) => (
        <CardButton key={card.id} card={card} selected={card.id === selectedId} onSelect={onSelect} />
      ))}
    </div>
  );
}

function CardButton({ card, selected, onSelect }) {
  const [bg, fg] = colors(card.origin);
  const pct = card.pct;
  return (
    <button
      type="button"
      draggable
      onDragStart={(event) => event.dataTransfer.setData('text/plain', JSON.stringify({ id: card.id, kind: card.kind, column: card.column }))}
      onClick={() => onSelect(card.id)}
      className="flex flex-col gap-1.5 rounded-xl bg-white p-3 text-left"
      style={{ border: selected ? '2px solid #15803d' : '1px solid #e2e7e1' }}
    >
      <div className="flex flex-wrap items-center gap-1.5">
        <span className="rounded-full px-2 py-0.5 text-[11px] font-bold" style={{ background: bg, color: fg }}>{card.origin}</span>
        {card.flag && <span className="text-[11px] font-bold" style={{ color: card.flag === 'Sem quem conduza' ? '#dc2626' : card.flag === 'Nova' ? '#15803d' : '#5d6b63' }}>{card.flag}</span>}
      </div>
      <strong className="break-words text-[13.5px] leading-snug">{card.title}</strong>
      <span className={`text-[11.5px] leading-snug ${card.kr_missing ? 'text-amber-700' : 'text-[#4b5a52]'}`}>{card.kr}</span>
      <div className="flex items-center justify-between gap-2">
        <span className="flex items-center gap-1.5 text-[11.5px]">
          <span className="flex h-[22px] w-[22px] items-center justify-center rounded-full bg-[#e7f3ea] text-[9.5px] font-bold text-[#0f5132]">{card.initials}</span>
          {card.owner}
        </span>
        {card.kind !== 'suggestion' && <span className="font-display text-xs font-bold text-[#0f5132]">{pct ?? 0}%</span>}
      </div>
      {card.kind !== 'suggestion' && (
        <div className="h-[5px] rounded-full bg-[#eef1ed]">
          <div className="h-full rounded-full" style={{ width: `${pct ?? 0}%`, background: (pct ?? 0) >= 100 ? '#64748b' : '#15803d' }} />
        </div>
      )}
    </button>
  );
}

function Detail({ card, onTransform, onDiscard, onStart, onConclude }) {
  const [bg, fg] = colors(card.origin);
  const noSquad = card.kind === 'sprint' && card.column === 'planejado' && card.squad.length === 0;
  return (
    <aside className="w-full rounded-[18px] border border-[#e2e7e1] bg-white p-5 md:sticky md:top-4">
      <div className="flex items-center justify-between gap-2">
        <span className="rounded-full px-2 py-0.5 text-[11px] font-bold" style={{ background: bg, color: fg }}>{card.origin}</span>
        <span className="rounded-full bg-[#f1f3f0] px-2 py-0.5 text-[11px] font-bold text-[#33433a]">{COLUMNS.find((item) => item.key === card.column)?.name}</span>
      </div>
      <h2 className="mt-3 font-display text-lg font-bold leading-snug">{card.title}</h2>
      <div className="mt-3 rounded-xl border border-[#eef1ed] bg-[#fbfcfa] p-3">
        <p className="text-[10px] font-bold uppercase tracking-wide text-[#5d6b63]">De onde veio</p>
        <p className="mt-1 text-[13px] leading-snug">{card.from}</p>
      </div>
      <div className="mt-3">
        <p className="text-xs font-bold text-[#33433a]">Resultado-chave que move</p>
        <p className={`mt-1 text-[13px] ${card.kr_missing ? 'text-amber-700' : ''}`}>{card.kr}</p>
      </div>
      <div className="mt-3 border-t border-[#eef1ed] pt-3">
        <p className="text-xs font-bold text-[#33433a]">Quem conduz</p>
        <div className="mt-1.5 flex flex-wrap gap-1.5">
          {card.squad.map((name) => (
            <span key={name} className="rounded-full bg-[#e7f3ea] px-2.5 py-1 text-xs font-semibold text-[#0f5132]">{name}</span>
          ))}
        </div>
        {noSquad && <p className="mt-1 text-[12.5px] font-semibold text-[#991b1b]">Ainda sem quem conduza.</p>}
      </div>
      {card.activities.length > 0 && (
        <div className="mt-3 border-t border-[#eef1ed] pt-3">
          <p className="text-xs font-bold text-[#33433a]">Próximas atividades</p>
          {card.activities.map((item) => (
            <div key={item.title} className="mt-1 flex justify-between gap-2 text-[12.5px]">
              <span>{item.title}</span>
              <span className="font-bold" style={{ color: STATUS_COLOR[item.status] || '#5d6b63' }}>{item.status}</span>
            </div>
          ))}
        </div>
      )}
      <div className="mt-3 flex flex-wrap gap-2">
        {card.kind === 'suggestion' && (
          <>
            <button type="button" className="rounded-[10px] bg-[#15803d] px-3 py-2 text-[12.5px] font-bold text-white" onClick={onTransform}>Transformar em desafio</button>
            <button type="button" className="rounded-[10px] border border-[#cfe3d5] bg-white px-3 py-2 text-[12.5px] font-bold text-[#0f5132]" onClick={onDiscard}>Descartar com motivo</button>
          </>
        )}
        {card.kind === 'sprint' && card.column === 'planejado' && (
          noSquad ? (
            <Link to="/professionals-manager" className="rounded-[10px] bg-[#15803d] px-3 py-2 text-[12.5px] font-bold text-white">Definir quem conduz</Link>
          ) : (
            <button type="button" className="rounded-[10px] bg-[#15803d] px-3 py-2 text-[12.5px] font-bold text-white" onClick={onStart}>Começar</button>
          )
        )}
        {card.kind === 'sprint' && (
          <Link to={`/td/kanban?sprint=${card.id}`} className="rounded-[10px] border border-[#cfe3d5] bg-white px-3 py-2 text-[12.5px] font-bold text-[#0f5132]">Abrir na execução</Link>
        )}
        {card.kr_id && (
          <Link to={`/strategic-planning?kr=${card.kr_id}`} className="rounded-[10px] border border-[#cfe3d5] bg-white px-3 py-2 text-[12.5px] font-bold text-[#0f5132]">Ver resultado-chave</Link>
        )}
        {card.kind === 'sprint' && card.column === 'execucao' && (
          <button type="button" className="rounded-[10px] border border-[#cfe3d5] bg-white px-3 py-2 text-[12.5px] font-bold text-[#0f5132]" onClick={onConclude}>Concluir</button>
        )}
      </div>
    </aside>
  );
}

function Dialog({ dialog, krs, busy, onClose, onSubmit }) {
  const [title, setTitle] = useState(dialog.card?.title || '');
  const [krId, setKrId] = useState('');
  const [owner, setOwner] = useState('');
  const [reason, setReason] = useState('');
  const heading = {
    transform: 'Transformar em desafio',
    discard: 'Descartar com motivo',
    new: 'Novo desafio',
    'confirm-move': dialog.target === 'concluido' ? 'Concluir o desafio?' : 'Voltar para Planejado?',
  }[dialog.type];
  return (
    <div className="fixed inset-0 z-40 flex items-end justify-center bg-black/30 p-4 md:items-center">
      <form
        className="w-full max-w-md rounded-2xl bg-white p-5"
        onSubmit={(event) => {
          event.preventDefault();
          if (dialog.type === 'discard') onSubmit({ reason });
          else if (dialog.type === 'confirm-move') onSubmit({});
          else onSubmit({ title, kr_id: krId, owner_name: owner });
        }}
      >
        <h3 className="font-display text-lg font-bold">{heading}</h3>
        {dialog.type !== 'discard' && dialog.type !== 'confirm-move' && (
          <>
            <label className="mt-3 block text-sm font-semibold">Título
              <input className="mt-1 w-full rounded-lg border px-3 py-2" value={title} onChange={(event) => setTitle(event.target.value)} required />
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
        {dialog.type === 'discard' && (
          <label className="mt-3 block text-sm font-semibold">Motivo
            <textarea className="mt-1 w-full rounded-lg border px-3 py-2" value={reason} onChange={(event) => setReason(event.target.value)} required />
          </label>
        )}
        {dialog.type === 'confirm-move' && <p className="mt-2 text-sm text-[#4b5a52]">A mudança segue a mesma regra do botão do cartão.</p>}
        <div className="mt-4 flex justify-end gap-2">
          <button type="button" className="rounded-lg px-3 py-2 text-sm" onClick={onClose}>Cancelar</button>
          <button type="submit" disabled={busy} className="rounded-lg bg-[#15803d] px-3 py-2 text-sm font-bold text-white">Confirmar</button>
        </div>
      </form>
    </div>
  );
}
