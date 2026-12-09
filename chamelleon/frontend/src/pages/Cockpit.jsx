import { useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  CategoryScale,
  Chart as ChartJS,
  LinearScale,
  LineElement,
  PointElement,
  Tooltip,
} from 'chart.js';
import { Line } from 'react-chartjs-2';
import { frameworkCaveat } from '../components/CompanyScoreTrend';
import { getCockpit } from '../services/api';

ChartJS.register(CategoryScale, LinearScale, PointElement, LineElement, Tooltip);

const ORIGIN = {
  Roadmap: { background: '#dbeafe', color: '#1d4ed8' },
  Gemba: { background: '#fef3c7', color: '#b45309' },
  Estratégia: { background: '#ccfbf1', color: '#0f766e' },
};

const STAGE_DOT = {
  'Em execução': '#15803d',
  Planejado: '#1d4ed8',
  'Em estruturação': '#d97706',
};

const KAIZEN_STAGES = [
  { key: 'Alerta', label: 'alertas', color: '#dc2626' },
  { key: 'Contencao', label: 'em contenção', color: '#d97706' },
  { key: 'Cinco_Porques', label: 'em 5 Porquês', color: '#1d4ed8' },
  { key: 'Padronizacao', label: 'em padronização', color: '#6d28d9' },
];

function gapPhrase(gap) {
  if (gap == null || Number.isNaN(Number(gap))) return 'gap —';
  const value = Number(gap);
  if (value <= 0) return `acima da ambição em ${formatScore(Math.abs(value))}`;
  return `gap ${formatScore(value)}`;
}

