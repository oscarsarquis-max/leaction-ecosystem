import { useCallback, useEffect, useMemo, useState } from 'react';
import { useLocation } from 'react-router-dom';
import GenesisProgressOverlay from '../components/td/GenesisProgressOverlay';
import TdReadinessChecklist from '../components/td/TdReadinessChecklist';
import { useAuth } from '../context/AuthContext';
import { useGenesisProgress } from '../hooks/useGenesisProgress';
import { findingsFromSnapshot } from '../utils/managerText';
import { apiRequest } from '../services/api';
import { generateTdPlan, getTdPlan, getTdReadinessStatus } from '../services/tdApi';
import { formatDecimal, plainLabel } from '../utils/managerText';

function fullName(value) {
  return plainLabel(String(value || '').replace(/\s*\([^)]*\)/g, '').trim());
}

const GROUPS = [
  { key: 'agir_agora', name: 'Agir agora', hint: 'Urgência alta e prática ainda abaixo do limiar.', bg: '#fef2f2', bd: '#fecaca', fg: '#991b1b' },
  { key: 'fortalecer', name: 'Fortalecer', hint: 'A prática já existe e a urgência pede avanço.', bg: '#fff7ed', bd: '#fed7aa', fg: '#9a3412' },
  { key: 'sustentar', name: 'Sustentar', hint: 'A prática atual já cobre a urgência.', bg: '#f0fdf4', bd: '#bbf7d0', fg: '#166534' },
  { key: 'acompanhar', name: 'Acompanhar', hint: 'A urgência ainda não pede uma iniciativa.', bg: '#f8fafc', bd: '#e2e8f0', fg: '#334155' },
];

