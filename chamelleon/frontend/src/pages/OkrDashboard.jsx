import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import SectorReference, { referenciaDoKr } from '../components/SectorReference';
import {
  createOkrKeyResult,
  deleteOkrKeyResult,
  fetchOkrCatalog,
  fetchOkrDashboard,
  moveOkrActivities,
  updateOkrKeyResult,
  updateOkrPeriod,
  updateOkrKpi,
  updateOkrObjective,
} from '../services/okrApi';

const TIPOS = [
  { id: 'maturidade', label: 'Maturidade' },
  { id: 'entrega', label: 'Entrega' },
  { id: 'evidencia', label: 'Evidência' },
  { id: 'pulso', label: 'Pulso' },
  { id: 'manual', label: 'Manual' },
];

const FONTES = [
  { id: 'diagnostico', label: 'Diagnóstico' },
  { id: 'roadmap', label: 'Roadmap' },
  { id: 'inove4us', label: 'inove4us' },
  { id: 'kaizen', label: 'Kaizen' },
  { id: 'pulso', label: 'Pulso' },
  { id: 'manual', label: 'Manual' },
];

const STATUS_ATIVIDADE = {
  Backlog: 'Backlog',
  Em_Andamento: 'Em andamento',
  Concluida: 'Concluída',
  Bloqueada: 'Bloqueada',
};

const STATUS_COR = {
  'Fecha na próxima rodada': 'bg-slate-200 text-slate-600',
  'Não começou': 'bg-slate-200 text-slate-600',
  'No ritmo': 'bg-emerald-100 text-emerald-800',
  Atenção: 'bg-amber-100 text-amber-800',
  'Em risco': 'bg-red-100 text-red-800',
  'aguarda a rodada': 'bg-slate-100 text-slate-600',
};

function rotulo(lista, id) {
  return lista.find((item) => item.id === id)?.label || id || '—';
}

function numero(value, digits = 1) {
  if (value == null || value === '') return '—';
  const num = Number(value);
  if (!Number.isFinite(num)) return '—';
  return num.toLocaleString('pt-BR', { maximumFractionDigits: digits });
}

function limitesDaBarra(kr) {
  const fill = Number(kr?.bar?.fill_pct);
  const mark = Number(kr?.bar?.mark_pct);
  return {
    fill: Number.isFinite(fill) ? Math.max(0, Math.min(100, fill)) : 0,
    mark: Number.isFinite(mark) ? Math.max(0, Math.min(100, mark)) : 0,
  };
}

function Sparkline({ points, target }) {
  const values = (points || []).map((point) => Number(point.value)).filter(Number.isFinite);
  if (values.length < 2) {
    return (
      <p className="text-xs text-slate-500">
        A evolução aparece a partir da segunda atualização.
      </p>
    );
  }
  const width = 220;
  const height = 72;
  const all = target == null ? values : [...values, Number(target)];
  const min = Math.min(...all);
  const max = Math.max(...all);
  const span = max - min || 1;
  const coords = values.map((value, index) => {
    const x = (index / (values.length - 1)) * (width - 8) + 4;
    const y = height - 8 - ((value - min) / span) * (height - 16);
    return `${x},${y}`;
  });
  const targetY =
    target == null ? null : height - 8 - ((Number(target) - min) / span) * (height - 16);
  return (
    <svg viewBox={`0 0 ${width} ${height}`} className="h-20 w-full" role="img" aria-label="Evolução">
      {targetY != null && (
        <line
          x1="4"
          x2={width - 4}
          y1={targetY}
          y2={targetY}
          stroke="#94a3b8"
          strokeDasharray="4 3"
        />
      )}
      <polyline fill="none" stroke="#15803d" strokeWidth="2" points={coords.join(' ')} />
    </svg>
  );
}

function BarraStatus({ counts, total }) {
  const partes = [
    ['Concluida', 'bg-emerald-500'],
    ['Em_Andamento', 'bg-sky-500'],
    ['Backlog', 'bg-slate-300'],
    ['Bloqueada', 'bg-red-400'],
  ];
  if (!total) {
    return <div className="h-1.5 w-full rounded-full bg-slate-100" />;
  }
  return (
    <div className="flex h-1.5 w-full overflow-hidden rounded-full bg-slate-100">
      {partes.map(([chave, cor]) => {
        const n = counts?.[chave] || 0;
        if (!n) return null;
        return <div key={chave} className={cor} style={{ width: `${(n / total) * 100}%` }} />;
      })}
    </div>
  );
}

function Anel({ pct }) {
  const valor = Math.max(0, Math.min(100, Number(pct) || 0));
  const raio = 18;
  const circ = 2 * Math.PI * raio;
  return (
    <svg viewBox="0 0 48 48" className="h-12 w-12" aria-hidden="true">
      <circle cx="24" cy="24" r={raio} fill="none" stroke="#e2e8f0" strokeWidth="4" />
      <circle
        cx="24"
        cy="24"
        r={raio}
        fill="none"
        stroke="#15803d"
        strokeWidth="4"
        strokeDasharray={`${(valor / 100) * circ} ${circ}`}
        strokeLinecap="round"
        transform="rotate(-90 24 24)"
      />
      <text x="24" y="27" textAnchor="middle" fontSize="9" fill="#0f172a">
        {Math.round(valor)}
      </text>
    </svg>
  );
}