function formatScore(value) {
  if (value == null || Number.isNaN(Number(value))) return '—';
  return Number(value).toLocaleString('pt-BR', {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
}

function formatPlain(value) {
  if (value == null || Number.isNaN(Number(value))) return '—';
  return Number(value).toLocaleString('pt-BR', { maximumFractionDigits: 2 });
}

function monthYear(iso) {
  if (!iso) return '';
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return '';
  const month = date
    .toLocaleDateString('pt-BR', { month: 'short', timeZone: 'UTC' })
    .replace('.', '');
  const year = date.toLocaleDateString('pt-BR', { year: 'numeric', timeZone: 'UTC' });
  return `${month}/${year}`.toLowerCase();
}

function OriginPill({ origin }) {
  const tone = ORIGIN[origin] || ORIGIN.Roadmap;
  return (
    <span
      className="inline-flex rounded-full px-2 py-0.5 text-[11px] font-bold"
      style={{ background: tone.background, color: tone.color }}
    >
      {origin}
    </span>
  );
}

function MaturityCard({ maturity }) {
  const history = maturity?.history || [];
  const caveat = frameworkCaveat(history);
  const delta = maturity?.delta_first;
  const labels = history.map((point) => monthYear(point.created_at));
  const data = {
    labels,
    datasets: [
      {
        data: history.map((point) => point.score_global),
        borderColor: '#15803d',
        backgroundColor: '#15803d',
        pointRadius: 5,
        pointHoverRadius: 6,
        tension: 0.25,
        borderWidth: 2.5,
      },
    ],
  };
  const options = {
    responsive: true,
    maintainAspectRatio: false,
    plugins: {
      legend: { display: false },
      tooltip: {
        callbacks: {
          title: () => '',
          label(ctx) {
            const point = history[ctx.dataIndex] || {};
            const when = monthYear(point.created_at);
            const score = formatScore(point.score_global);
            const framework = point.framework_name || 'framework';
            return `${when}: ${score} · ${framework}`;
          },
        },
      },
    },
    scales: {
      y: { min: 0, max: 5, ticks: { stepSize: 2.5 } },
      x: { grid: { display: false } },
    },
  };

  return (
    <section className="flex flex-col gap-4 rounded-2xl border border-[#e3e7e2] bg-white p-6">
      <p className="text-[11px] font-bold uppercase tracking-wider text-slate-500">
        Maturidade digital · rodada {history.length} ({monthYear(maturity.created_at)})
      </p>
      <div className="flex flex-wrap items-end gap-4">
        <span className="font-display text-6xl font-bold leading-none tracking-tight text-slate-900">
          {formatScore(maturity.score_global)}
        </span>
        <div className="flex flex-col gap-1 pb-1">
          {delta != null && (
            <span className={`text-sm font-bold ${delta >= 0 ? 'text-[#15803d]' : 'text-[#d97706]'}`}>
              {delta >= 0 ? '▲' : '▼'} {delta >= 0 ? '+' : ''}
              {formatScore(delta)} desde a 1ª rodada
            </span>
          )}
          <span className="text-sm text-slate-600">
            Nível {maturity.maturity_level_name || '—'} · ambição {formatScore(maturity.pgen_fut)} ·{' '}
            {gapPhrase(maturity.pgen_gap)}
          </span>
        </div>
      </div>
      <div className="h-40">
        <Line data={data} options={options} />
      </div>
      {caveat && (
        <p className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs leading-relaxed text-amber-900">
          {caveat}
        </p>
      )}
    </section>
  );
}

function DecisionsCard({ decisions }) {
  return (
    <section className="flex flex-col gap-3 rounded-2xl border border-[#e3e7e2] bg-white p-6">
      <div className="flex items-baseline justify-between">
        <p className="text-[11px] font-bold uppercase tracking-wider text-slate-900">
          Precisa de você agora
        </p>
        <span className="text-xs text-slate-600">
          {decisions.length} {decisions.length === 1 ? 'decisão' : 'decisões'}
        </span>
      </div>
      {decisions.length === 0 ? (
        <p className="rounded-xl border border-emerald-200 bg-emerald-50 px-3 py-3 text-sm font-semibold text-emerald-800">
          Nada pendente agora.
        </p>
      ) : (
        <ul>
          {decisions.map((item) => (
            <li
              key={`${item.type}-${item.title}`}
              className="flex items-center justify-between gap-3 border-t border-[#eef1ed] py-3"
            >
              <div className="min-w-0">
                <div className="flex flex-wrap items-center gap-2">
                  <OriginPill origin={item.origin} />
                  <span className="text-xs text-slate-600">{item.why}</span>
                </div>
                <p className="mt-1 text-sm font-semibold text-slate-900">{item.title}</p>
              </div>
              <Link
                to={item.href}
                className="shrink-0 rounded-lg border border-emerald-200 bg-white px-3 py-1.5 text-xs font-bold text-emerald-800 hover:bg-emerald-50"
              >
                {item.action_label}
              </Link>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

function ChallengesCard({ challenges, counts }) {
  const [tab, setTab] = useState('Todos');
  const tabs = [
    { id: 'Todos', label: `Todos · ${counts.total || 0}` },
    { id: 'Roadmap', label: `Roadmap · ${counts.Roadmap || 0}` },
    { id: 'Gemba', label: `Gemba · ${counts.Gemba || 0}` },
  ];
  const visible = tab === 'Todos' ? challenges : challenges.filter((row) => row.origin === tab);

  return (
    <section className="flex flex-col gap-4 rounded-2xl border border-[#e3e7e2] bg-white p-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <p className="text-[11px] font-bold uppercase tracking-wider text-slate-900">
            Desafios em andamento
          </p>
          <p className="mt-1 text-sm text-slate-600">
            O que está em curso, de onde quer que tenha vindo.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          {tabs.map((item) => (
            <button
              key={item.id}
              type="button"
              onClick={() => setTab(item.id)}
              className={`rounded-full border px-3 py-1.5 text-xs font-semibold ${
                tab === item.id
                  ? 'border-slate-900 bg-slate-900 text-white'
                  : 'border-[#d9dfd8] bg-white text-slate-700'
              }`}
            >
              {item.label}
            </button>
          ))}
        </div>
      </div>
      {visible.length === 0 ? (
        <p className="text-sm text-slate-500">Nenhum desafio em andamento.</p>
      ) : (
        <div className="overflow-x-auto">
          <table className="min-w-[760px] w-full text-left">
            <thead>
              <tr className="border-b border-[#e3e7e2] text-[11px] font-bold uppercase tracking-wider text-slate-500">
                <th className="py-2 pr-3 font-bold">Desafio</th>
                <th className="py-2 pr-3 font-bold">Origem</th>
                <th className="py-2 pr-3 font-bold">Domínio</th>
                <th className="py-2 pr-3 font-bold">Etapa</th>
                <th className="py-2 pr-3 font-bold">Andamento</th>
                <th className="py-2 font-bold">Move o KR</th>
              </tr>
            </thead>
            <tbody>
              {visible.map((row) => {
                const total = row.activities_total || 0;
                const pct = total ? Math.round((row.activities_done / total) * 100) : 0;
                return (
                  <tr key={`${row.origin}-${row.title}`} className="border-b border-[#f1f3f0]">
                    <td className="py-3 pr-3 text-sm font-semibold text-slate-900">{row.title}</td>
                    <td className="py-3 pr-3">
                      <OriginPill origin={row.origin} />
                    </td>
                    <td className="py-3 pr-3 text-sm text-slate-700">{row.domain}</td>
                    <td className="py-3 pr-3 text-xs text-slate-700">
                      <span className="inline-flex items-center gap-1.5">
                        <span
                          className="h-2 w-2 rounded-full"
                          style={{ background: STAGE_DOT[row.stage] || '#94a3b8' }}
                        />
                        {row.stage}
                      </span>
                    </td>
                    <td className="py-3 pr-3">
                      <span className="flex items-center gap-2">
                        <span className="h-1.5 flex-1 overflow-hidden rounded-full bg-[#eef1ed]">
                          <span
                            className="block h-full rounded-full bg-[#15803d]"
                            style={{ width: `${pct}%` }}
                          />
                        </span>
                        <span className="w-10 text-xs text-slate-600">
                          {row.activities_done}/{row.activities_total}
                        </span>
                      </span>
                    </td>
                    <td className="py-3 text-xs text-slate-700">{row.kr || '—'}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
      <Link to="/td/kanban" className="self-start text-sm font-semibold text-[#15803d] hover:text-[#166534]">
        Ver todos no Kanban →
      </Link>
    </section>
  );
}

function GapCard({ domains }) {
  const uncovered = domains.filter((row) => row.uncovered).map((row) => row.domain);
  return (
    <section className="flex flex-col gap-3 rounded-2xl border border-[#e3e7e2] bg-white p-6">
      <div>
        <p className="text-[11px] font-bold uppercase tracking-wider text-slate-900">Cobertura do gap</p>
        <p className="mt-1 text-sm text-slate-600">
          Onde falta maturidade, e quantos desafios estão atacando cada lacuna.
        </p>
      </div>
      {domains.map((row) => {
        const gap = Number(row.gap);
        const above = row.gap != null && gap <= 0;
        const width = row.gap == null || gap <= 0 ? 0 : Math.min(100, (gap / 2.5) * 100);
        const sources = (row.sources || []).filter(Boolean);
        const tooltip = sources.length
          ? `Diagnóstico: ${sources.join(', ')}`
          : 'Sem dado no diagnóstico';
        return (
          <div key={row.domain} className="grid grid-cols-[92px_1fr_108px] items-center gap-3" title={tooltip}>
            <span className="text-sm font-semibold text-slate-800">{row.domain}</span>
            {above ? (
              <span className="text-xs font-semibold text-[#15803d]">acima da ambição</span>
            ) : row.gap == null ? (
              <span className="text-xs text-slate-500">sem dado no diagnóstico</span>
            ) : (
            <span className="h-2.5 overflow-hidden rounded-full bg-[#f3f4f2]" title={tooltip}>
              <span className="block h-full rounded-full bg-[#d97706]" style={{ width: `${width}%` }} />
            </span>
            )}
            <span
              className={`text-right text-xs font-bold ${row.uncovered ? 'text-red-700' : 'text-slate-700'}`}
            >
              {row.uncovered
                ? 'descoberto'
                : `${row.active_challenges} desafio${row.active_challenges === 1 ? '' : 's'}`}
            </span>
          </div>
        );
      })}
      <p className="text-xs text-slate-600">
        Barra = gap entre presente e ambição (escala 0–2,5).
        {uncovered.length > 0 && (
          <>
            {' '}
            <strong className="text-red-700">{uncovered.join(', ')}</strong> sem desafio.
          </>
        )}
      </p>
    </section>
  );
}

function KeyResultsCard({ keyResults }) {
  return (
    <section className="flex flex-col gap-4 rounded-2xl border border-[#e3e7e2] bg-white p-6">
      <div className="flex items-baseline justify-between gap-3">
        <p className="text-[11px] font-bold uppercase tracking-wider text-slate-900">
          Estratégia · resultados-chave
        </p>
        <Link to="/strategic-planning" className="text-xs font-semibold text-[#15803d] hover:text-[#166534]">
          Objetivos e resultados-chave →
        </Link>
      </div>
      {keyResults.length === 0 ? (
        <p className="text-sm text-slate-500">Nenhum resultado-chave cadastrado.</p>
      ) : (
        keyResults.map((kr) => {
          const pct = kr.progress_pct;
          const color = pct != null && pct >= 50 ? '#15803d' : '#d97706';
          const width = pct == null ? 0 : Math.min(100, pct);
          const challenges = kr.challenges?.length || 0;
          const stale = (kr.days_since_update || 0) > 30;
          return (
            <div key={kr.description} className="flex flex-col gap-1.5">
              <div className="flex items-start justify-between gap-3">
                <span className="text-sm font-semibold text-slate-900">{kr.description}</span>
                <span className="font-display text-sm font-bold" style={{ color }}>
                  {pct == null ? '—' : `${formatPlain(pct)}%`}
                </span>
              </div>
              <span className="h-2 overflow-hidden rounded-full bg-[#eef1ed]">
                <span className="block h-full rounded-full" style={{ width: `${width}%`, background: color }} />
              </span>
              <span className="text-xs text-slate-600">
                {stale
                  ? `sem atualização há ${kr.days_since_update} dias`
                  : `${formatPlain(kr.current_value)} ${kr.metric_unit || ''} · meta ${formatPlain(kr.target_value)} ${kr.metric_unit || ''} · ${challenges} desafio${challenges === 1 ? '' : 's'}`}
              </span>
            </div>
          );
        })
      )}
    </section>
  );
}

function GembaCard({ gemba }) {
  if (!gemba) {
    return (
      <section className="rounded-2xl border border-[#e3e7e2] bg-white p-6">
        <p className="text-[11px] font-bold uppercase tracking-wider text-slate-900">Gemba</p>
        <p className="mt-2 text-sm text-slate-600">
          Conecte o aplicativo de origem do seu setor para acompanhar o Gemba aqui.
        </p>
      </section>
    );
  }
  const series = gemba.ppc_weekly || [];
  const latest = [...series].reverse().find((point) => point.pct != null);
  const first = series.find((point) => point.pct != null);
  const delta = latest && first && latest !== first ? latest.pct - first.pct : null;
  const noun = gemba.labels?.level === 'point' ? 'aulas planejadas e cumpridas' : 'compromissos cumpridos';
  const counts = gemba.kaizen_open_by_stage || {};
  const totalOpen = KAIZEN_STAGES.reduce((sum, stage) => sum + (counts[stage.key] || 0), 0);
  const weeks = series.filter((point) => point.iso_week).map((point) => point.iso_week);

  return (
    <section className="grid gap-6 rounded-2xl border border-[#e3e7e2] bg-white p-6 lg:grid-cols-3">
      <div className="flex flex-col gap-2">
        <p className="text-[11px] font-bold uppercase tracking-wider text-slate-900">
          Gemba · {noun}
        </p>
        <div className="flex items-baseline gap-2">
          <span className="font-display text-4xl font-bold text-slate-900">
            {latest ? `${formatPlain(latest.pct)}%` : '—'}
          </span>
          {delta != null && (
            <span className={`text-sm font-bold ${delta >= 0 ? 'text-[#15803d]' : 'text-[#d97706]'}`}>
              {delta >= 0 ? '▲' : '▼'} {delta >= 0 ? '+' : ''}
              {formatPlain(delta)} pts em 8 semanas
            </span>
          )}
        </div>
        <div className="h-24">
          <Line
            data={{
              labels: series.map((point) => String(point.iso_week)),
              datasets: [
                {
                  data: series.map((point) => point.pct),
                  borderColor: '#1d4ed8',
                  backgroundColor: '#1d4ed8',
                  pointRadius: 3,
                  spanGaps: false,
                  borderWidth: 2.5,
                },
              ],
            }}
            options={{
              responsive: true,
              maintainAspectRatio: false,
              plugins: { legend: { display: false } },
              scales: {
                y: { min: 0, max: 100, ticks: { display: false } },
                x: { ticks: { display: false }, grid: { display: false } },
              },
            }}
          />
        </div>
        <span className="text-xs text-slate-500">
          Semanas {weeks[0]}–{weeks[weeks.length - 1]} · 100% no topo do gráfico
        </span>
      </div>
      <div className="flex flex-col gap-3">
        <p className="text-[11px] font-bold uppercase tracking-wider text-slate-900">Kaizen por fase</p>
        <div className="flex h-3.5 gap-0.5 overflow-hidden rounded-full">
          {totalOpen === 0 ? (
            <div className="h-full flex-1 bg-[#eef1ed]" />
          ) : (
            KAIZEN_STAGES.map((stage) => (
              <div
                key={stage.key}
                style={{ flex: counts[stage.key] || 0, background: stage.color }}
              />
            ))
          )}
        </div>
        <div className="grid grid-cols-2 gap-2 text-xs text-slate-700">
          {KAIZEN_STAGES.map((stage) => (
            <span key={stage.key}>
              <strong>{counts[stage.key] || 0}</strong> {stage.label}
            </span>
          ))}
        </div>
      </div>
      <div className="flex flex-col gap-2">
        <p className="text-[11px] font-bold uppercase tracking-wider text-slate-900">
          {gemba.labels?.attention_label || 'Lugares'} que mais pedem atenção · 7 dias
        </p>
        {(gemba.hotspots || []).length === 0 ? (
          <p className="text-sm text-slate-500">Nenhuma restrição nos últimos 7 dias.</p>
        ) : (
          <ul>
            {gemba.hotspots.map((item) => (
              <li key={item.name} className="flex items-center justify-between border-t border-[#eef1ed] py-2">
                <div>
                  <p className="text-sm font-semibold text-slate-900">{item.name}</p>
                  <p className="text-xs text-slate-600">{item.category}</p>
                </div>
                <span className="font-display text-lg font-bold text-[#b45309]">{item.count}</span>
              </li>
            ))}
          </ul>
        )}
        <Link to="/operational/planning" className="text-xs font-semibold text-[#15803d] hover:text-[#166534]">
          Ver o planejamento →
        </Link>
      </div>
    </section>
  );
}

export default function Cockpit() {
  const [cockpit, setCockpit] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    let active = true;
    getCockpit()
      .then((payload) => {
        if (active) setCockpit(payload.cockpit || null);
      })
      .catch((err) => {
        if (active) setError(err.message || 'Não foi possível carregar o cockpit.');
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  const counts = useMemo(() => cockpit?.challenge_counts || { total: 0, Roadmap: 0, Gemba: 0 }, [cockpit]);

  if (loading) {
    return <p className="px-6 py-8 text-sm text-slate-500">Carregando o cockpit...</p>;
  }
  if (error) {
    return (
      <p className="mx-6 my-8 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
        {error}
      </p>
    );
  }
  if (!cockpit?.maturity) {
    return <p className="px-6 py-8 text-sm text-slate-500">Ainda não há rodada concluída.</p>;
  }

  return (
    <div className="mx-auto flex w-full max-w-[1240px] flex-col gap-5 px-4 py-7 font-sans text-slate-900 sm:px-8">
      <section className="grid gap-4 lg:grid-cols-2">
        <MaturityCard maturity={cockpit.maturity} />
        <DecisionsCard decisions={cockpit.decisions || []} />
      </section>
      <ChallengesCard challenges={cockpit.challenges || []} counts={counts} />
      <section className="grid gap-4 lg:grid-cols-2">
        <GapCard domains={cockpit.gap_coverage || []} />
        <KeyResultsCard keyResults={cockpit.key_results || []} />
      </section>
      <GembaCard gemba={cockpit.gemba} />
    </div>
  );
}
