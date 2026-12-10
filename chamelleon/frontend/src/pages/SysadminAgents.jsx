import { useEffect, useMemo, useState } from 'react';
import { fetchAgentsUsage, fetchDexterSuggestions } from '../services/agentsApi';
import { companyInitials, sectorStyle } from '../utils/sectorColors';

const PERIODS = [7, 30, 90];

const AGENT_COLOR = {
  estrategico: '#2563eb',
  tatico: '#15803d',
  dexter: '#7c3aed',
};

const numberFormat = new Intl.NumberFormat('pt-BR');
const percentFormat = new Intl.NumberFormat('pt-BR', {
  style: 'percent',
  maximumFractionDigits: 0,
});

function formatSince(since) {
  if (!since) return null;
  const [year, month, day] = since.split('-');
  if (!year || !month || !day) return since;
  return `${day}/${month}/${year}`;
}

function daysSince(iso) {
  if (!iso) return null;
  const then = new Date(iso).getTime();
  if (Number.isNaN(then)) return null;
  return Math.floor((Date.now() - then) / 86400000);
}

const SUGGESTION_STATUS = {
  nova: 'Nova',
  analisada: 'Analisada',
  virou_desafio: 'Virou desafio',
  descartada: 'Descartada',
};

function recencyLabel(iso) {
  const days = daysSince(iso);
  if (days === null) return 'nunca';
  if (days === 1) return 'há 1 dia';
  return `há ${days} dias`;
}

function outcomeLine(agent) {
  const outcomes = agent.outcomes || {};
  if (agent.key === 'estrategico') {
    return `${outcomes.relatorios || 0} relatórios · ${outcomes.planos || 0} planos`;
  }
  if (agent.key === 'tatico') {
    return `${outcomes.sprints_auditadas || 0} sprints auditadas · ${outcomes.sprints_concluidas || 0} concluídas`;
  }
  return '';
}

function contractedAndIdle(company) {
  if (!company.has_active_project) return false;
  const moments = Object.values(company.agents || {});
  return moments.every((iso) => {
    const days = daysSince(iso);
    return days === null || days > 30;
  });
}

function WeeklyChart({ agents }) {
  const weeks = agents[0]?.weekly || [];
  const width = 760;
  const height = 240;
  const pad = { top: 16, right: 48, bottom: 32, left: 36 };
  const innerW = width - pad.left - pad.right;
  const innerH = height - pad.top - pad.bottom;
  const maxCalls = Math.max(1, ...agents.flatMap((agent) => (agent.weekly || []).map((point) => point.calls || 0)));
  const xAt = (index) => pad.left + (weeks.length <= 1 ? innerW / 2 : (index * innerW) / (weeks.length - 1));
  const yAt = (calls) => pad.top + innerH - (calls / maxCalls) * innerH;
  const ticks = [0, Math.round(maxCalls / 2), maxCalls];

  return (
    <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
      <h2 className="text-sm font-semibold text-slate-800">Chamadas por semana</h2>
      <div className="mt-3 flex flex-wrap gap-4 text-xs text-slate-600">
        {agents.map((agent) => (
          <span key={agent.key} className="inline-flex items-center gap-2">
            <span className="h-2 w-2 rounded-full" style={{ backgroundColor: AGENT_COLOR[agent.key] }} />
            {agent.name}
          </span>
        ))}
      </div>
      <svg viewBox={`0 0 ${width} ${height}`} className="mt-2 w-full" role="img" aria-label="Chamadas por semana">
        {ticks.map((tick) => (
          <g key={tick}>
            <line
              x1={pad.left}
              x2={width - pad.right}
              y1={yAt(tick)}
              y2={yAt(tick)}
              stroke="#e2e8f0"
            />
            <text x={pad.left - 8} y={yAt(tick) + 4} textAnchor="end" fontSize="11" fill="#64748b">
              {tick}
            </text>
          </g>
        ))}
        {agents.map((agent) => {
          const points = agent.weekly || [];
          const color = AGENT_COLOR[agent.key] || '#475569';
          const line = points.map((point, index) => `${xAt(index)},${yAt(point.calls || 0)}`).join(' ');
          const last = points[points.length - 1];
          return (
            <g key={agent.key}>
              <polyline fill="none" stroke={color} strokeWidth="2.5" points={line} />
              {points.map((point, index) => (
                <circle key={point.week} cx={xAt(index)} cy={yAt(point.calls || 0)} r="3.5" fill={color}>
                  <title>{`${agent.name} · ${point.week} · ${point.calls || 0}`}</title>
                </circle>
              ))}
              {last ? (
                <text x={xAt(points.length - 1) + 8} y={yAt(last.calls || 0) + 4} fontSize="11" fill={color}>
                  {last.calls || 0}
                </text>
              ) : null}
            </g>
          );
        })}
        {weeks.map((point, index) =>
          index % 2 === 0 ? (
            <text key={point.week} x={xAt(index)} y={height - 8} textAnchor="middle" fontSize="10" fill="#94a3b8">
              {point.week.slice(5)}
            </text>
          ) : null,
        )}
      </svg>
    </section>
  );
}