export default function TdPlanManager() {
  const { journey, refreshProfile } = useAuth();
  const location = useLocation();
  const [showPreview, setShowPreview] = useState(
    () => import.meta.env.DEV && new URLSearchParams(location.search).get('preview') === 'geracao',
  );
  const [plan, setPlan] = useState(null);
  const [trajetoria, setTrajetoria] = useState(null);
  const [selected, setSelected] = useState(null);
  const [loading, setLoading] = useState(true);
  const [generating, setGenerating] = useState(false);
  const [error, setError] = useState('');
  const [readiness, setReadiness] = useState(null);
  const [readinessLoading, setReadinessLoading] = useState(true);
  const [openSustain, setOpenSustain] = useState(false);
  const [openWatch, setOpenWatch] = useState(false);

  const statusIa = (journey?.status_ia || '').toUpperCase();
  const isProcessing = statusIa === 'PENDENTE' || statusIa === 'PROCESSANDO';
  const iaReady = readiness?.is_ready === true;

  const loadReadiness = useCallback(async () => {
    setReadinessLoading(true);
    try {
      setReadiness(await getTdReadinessStatus());
    } catch {
      setReadiness(null);
    } finally {
      setReadinessLoading(false);
    }
  }, []);

  const load = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const [planRes, board] = await Promise.all([getTdPlan(), apiRequest('/td/plan/trajetoria')]);
      setPlan(planRes.plan || null);
      setTrajetoria(board);
      const first = (board.pares || [])[0];
      setSelected((current) => current || first || null);
    } catch (err) {
      setError(err.message || 'Não foi possível abrir o plano da trajetória.');
    } finally {
      setLoading(false);
    }
  }, []);

  const genesis = useGenesisProgress({
    onComplete: async () => {
      setGenerating(false);
      if (typeof refreshProfile === 'function') await refreshProfile({ background: true });
      await load();
      await loadReadiness();
    },
    onError: async (message) => {
      setError(message);
      setGenerating(false);
      if (typeof refreshProfile === 'function') await refreshProfile({ background: true });
    },
  });

  useEffect(() => {
    load();
    loadReadiness();
  }, [load, loadReadiness]);

  useEffect(() => {
    if (generating || genesis.active) return;
    if (isProcessing) {
      setGenerating(true);
      genesis.resume();
    }
  }, [isProcessing, generating, genesis.active, genesis.resume]);

  const pares = trajetoria?.pares || plan?.survey_snapshot?.pares || [];
  const grouped = useMemo(() => {
    const map = Object.fromEntries(GROUPS.map((group) => [group.key, []]));
    for (const row of pares) {
      if (map[row.quadrante]) map[row.quadrante].push(row);
    }
    return map;
  }, [pares]);

  async function handleGenerate() {
    if (generating || genesis.active || isProcessing || !iaReady) return;
    if (plan) {
      const confirmed = window.confirm(
        'Atualizar a trajetória substitui as sugestões ainda não iniciadas. O que já está em Fazendo ou Feito permanece.',
      );
      if (!confirmed) return;
    }
    setGenerating(true);
    setError('');
    genesis.start(() => generateTdPlan({ force: true }));
  }

  async function toggle(item, onBoard) {
    setError('');
    try {
      await apiRequest(`/td/desafios/${item.id}/quadro`, {
        method: 'POST',
        body: JSON.stringify({ on_board: onBoard }),
      });
      await load();
    } catch (err) {
      setError(err.message || 'Não foi possível mudar o lugar da iniciativa.');
    }
  }

  const linked = selected
    ? (trajetoria?.items || []).find((item) => {
      const theme = fullName(item.theme);
      const domain = fullName(selected.domain_name);
      const dimension = fullName(selected.dimension_name);
      return theme && domain && theme.includes(domain) && (!dimension || theme.includes(dimension));
    })
    : null;

  return (
    <div className="mx-auto flex w-full max-w-[1180px] flex-col gap-5 px-4 py-6 text-[#0c1a13] md:px-8">
      <header className="flex flex-wrap items-start justify-between gap-4">
        <div className="max-w-3xl">
          <h1 className="font-display text-3xl tracking-tight">Plano da trajetória</h1>
          <p className="mt-1.5 text-sm leading-relaxed text-[#4b5a52]">
            A DeXter cruza o que se faz hoje com o que foi marcado como urgente. Daí saem as iniciativas, em ordem de importância: as 5 primeiras vão para o quadro, as outras ficam no backlog até a escolha.
          </p>
        </div>
        <div className="flex w-full max-w-sm flex-col gap-3 sm:w-auto">
          <TdReadinessChecklist readiness={readiness} loading={readinessLoading} />
          <button
            type="button"
            onClick={handleGenerate}
            disabled={generating || genesis.active || isProcessing || !iaReady}
            className="rounded-xl bg-[#15803d] px-5 py-3 text-sm font-semibold text-white disabled:opacity-50"
          >
            {generating || genesis.active || isProcessing
              ? 'A DeXter está montando a trajetória…'
              : plan
                ? 'Atualizar a trajetória com a DeXter'
                : 'Gerar a trajetória com a DeXter'}
          </button>
        </div>
      </header>

      {error && <p className="rounded-xl border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-800">{error}</p>}

      <section className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_340px]">
        <div className="rounded-2xl border border-[#e2e7e1] bg-white p-5">
          <div className="flex flex-wrap items-baseline justify-between gap-2">
            <h2 className="font-display text-lg font-bold">Urgência × prática atual</h2>
            <span className="text-xs text-[#5d6b63]">{pares.length} temas do diagnóstico · clique num tema</span>
          </div>
          {loading ? <p className="mt-4 text-sm text-[#5d6b63]">Carregando a matriz…</p> : (
            <div className="mt-4 grid gap-2 sm:grid-cols-2">
              {GROUPS.map((group) => (
                <div key={group.key} className="rounded-2xl border p-3" style={{ background: group.bg, borderColor: group.bd }}>
                  <div className="flex justify-between text-sm font-extrabold" style={{ color: group.fg }}>
                    <span>{group.name}</span>
                    <span>{grouped[group.key].length}</span>
                  </div>
                  <p className="mt-1 text-[12px] text-[#4b5a52]">{group.hint}</p>
                  <div className="mt-2 flex flex-wrap gap-1.5">
                    {grouped[group.key].map((row) => (
                      <button
                        key={`${row.dimension_name}-${row.domain_name}`}
                        type="button"
                        className="rounded-full border border-white bg-white px-2 py-1 text-[11.5px] font-semibold"
                        onClick={() => setSelected(row)}
                      >
                        {fullName(row.dimension_name)} · {fullName(row.domain_name)}
                      </button>
                    ))}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
        <aside className="rounded-2xl border border-[#e2e7e1] bg-white p-5">
          <p className="text-[11px] font-bold uppercase tracking-wide text-[#5d6b63]">Tema selecionado</p>
          {selected ? (
            <>
              <h3 className="mt-2 font-display text-lg font-bold">{fullName(selected.dimension_name)} · {fullName(selected.domain_name)}</h3>
              <p className="mt-2 text-sm">Hoje: {formatDecimal(selected.presente)}</p>
              <p className="text-sm">Urgência: {formatDecimal(selected.urgencia)}</p>
              {(selected.falas || []).length > 0 && (
                <>
                  <p className="mt-3 text-xs font-bold">O que foi dito</p>
                  {(selected.falas || []).map((fala) => (
                    <p key={fala} className="mt-1 rounded-lg bg-[#f0f7f2] px-3 py-2 text-sm">“{fala}”</p>
                  ))}
                </>
              )}
              <p className="mt-3 text-xs font-bold">Iniciativa ligada</p>
              <p className="text-sm">{linked?.title || 'Ainda sem iniciativa ligada.'}</p>
            </>
          ) : (
            <p className="mt-2 text-sm text-[#5d6b63]">Clique num tema da matriz.</p>
          )}
        </aside>
      </section>

      <section className="overflow-hidden rounded-2xl border border-[#e2e7e1] bg-white">
        <div className="p-4">
          <h2 className="font-display text-lg font-bold">Iniciativas do plano</h2>
          <p className="mt-1 text-sm text-[#4b5a52]">Ordem de importância da DeXter. A chave leva ao quadro ou devolve ao backlog; a posição não muda.</p>
          {trajetoria?.priority_rule && <p className="mt-2 text-[12.5px] text-[#33433a]">{trajetoria.priority_rule}</p>}
        </div>
        {(trajetoria?.items || []).map((item) => (
          <div key={item.id} className="grid gap-2 border-t border-[#eef1ed] px-4 py-3 md:grid-cols-[48px_minmax(0,1fr)_120px_160px]">
            <span className="font-display font-bold text-[#1d4ed8]">{item.priority_rank || '—'}</span>
            <div>
              {item.priority_reason && <p className="text-[12px] font-semibold text-[#92400e]">{item.priority_reason}</p>}
              <p className="text-sm font-bold">{item.title}</p>
              {item.block && <p className="text-[12px] text-[#0f5132]"><strong>Bloco de construção:</strong> {item.block}</p>}
              <p className="text-[12px] text-[#4b5a52]">{fullName(item.theme)}</p>
            </div>
            <span className="text-sm">{item.kr}</span>
            {item.selector ? (
              <button
                type="button"
                className="rounded-[10px] border border-[#cfe3d5] px-3 py-2 text-[12.5px] font-bold text-[#0f5132]"
                onClick={() => toggle(item, item.column !== 'fazer')}
              >
                {item.column === 'fazer' ? 'No quadro' : 'No backlog'}
              </button>
            ) : (
              <span className="text-sm font-bold">{item.state}</span>
            )}
          </div>
        ))}
      </section>

      <section className="rounded-2xl border border-[#e2e7e1] bg-white p-4">
        <button type="button" className="text-sm font-bold" onClick={() => setOpenSustain((value) => !value)}>Pontos a sustentar</button>
        {openSustain && (trajetoria?.pontos_a_sustentar || []).map((row) => (
          <p key={`${row.dimension_name}-${row.domain_name}`} className="mt-2 text-sm">{fullName(row.dimension_name)} · {fullName(row.domain_name)}</p>
        ))}
      </section>
      <section className="rounded-2xl border border-[#e2e7e1] bg-white p-4">
        <button type="button" className="text-sm font-bold" onClick={() => setOpenWatch((value) => !value)}>Sem urgência agora</button>
        {openWatch && (trajetoria?.sem_urgencia_agora || []).map((row) => (
          <p key={`${row.dimension_name}-${row.domain_name}`} className="mt-2 text-sm">{fullName(row.dimension_name)} · {fullName(row.domain_name)}</p>
        ))}
      </section>

      <GenesisProgressOverlay
        visible={genesis.visible || showPreview}
        progress={showPreview && !genesis.visible ? 66 : genesis.progress}
        phaseIndex={showPreview && !genesis.visible ? 2 : genesis.phaseIndex}
        findings={showPreview && !genesis.visible ? findingsFromSnapshot(plan?.survey_snapshot) : genesis.findings}
        onDismiss={showPreview && !genesis.visible ? () => setShowPreview(false) : genesis.dismiss}
      />
    </div>
  );
}