const vazioKr = {
  description: '',
  kr_type: 'entrega',
  measurement_source: 'roadmap',
  domain_key: 'ds',
  framework_block_id: '',
  start_value: '',
  current_value: '',
  target_value: '',
  metric_unit: '%',
  owner_name: '',
};

export default function OkrDashboard() {
  const [params, setParams] = useSearchParams();
  const prefillConsumido = useRef(false);
  const [data, setData] = useState(null);
  const [catalog, setCatalog] = useState(null);
  const [erro, setErro] = useState('');
  const [carregando, setCarregando] = useState(true);
  const [dimensao, setDimensao] = useState(null);
  const [krId, setKrId] = useState(null);
  const [modal, setModal] = useState(null);
  const [form, setForm] = useState(vazioKr);
  const [objetivoForm, setObjetivoForm] = useState(null);
  const [aviso409, setAviso409] = useState(null);
  const [matrizAberta, setMatrizAberta] = useState(false);
  const [celula, setCelula] = useState(null);
  const [salvando, setSalvando] = useState(false);

  const carregar = useCallback(async () => {
    setErro('');
    try {
      const [painel, catalogo] = await Promise.all([fetchOkrDashboard(), fetchOkrCatalog()]);
      setData(painel);
      setCatalog(catalogo);
      setDimensao((atual) => atual || painel.drivers?.[0]?.dimension_key || painel.drivers?.[0]?.id);
    } catch (err) {
      setErro(err.message || 'Não foi possível carregar os objetivos.');
    } finally {
      setCarregando(false);
    }
  }, []);

  useEffect(() => {
    carregar();
  }, [carregar]);

  const driver = useMemo(() => {
    const lista = data?.drivers || [];
    return (
      lista.find((item) => item.dimension_key === dimensao || item.id === dimensao) || lista[0] || null
    );
  }, [data, dimensao]);

  const krs = driver?.objectives?.[0]?.key_results || [];
  const kr = krs.find((item) => item.id === krId) || krs[0] || null;
  const objetivo = driver?.objectives?.[0] || null;

  const blocosDaCelula = useMemo(() => {
    const chave = form.dimension_key || driver?.dimension_key;
    if (!catalog || !form.domain_key || !chave) return [];
    const cell = (catalog.cells || []).find(
      (item) => item.dimension_key === chave && item.domain_key === form.domain_key,
    );
    return cell?.blocks || [];
  }, [catalog, form.domain_key, form.dimension_key, driver]);

  function abrirEdicao(item) {
    setModal('kr');
    setForm({
      dimension_key: driver?.dimension_key || '',
      description: item.description || '',
      kr_type: item.kr_type || 'manual',
      measurement_source: item.measurement_source || 'manual',
      domain_key: item.domain_key || item.domain?.key || '',
      framework_block_id: item.framework_block_id || item.block?.id || '',
      start_value: item.start_value ?? '',
      current_value: item.current_value ?? '',
      target_value: item.target_value ?? '',
      metric_unit: item.metric_unit || '',
      metric_key: item.metric_key || '',
      metric_key_original: item.metric_key || '',
      owner_name: item.owner_name || '',
    });
    setKrId(item.id);
  }

  useEffect(() => {
    if (!data || prefillConsumido.current) return;
    const dimension = params.get('dimension');
    const domain = params.get('domain');
    if (!dimension || !domain) return;
    prefillConsumido.current = true;
    abrirNovo({
      dimension_key: dimension,
      domain_key: domain,
      framework_block_id: params.get('block') || '',
      description: params.get('entrega') || '',
      kr_type: 'entrega',
      measurement_source: 'roadmap',
    });
    const next = new URLSearchParams(params);
    ['dimension', 'domain', 'block', 'entrega'].forEach((key) => next.delete(key));
    setParams(next, { replace: true });
  }, [data, params, setParams]);

  function abrirNovo(prefill) {
    const chave = prefill?.dimension_key || driver?.dimension_key || dimensao;
    if (chave) setDimensao(chave);
    setModal('novo');
    setMatrizAberta(false);
    setForm({
      ...vazioKr,
      dimension_key: chave,
      description: prefill?.description || '',
      domain_key: prefill?.domain_key || 'ds',
      framework_block_id: prefill?.framework_block_id || '',
      kr_type: prefill?.kr_type || 'entrega',
      measurement_source: prefill?.measurement_source || 'roadmap',
    });
  }

  async function salvarKr(event) {
    event.preventDefault();
    const chave = form.dimension_key || driver?.dimension_key;
    const alvo =
      (data?.drivers || []).find((item) => item.dimension_key === chave || item.id === chave) ||
      driver;
    const objetivoAlvo = alvo?.objectives?.[0];
    if (!objetivoAlvo) return;
    setSalvando(true);
    setErro('');
    const payload = {
      description: form.description,
      kr_type: form.kr_type,
      measurement_source: form.measurement_source || null,
      domain_key: form.domain_key || null,
      framework_block_id: form.framework_block_id || null,
      start_value: form.start_value === '' ? null : Number(form.start_value),
      current_value: form.current_value === '' ? 0 : Number(form.current_value),
      target_value: form.target_value === '' ? 0 : Number(form.target_value),
      metric_unit: form.metric_unit || '%',
      owner_name: form.owner_name,
    };
    if (form.metric_key_original) {
      payload.metric_key = form.metric_key || null;
    }
    try {
      if (modal === 'novo') {
        const criado = await createOkrKeyResult({ ...payload, objective_id: objetivoAlvo.id });
        setKrId(criado.key_result?.id || null);
      } else if (kr) {
        await updateOkrKeyResult(kr.id, payload);
      }
      setModal(null);
      await carregar();
    } catch (err) {
      setErro(err.message || 'Não foi possível salvar o resultado-chave.');
    } finally {
      setSalvando(false);
    }
  }

  async function excluirKr() {
    if (!kr) return;
    setErro('');
    try {
      await deleteOkrKeyResult(kr.id);
      setKrId(null);
      setAviso409(null);
      await carregar();
    } catch (err) {
      if (err.status === 409) {
        setAviso409({
          id: kr.id,
          atividades: err.details?.activities,
          mensagem: err.message,
        });
      } else {
        setErro(err.message || 'Não foi possível excluir.');
      }
    }
  }

  async function moverEExcluir(targetId) {
    if (!aviso409 || !targetId) return;
    setSalvando(true);
    try {
      await moveOkrActivities(aviso409.id, targetId);
      await deleteOkrKeyResult(aviso409.id);
      setAviso409(null);
      setKrId(null);
      await carregar();
    } catch (err) {
      setErro(err.message || 'Não foi possível mover as atividades.');
    } finally {
      setSalvando(false);
    }
  }

  async function salvarObjetivo(event) {
    event.preventDefault();
    if (!objetivoForm) return;
    setSalvando(true);
    try {
      await updateOkrObjective(objetivoForm.id, {
        description: objetivoForm.description,
        owner_name: objetivoForm.owner_name,
      });
      if (objetivoForm.period_start && objetivoForm.period_end) {
        await updateOkrPeriod({
          start: objetivoForm.period_start,
          end: objetivoForm.period_end,
        });
      }
      setObjetivoForm(null);
      await carregar();
    } catch (err) {
      setErro(err.message || 'Não foi possível salvar o objetivo.');
    } finally {
      setSalvando(false);
    }
  }

  async function salvarKpi(kpi, valor) {
    const numeroAtual = Number(valor);
    if (!Number.isFinite(numeroAtual)) return;
    try {
      await updateOkrKpi(kpi.id, { current_value: numeroAtual });
      await carregar();
    } catch (err) {
      setErro(err.message || 'Não foi possível atualizar o indicador.');
    }
  }

  if (carregando) {
    return <p className="p-6 text-sm text-slate-500">Carregando objetivos…</p>;
  }

  const used = data?.used || {};
  const summary = data?.summary || {};
  const cobertura = data?.coverage || {};
  const lacuna = cobertura.lacunas?.[0];
  const krsDoDriver = (driver?.objectives || []).flatMap((item) => item.key_results || []);
  const outrosKrs = (data?.drivers || [])
    .flatMap((item) => (item.objectives || []).flatMap((obj) => obj.key_results || []))
    .filter((item) => item.id !== aviso409?.id);

  return (
    <div className="mx-auto flex max-w-6xl flex-col gap-6 px-4 py-6">
      <header>
        <h1 className="text-2xl font-semibold text-slate-900">Objetivos e resultados-chave</h1>
        <p className="mt-1 max-w-3xl text-sm leading-relaxed text-slate-600">
          Um objetivo para cada dimensão do framework. Cada resultado-chave nasce de uma célula
          da matriz e é medido pela rodada de diagnóstico, pelo roadmap, pela sala de aula ou por
          um pulso com a equipe.
        </p>
        <p className="mt-3 inline-block rounded-lg bg-emerald-50 px-3 py-1.5 text-xs font-semibold text-emerald-900">
          Em uso: {used.drivers || 0} direcionadores · {used.objectives || 0} objetivos ·{' '}
          {used.key_results || 0} resultados-chave · {used.cells_covered || 0} de{' '}
          {used.cells_total || 45} células · {used.blocks_used || 0} de {used.blocks_total || 0}{' '}
          blocos
        </p>
        <p className="mt-2 text-xs text-slate-600">
          Sugestão inicial do framework. A escola pode editar tudo: nomes, objetivos, textos dos
          resultados-chave, metas, domínio, bloco, tipo e responsável.
        </p>
      </header>

      {erro && (
        <p className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-800">{erro}</p>
      )}

      {data?.period && (
        <p className="text-sm font-medium text-slate-700">
          Ritmo esperado hoje: {numero(data.period.expected_pct)}% (semana {data.period.week} de{' '}
          {data.period.weeks})
        </p>
      )}

      <section className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
        {[
          [
            'No ritmo',
            `${summary.on_pace || 0} de ${summary.measured || 0}`,
            `${summary.closing_next_round || 0} fecham na próxima rodada`,
          ],
          ['Progresso do período', summary.avg_progress == null ? '—' : `${numero(summary.avg_progress)}%`],
          ['Medidos sem digitação', String(summary.automatic || 0)],
          ['Atividades ligadas', `${summary.activities_linked || 0} de ${summary.activities_total || 0}`],
          ['Lacunas sem resultado', String(summary.lacunas || 0), ''],
        ].map(([titulo, valor, nota]) => (
          <article key={titulo} className="rounded-2xl border border-slate-200 bg-white p-4">
            <p className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">{titulo}</p>
            <p className="mt-1 text-lg font-semibold text-slate-900">{valor}</p>
            {nota ? <p className="mt-1 text-xs text-slate-500">{nota}</p> : null}
          </article>
        ))}
      </section>

      <section className="grid gap-3 md:grid-cols-5">
        {(data?.drivers || []).map((item) => {
          const ativo = driver?.id === item.id;
          return (
            <button
              key={item.id}
              type="button"
              onClick={() => {
                setDimensao(item.dimension_key || item.id);
                setKrId(null);
              }}
              className={`rounded-2xl border p-3 text-left ${
                ativo ? 'border-emerald-600 bg-emerald-50' : 'border-slate-200 bg-white'
              }`}
            >
              <div className="flex items-start justify-between gap-2">
                <div>
                  <p className="text-xs font-bold text-slate-500">{item.dimension_key || 'Objetivo'}</p>
                  <p className="text-sm font-semibold text-slate-900">{item.name}</p>
                </div>
                <Anel pct={item.progress_pct} />
              </div>
              {item.is_sector_dimension && (
                <span className="mt-2 inline-block rounded-full bg-emerald-700 px-2 py-0.5 text-[10px] font-semibold text-white">
                  Dimensão do setor
                </span>
              )}
              <p className="mt-2 text-xs text-slate-600">
                {item.presente == null ? 'aguarda a primeira rodada' : `${numero(item.presente)} → ${numero(item.meta)}`}
              </p>
              <p className="text-[11px] text-slate-500">
                {item.krs_at_risk || 0} em risco · {item.krs_attention || 0} em atenção
              </p>
            </button>
          );
        })}
      </section>

      {driver && (
        <section className="grid gap-4 lg:grid-cols-[minmax(0,1.4fr)_minmax(280px,0.8fr)]">
          <div className="rounded-2xl border border-slate-200 bg-white p-5">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <h2 className="text-lg font-semibold text-slate-900">{driver.name}</h2>
                <p className="mt-1 text-sm text-slate-600">{objetivo?.description}</p>
                {driver.long_description && (
                  <p className="mt-2 text-sm text-slate-500">{driver.long_description}</p>
                )}
                <p className="mt-2 text-xs text-slate-500">
                  Responsável: {objetivo?.owner_name || 'não definido'}
                </p>
              </div>
              <button
                type="button"
                className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs font-semibold"
                onClick={() =>
                  setObjetivoForm({
                    id: objetivo.id,
                    description: objetivo.description,
                    owner_name: objetivo.owner_name || '',
                    period_start: data?.period?.start || '',
                    period_end: data?.period?.end || '',
                  })
                }
              >
                Editar objetivo
              </button>
            </div>
            <p className="mt-3 text-[11px] text-slate-500">
              Tipos: Maturidade (nota da rodada) · Entrega (roadmap) · Evidência (sala de aula) ·
              Pulso (pesquisa com a equipe) · Manual
            </p>
            <ul className="mt-4 flex flex-col gap-2">
              {krsDoDriver.map((item) => {
                const ativo = kr?.id === item.id;
                return (
                  <li key={item.id}>
                    <button
                      type="button"
                      onClick={() => setKrId(item.id)}
                      className={`w-full rounded-xl border p-3 text-left ${
                        ativo ? 'border-emerald-600' : 'border-slate-200'
                      }`}
                    >
                      <div className="flex flex-wrap items-center gap-2 text-xs">
                        <span className="font-bold text-slate-700">{item.code}</span>
                        <span className="rounded bg-slate-100 px-1.5 py-0.5">{rotulo(TIPOS, item.kr_type)}</span>
                        {item.domain && (
                          <span className="text-slate-500">
                            {item.domain.name}
                            {item.domain.vector ? ` · ${item.domain.vector}` : ''}
                          </span>
                        )}
                        {item.status && (
                          <span className={`rounded px-1.5 py-0.5 ${STATUS_COR[item.status] || 'bg-slate-100'}`}>
                            {item.status}
                          </span>
                        )}
                      </div>
                      <p className="mt-1 text-sm font-medium text-slate-900">{item.description}</p>
                      <p className="mt-1 text-xs text-slate-500">
                        {item.block?.name || 'Sem bloco'}
                        {item.owner_name ? ` · ${item.owner_name}` : ''}
                        {` · ${item.challenges?.length || 0} desafios`}
                      </p>
                      <p className="mt-1 text-xs text-slate-700">
                        {numero(item.current_value)} / {numero(item.target_value)} {item.metric_unit}
                      </p>
                      <div className="relative mt-1 h-1.5 rounded-full bg-slate-100">
                        <div
                          className="h-1.5 rounded-full bg-emerald-600"
                          style={{ width: `${limitesDaBarra(item).fill}%` }}
                        />
                        <div
                          className="absolute top-[-3px] h-3 w-px bg-slate-700"
                          style={{ left: `${limitesDaBarra(item).mark}%` }}
                        />
                      </div>
                      <p className="mt-1 text-[11px] text-slate-500">
                        {item.activities?.total || 0} atividades
                      </p>
                      <BarraStatus counts={item.activities?.counts} total={item.activities?.total} />
                      {item.automatic_soon && (
                        <p className="mt-1 text-[11px] text-amber-700">Medição automática em breve</p>
                      )}
                    </button>
                  </li>
                );
              })}
            </ul>
            <button
              type="button"
              className="mt-4 rounded-lg bg-emerald-700 px-3 py-2 text-xs font-semibold text-white"
              onClick={() => {
                setMatrizAberta(true);
                setCelula(null);
              }}
            >
              Adicionar KR a partir da matriz
            </button>
          </div>

          <aside className="rounded-2xl border border-slate-200 bg-white p-5">
            {kr ? (
              <>
                <div className="flex items-center justify-between gap-2">
                  <p className="text-[11px] font-bold uppercase tracking-wide text-slate-500">
                    Por que este resultado existe
                  </p>
                  <div className="flex gap-2">
                    <button type="button" className="text-xs font-semibold text-emerald-800" onClick={() => abrirEdicao(kr)}>
                      Editar KR
                    </button>
                    <button type="button" className="text-xs font-semibold text-red-700" onClick={excluirKr}>
                      Excluir
                    </button>
                  </div>
                </div>
                <p className="mt-2 text-sm font-semibold text-slate-900">{kr.description}</p>
                {kr.cell ? (
                  <p className="mt-2 text-xs leading-relaxed text-slate-600">
                    Célula {driver.dimension_key} × {kr.domain?.name || kr.domain_key}. Vetor{' '}
                    {kr.domain?.vector || '—'}. Presente {numero(kr.cell.pres)}
                    {driver.meta != null ? ` · Meta da dimensão ${numero(driver.meta)}` : ''}. Urgência{' '}
                    {kr.cell.urgency_label || numero(kr.cell.urgency)}.
                  </p>
                ) : (
                  <p className="mt-2 text-xs text-slate-600">
                    {kr.kr_type === 'maturidade'
                      ? data?.awaits_round
                        ? 'Aguarda a primeira rodada de diagnóstico.'
                        : `Nota da dimensão na última rodada: ${numero(kr.current_value)}.${
                            driver.meta != null ? ` Meta da dimensão: ${numero(driver.meta)}.` : ''
                          }`
                      : 'Este resultado ainda não está ligado a uma célula do diagnóstico.'}
                  </p>
                )}
                <div className="mt-3">
                  <SectorReference sector={referenciaDoKr(data, driver, kr)} />
                </div>
                {kr.block && (
                  <p className="mt-2 text-xs text-slate-600">
                    Bloco {kr.block.name}
                    {kr.block.first_deliverable ? ` · entrega: ${kr.block.first_deliverable}` : ''}
                  </p>
                )}
                <div className="mt-3">
                  <Sparkline points={kr.checkins} target={kr.target_value} />
                </div>
                <p className="mt-3 text-[11px] font-bold uppercase text-slate-500">Desafios que movem este resultado</p>
                {(kr.challenges || []).length === 0 ? (
                  <p className="text-xs text-slate-500">Nenhum desafio ligado.</p>
                ) : (
                  <ul className="mt-1 text-xs text-slate-700">
                    {kr.challenges.map((item) => (
                      <li key={item.id}>
                        {item.title} · {item.origin} · {item.stage}
                      </li>
                    ))}
                  </ul>
                )}
                <p className="mt-3 text-[11px] font-bold uppercase text-slate-500">Atividades das sprints</p>
                <BarraStatus counts={kr.activities?.counts} total={kr.activities?.total} />
                <ul className="mt-1 text-xs text-slate-700">
                  {(kr.activities?.items || []).map((item) => (
                    <li key={item.id}>
                      {item.title} · {item.sprint} · {STATUS_ATIVIDADE[item.status] || item.status}
                    </li>
                  ))}
                  {(kr.activities?.total || 0) === 0 && <li>Nenhuma atividade ligada.</li>}
                </ul>
              </>
            ) : (
              <p className="text-sm text-slate-500">Escolha um resultado-chave.</p>
            )}
            {aviso409 && (
              <div className="mt-4 rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs text-amber-950">
                <p>{aviso409.mensagem}</p>
                <label className="mt-2 block">
                  Mover as atividades para
                  <select
                    className="mt-1 w-full rounded border border-slate-300 bg-white p-1"
                    id="mover-kr"
                    defaultValue=""
                  >
                    <option value="">Escolha</option>
                    {outrosKrs.map((item) => (
                      <option key={item.id} value={item.id}>
                        {item.code} · {item.description}
                      </option>
                    ))}
                  </select>
                </label>
                <button
                  type="button"
                  className="mt-2 rounded bg-amber-800 px-2 py-1 text-white"
                  disabled={salvando}
                  onClick={() => moverEExcluir(document.getElementById('mover-kr')?.value)}
                >
                  Mover e excluir
                </button>
              </div>
            )}
          </aside>
        </section>
      )}

      {driver && (
        <section className="rounded-2xl border border-slate-200 bg-white p-5">
          <h2 className="text-sm font-semibold text-slate-900">Da dimensão à atividade · {driver.name}</h2>
          <ul className="mt-3 flex flex-col gap-2">
            {krsDoDriver.map((item) => {
              const cellKey = `${driver.dimension_key}|${item.domain_key || item.domain?.key || ''}`;
              const cell = (cobertura.cells || []).find(
                (row) => `${row.dimension_key}|${row.domain_key}` === cellKey,
              );
              return (
                <li key={item.id} className="grid gap-2 text-xs text-slate-700 md:grid-cols-4">
                  <span>
                    {item.domain?.name || 'Dimensão inteira'}
                    {driver.meta != null ? ` · Meta da dimensão ${numero(driver.meta)}` : ''}
                  </span>
                  <span title={(cell?.other_block_names || []).join(', ')}>
                    {item.block?.name || '—'}
                    {cell?.other_block_count
                      ? ` (+ ${cell.other_block_count} outros blocos)`
                      : ''}
                  </span>
                  <span>
                    {item.code} · {item.status || 'sem medição'}
                  </span>
                  <span>
                    {item.challenges?.length || 0} desafios · {item.activities?.total || 0} atividades
                    <BarraStatus counts={item.activities?.counts} total={item.activities?.total} />
                  </span>
                </li>
              );
            })}
          </ul>
        </section>
      )}

      <section className="rounded-2xl border border-slate-200 bg-white p-5">
        <h2 className="text-sm font-semibold text-slate-900">Onde os resultados tocam o framework</h2>
        <div className="mt-3 overflow-x-auto">
          <table className="w-full border-separate border-spacing-1 text-[11px]">
            <thead>
              <tr>
                <th />
                {(cobertura.domains || []).map((domain) => (
                  <th key={domain.key} className="px-1 font-medium text-slate-500">
                    {domain.key}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {(cobertura.dimensions || []).map((dimension) => (
                <tr key={dimension.key}>
                  <th className="pr-2 text-left font-semibold text-slate-700">{dimension.key}</th>
                  {(cobertura.domains || []).map((domain) => {
                    const cell = (cobertura.cells || []).find(
                      (row) => row.dimension_key === dimension.key && row.domain_key === domain.key,
                    );
                    const tem = (cell?.kr_ids || []).length > 0;
                    const lacunaCelula = cell?.is_gap;
                    return (
                      <td
                        key={domain.key}
                        title={lacunaCelula ? `Lacuna · prioridade ${numero(cell.priority)}` : tem ? 'Tem resultado-chave' : ''}
                        className={`h-6 rounded ${
                          tem
                            ? 'bg-emerald-500'
                            : lacunaCelula
                              ? 'border border-dashed border-orange-500 bg-orange-50'
                              : 'bg-slate-100'
                        }`}
                      />
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {lacuna && (
          <div className="mt-4 rounded-xl bg-slate-50 p-4 text-sm text-slate-700">
            <p className="font-semibold">Agente Estratégico</p>
            <p className="mt-1">
              {lacuna.dimension_key} × {lacuna.domain_key} é a primeira lacuna (prioridade{' '}
              {numero(lacuna.priority)}, presente {numero(lacuna.pres)}, urgência{' '}
              {lacuna.urgency_label || numero(lacuna.urgency)}).
              {lacuna.block
                ? ` Sugestão: o bloco ${lacuna.block.name}${
                    lacuna.block.first_deliverable ? `, entrega “${lacuna.block.first_deliverable}”` : ''
                  }.`
                : ' Esta célula ainda não tem bloco no framework.'}
            </p>
            <button
              type="button"
              className="mt-3 rounded-lg bg-emerald-700 px-3 py-1.5 text-xs font-semibold text-white"
              onClick={() => {
                setDimensao(lacuna.dimension_key);
                abrirNovo({
                  dimension_key: lacuna.dimension_key,
                  description: lacuna.block?.first_deliverable || '',
                  domain_key: lacuna.domain_key,
                  framework_block_id: lacuna.block?.id || '',
                });
              }}
            >
              Adicionar ao objetivo {lacuna.dimension_key}
            </button>
          </div>
        )}
      </section>

      <section className="rounded-2xl border border-slate-200 bg-white p-5">
        <h2 className="text-sm font-semibold text-slate-900">Indicadores de acompanhamento</h2>
        <ul className="mt-3 grid gap-3 md:grid-cols-2">
          {(data?.drivers || []).flatMap((item) =>
            (item.kpis || []).map((kpi) => (
              <li key={kpi.id} className="rounded-xl border border-slate-200 p-3">
                <p className="text-[11px] font-semibold text-slate-500">{item.name}</p>
                <p className="text-sm font-medium text-slate-900">{kpi.name}</p>
                <Sparkline points={kpi.checkins} target={kpi.target_value || null} />
                <label className="mt-1 block text-xs text-slate-600">
                  Valor ({kpi.metric_unit || '—'})
                  <input
                    className="mt-1 w-full rounded border border-slate-300 px-2 py-1"
                    defaultValue={kpi.current_value ?? 0}
                    key={`${kpi.id}-${kpi.current_value}`}
                    onBlur={(event) => salvarKpi(kpi, event.target.value)}
                  />
                </label>
              </li>
            )),
          )}
        </ul>
      </section>

      {matrizAberta && (
        <div className="fixed inset-0 z-40 flex items-center justify-center bg-slate-900/40 p-4">
          <div className="max-h-[80vh] w-full max-w-3xl overflow-auto rounded-2xl bg-white p-5">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-semibold">Escolha a célula e o bloco</h3>
              <button type="button" onClick={() => setMatrizAberta(false)}>
                Fechar
              </button>
            </div>
            <div className="mt-3 grid grid-cols-3 gap-2 md:grid-cols-5">
              {(cobertura.cells || [])
                .filter((cell) => !driver?.dimension_key || cell.dimension_key === driver.dimension_key)
                .map((cell) => (
                  <button
                    key={`${cell.dimension_key}-${cell.domain_key}`}
                    type="button"
                    className={`rounded border px-2 py-2 text-xs ${
                      celula?.domain_key === cell.domain_key ? 'border-emerald-700 bg-emerald-50' : 'border-slate-200'
                    }`}
                    onClick={() => setCelula(cell)}
                  >
                    {cell.dimension_key} × {cell.domain_key}
                  </button>
                ))}
            </div>
            {celula && (
              <ul className="mt-4 flex flex-col gap-2">
                {((catalog?.cells || []).find(
                  (item) =>
                    item.dimension_key === celula.dimension_key && item.domain_key === celula.domain_key,
                )?.blocks || []
                ).map((block) => (
                  <li key={block.id}>
                    <button
                      type="button"
                      className="w-full rounded-lg border border-slate-200 px-3 py-2 text-left text-sm"
                      onClick={() =>
                        abrirNovo({
                          description: block.deliverables?.[0] || block.name,
                          domain_key: celula.domain_key,
                          framework_block_id: block.id,
                        })
                      }
                    >
                      {block.name}
                      {block.deliverables?.[0] ? ` · ${block.deliverables[0]}` : ''}
                    </button>
                  </li>
                ))}
                {(catalog?.cells || []).find(
                  (item) =>
                    item.dimension_key === celula.dimension_key && item.domain_key === celula.domain_key,
                )?.blocks?.length === 0 && (
                  <li className="text-xs text-slate-500">Nenhum bloco nesta célula.</li>
                )}
              </ul>
            )}
          </div>
        </div>
      )}

      {modal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4">
          <form onSubmit={salvarKr} className="w-full max-w-lg rounded-2xl bg-white p-5">
            <h3 className="text-sm font-semibold">
              {modal === 'novo' ? 'Novo resultado-chave' : 'Editar resultado-chave'}
            </h3>
            {form.metric_key ? (
              <label className="mt-3 flex items-center gap-2 text-xs text-slate-600">
                <input
                  type="checkbox"
                  checked={false}
                  onChange={() =>
                    setForm({ ...form, metric_key: '', measurement_source: 'manual' })
                  }
                />
                Medir na mão e desligar a leitura automática
              </label>
            ) : null}
            <label className="mt-3 block text-xs">
              Descrição
              <textarea
                required
                className="mt-1 w-full rounded border border-slate-300 p-2 text-sm"
                value={form.description}
                onChange={(event) => setForm({ ...form, description: event.target.value })}
              />
            </label>
            <div className="mt-2 grid grid-cols-2 gap-2 text-xs">
              <label>
                Tipo
                <select
                  className="mt-1 w-full rounded border border-slate-300 p-2"
                  value={form.kr_type}
                  onChange={(event) => setForm({ ...form, kr_type: event.target.value })}
                >
                  {TIPOS.map((item) => (
                    <option key={item.id} value={item.id}>
                      {item.label}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                Fonte
                <select
                  className="mt-1 w-full rounded border border-slate-300 p-2"
                  value={form.measurement_source}
                  onChange={(event) => setForm({ ...form, measurement_source: event.target.value })}
                >
                  {FONTES.map((item) => (
                    <option key={item.id} value={item.id}>
                      {item.label}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                Domínio
                <select
                  className="mt-1 w-full rounded border border-slate-300 p-2"
                  value={form.domain_key}
                  onChange={(event) =>
                    setForm({ ...form, domain_key: event.target.value, framework_block_id: '' })
                  }
                >
                  <option value="">Dimensão inteira</option>
                  {(catalog?.domains || []).map((domain) => (
                    <option key={domain.key} value={domain.key}>
                      {domain.name}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                Bloco
                <select
                  className="mt-1 w-full rounded border border-slate-300 p-2"
                  value={form.framework_block_id}
                  onChange={(event) => setForm({ ...form, framework_block_id: event.target.value })}
                >
                  <option value="">Nenhum</option>
                  {blocosDaCelula.map((block) => (
                    <option key={block.id} value={block.id}>
                      {block.name}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                Valor inicial
                <input
                  className="mt-1 w-full rounded border border-slate-300 p-2"
                  value={form.start_value}
                  onChange={(event) => setForm({ ...form, start_value: event.target.value })}
                />
              </label>
              <label>
                Valor atual
                <input
                  className="mt-1 w-full rounded border border-slate-300 p-2"
                  value={form.current_value}
                  onChange={(event) => setForm({ ...form, current_value: event.target.value })}
                />
              </label>
              <label>
                Meta
                <input
                  className="mt-1 w-full rounded border border-slate-300 p-2"
                  value={form.target_value}
                  onChange={(event) => setForm({ ...form, target_value: event.target.value })}
                />
              </label>
              <label>
                Unidade
                <input
                  className="mt-1 w-full rounded border border-slate-300 p-2"
                  value={form.metric_unit}
                  onChange={(event) => setForm({ ...form, metric_unit: event.target.value })}
                />
              </label>
            </div>
            <label className="mt-2 block text-xs">
              Responsável
              <input
                className="mt-1 w-full rounded border border-slate-300 p-2"
                value={form.owner_name}
                onChange={(event) => setForm({ ...form, owner_name: event.target.value })}
              />
            </label>
            <div className="mt-4 flex justify-end gap-2">
              <button type="button" onClick={() => setModal(null)}>
                Cancelar
              </button>
              <button
                type="submit"
                disabled={salvando}
                className="rounded-lg bg-emerald-700 px-3 py-1.5 text-xs font-semibold text-white"
              >
                Salvar
              </button>
            </div>
          </form>
        </div>
      )}

      {objetivoForm && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4">
          <form onSubmit={salvarObjetivo} className="w-full max-w-lg rounded-2xl bg-white p-5">
            <h3 className="text-sm font-semibold">Editar objetivo</h3>
            <label className="mt-3 block text-xs">
              Texto
              <textarea
                required
                className="mt-1 w-full rounded border border-slate-300 p-2 text-sm"
                value={objetivoForm.description}
                onChange={(event) =>
                  setObjetivoForm({ ...objetivoForm, description: event.target.value })
                }
              />
            </label>
            <label className="mt-2 block text-xs">
              Responsável
              <input
                className="mt-1 w-full rounded border border-slate-300 p-2"
                value={objetivoForm.owner_name}
                onChange={(event) =>
                  setObjetivoForm({ ...objetivoForm, owner_name: event.target.value })
                }
              />
            </label>
            <p className="mt-4 text-xs font-semibold text-slate-800">Período dos resultados</p>
            <div className="mt-2 grid grid-cols-2 gap-2 text-xs">
              <label>
                Início
                <input
                  type="date"
                  required
                  className="mt-1 w-full rounded border border-slate-300 p-2"
                  value={objetivoForm.period_start || ''}
                  onChange={(event) =>
                    setObjetivoForm({ ...objetivoForm, period_start: event.target.value })
                  }
                />
              </label>
              <label>
                Fim
                <input
                  type="date"
                  required
                  className="mt-1 w-full rounded border border-slate-300 p-2"
                  value={objetivoForm.period_end || ''}
                  onChange={(event) =>
                    setObjetivoForm({ ...objetivoForm, period_end: event.target.value })
                  }
                />
              </label>
            </div>
            <div className="mt-4 flex justify-end gap-2">
              <button type="button" onClick={() => setObjetivoForm(null)}>
                Cancelar
              </button>
              <button type="submit" className="rounded-lg bg-emerald-700 px-3 py-1.5 text-xs font-semibold text-white">
                Salvar
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
}