function AgentCard({ agent }) {
  const color = AGENT_COLOR[agent.key] || '#475569';
  const alert = (agent.error_rate || 0) > 0.1 || (agent.fallback_rate || 0) > 0.1;
  return (
    <article className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
      <div className="flex items-start justify-between gap-3">
        <div>
          <h2 className="text-base font-semibold text-slate-900">{agent.name}</h2>
          <p className="mt-1 text-xs uppercase tracking-wide" style={{ color }}>
            Camada {agent.layer}
          </p>
        </div>
        <span className="mt-1 h-3 w-3 rounded-full" style={{ backgroundColor: color }} />
      </div>
      <p className="mt-2 text-sm text-slate-500">{agent.tagline}</p>
      {agent.active ? (
        <>
          <p className="mt-5 text-4xl font-semibold text-slate-900">{numberFormat.format(agent.companies_30d || 0)}</p>
          <p className="text-sm text-slate-500">empresas usando</p>
          <p className="mt-4 text-sm text-slate-700">
            {numberFormat.format(agent.users_7d || 0)} usuários em 7 dias · {numberFormat.format(agent.users_30d || 0)} em 30 dias
          </p>
          <p className="mt-1 text-sm text-slate-700">
            {numberFormat.format(agent.calls || 0)} {(agent.calls || 0) === 1 ? 'chamada' : 'chamadas'} no período
          </p>
          <p className="mt-3 text-sm text-slate-800">{outcomeLine(agent)}</p>
          <p className={`mt-3 text-sm ${alert ? 'font-medium text-amber-700' : 'text-slate-500'}`}>
            {percentFormat.format(agent.error_rate || 0)} erro · {percentFormat.format(agent.fallback_rate || 0)} fallback
          </p>
          <p className="mt-1 text-xs text-slate-500">
            {numberFormat.format(agent.tokens?.input || 0)} tokens de entrada · {numberFormat.format(agent.tokens?.output || 0)} de saída
          </p>
        </>
      ) : (
        <p className="mt-6 rounded-xl bg-slate-50 px-3 py-4 text-sm text-slate-600">
          Ainda não ativado — chega no próximo passo
        </p>
      )}
    </article>
  );
}

export default function SysadminAgents() {
  const [days, setDays] = useState(30);
  const [payload, setPayload] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [sugestoes, setSugestoes] = useState([]);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError('');
    fetchAgentsUsage(days)
      .then((data) => {
        if (!cancelled) setPayload(data);
      })
      .catch((err) => {
        if (!cancelled) setError(err.message || 'Não foi possível carregar o uso dos agentes.');
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [days]);

  useEffect(() => {
    let cancelled = false;
    fetchDexterSuggestions()
      .then((data) => {
        if (!cancelled) setSugestoes(data.companies || []);
      })
      .catch(() => {
        if (!cancelled) setSugestoes([]);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const agents = payload?.agents || [];
  const companies = payload?.companies || [];
  const sinceLabel = formatSince(payload?.since);
  const noRecords = !loading && !error && !payload?.since;
  const columns = useMemo(
    () => [
      { key: 'estrategico', label: 'Estratégico' },
      { key: 'tatico', label: 'Tático' },
      { key: 'dexter', label: 'DeXter' },
    ],
    [],
  );

  return (
    <div className="min-h-full bg-slate-50 px-4 py-6 sm:px-6">
      <div className="mx-auto max-w-6xl">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div>
            <h1 className="text-2xl font-semibold text-slate-900">Agentes de IA</h1>
            <p className="mt-1 text-sm text-slate-500">Quem está usando cada agente, quanto e com que resultado.</p>
            {sinceLabel ? <p className="mt-2 text-xs text-slate-500">Registro desde {sinceLabel}</p> : null}
          </div>
          <div className="inline-flex rounded-xl border border-slate-200 bg-white p-1 shadow-sm">
            {PERIODS.map((period) => (
              <button
                key={period}
                type="button"
                onClick={() => setDays(period)}
                className={`rounded-lg px-3 py-1.5 text-sm ${
                  days === period ? 'bg-slate-900 text-white' : 'text-slate-600'
                }`}
              >
                {period} dias
              </button>
            ))}
          </div>
        </div>

        {loading ? <p className="mt-8 text-sm text-slate-500">Carregando o uso dos agentes...</p> : null}
        {error ? (
          <p className="mt-8 rounded-2xl border border-red-200 bg-white px-4 py-3 text-sm text-red-700">{error}</p>
        ) : null}
        {noRecords ? (
          <p className="mt-8 rounded-2xl border border-slate-200 bg-white px-4 py-6 text-sm text-slate-600 shadow-sm">
            Os usos passam a ser registrados a partir desta versão
          </p>
        ) : null}

        {!loading && !error && agents.length ? (
          <>
            <div className="mt-6 grid gap-4 lg:grid-cols-3">
              {agents.map((agent) => (
                <AgentCard key={agent.key} agent={agent} />
              ))}
            </div>
            <div className="mt-4">
              <WeeklyChart agents={agents} />
            </div>
            <div className="mt-4 overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">
              <table className="min-w-full text-left text-sm">
                <thead className="bg-slate-50 text-xs uppercase tracking-wide text-slate-500">
                  <tr>
                    <th className="px-4 py-3 font-medium">Empresa</th>
                    <th className="px-4 py-3 font-medium">Setor</th>
                    <th className="px-4 py-3 font-medium">Plano contratado</th>
                    {columns.map((column) => (
                      <th key={column.key} className="px-4 py-3 font-medium">
                        {column.label}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {companies.map((company) => {
                    const sector = sectorStyle(company.industry);
                    const idle = contractedAndIdle(company);
                    return (
                      <tr key={company.tenant_id} className="border-t border-slate-100">
                        <td className="px-4 py-3">
                          <div className="flex items-center gap-3">
                            <span
                              className="flex h-9 w-9 items-center justify-center rounded-full text-xs font-semibold"
                              style={{ backgroundColor: sector.tint, color: sector.color }}
                            >
                              {companyInitials(company.name)}
                            </span>
                            <span>
                              <span className="block font-medium text-slate-800">{company.name}</span>
                              {idle ? (
                                <span className="mt-1 inline-block rounded-full bg-amber-100 px-2 py-0.5 text-xs text-amber-800">
                                  contratou e não usa
                                </span>
                              ) : null}
                            </span>
                          </div>
                        </td>
                        <td className="px-4 py-3 text-slate-600">{sector.label}</td>
                        <td className="px-4 py-3 text-slate-700">{company.has_active_project ? 'Sim' : 'Não'}</td>
                        {columns.map((column) => (
                          <td key={column.key} className="px-4 py-3 text-slate-700">
                            {recencyLabel(company.agents?.[column.key])}
                          </td>
                        ))}
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </>
        ) : null}

        <section className="mt-8 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
          <h2 className="text-sm font-semibold text-slate-800">Sugestões ao DeXter</h2>
          {sugestoes.length === 0 ? (
            <p className="mt-3 text-sm text-slate-500">Nenhuma sugestão ainda.</p>
          ) : (
            <div className="mt-3 space-y-4">
              {sugestoes.map((empresa) => (
                <div key={empresa.tenant_id}>
                  <p className="text-sm font-semibold text-slate-800">{empresa.name}</p>
                  <ul className="mt-1 space-y-1">
                    {(empresa.suggestions || []).map((item) => (
                      <li key={item.id} className="text-sm text-slate-600">
                        <span className="font-medium text-slate-700">{SUGGESTION_STATUS[item.status] || item.status}</span>
                        {' · '}
                        {item.author ? `${item.author} · ` : ''}
                        {item.text}
                      </li>
                    ))}
                  </ul>
                </div>
              ))}
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
