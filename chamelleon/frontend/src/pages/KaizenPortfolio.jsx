import { useEffect, useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { fetchKaizenPortfolio } from '../services/kaizenApi';
import { companyInitials, sectorStyle } from '../utils/sectorColors';
import { useAuth } from '../context/AuthContext';

const OPEN_PHASES = [
  { key: 'Alerta', label: 'Alertas', bar: 'bg-red-500', swatch: 'bg-red-500' },
  { key: 'Contencao', label: 'Contenção', bar: 'bg-amber-500', swatch: 'bg-amber-500' },
  { key: 'Cinco_Porques', label: '5 Porquês', bar: 'bg-sky-500', swatch: 'bg-sky-500' },
  { key: 'Padronizacao', label: 'Padronização', bar: 'bg-violet-500', swatch: 'bg-violet-500' },
];

const PHASE_COLUMNS = [
  { key: 'Alerta', label: 'Alertas', tone: 'text-red-600' },
  { key: 'Contencao', label: 'Contenção', tone: 'text-amber-600' },
  { key: 'Cinco_Porques', label: '5 Porquês', tone: 'text-sky-600' },
  { key: 'Padronizacao', label: 'Padroniz.', tone: 'text-violet-600' },
];

function compareCompanies(a, b) {
  const byAlert = (b.stages?.Alerta || 0) - (a.stages?.Alerta || 0);
  if (byAlert) return byAlert;
  const byOpen = (b.open_total || 0) - (a.open_total || 0);
  if (byOpen) return byOpen;
  return (a.name || '').localeCompare(b.name || '', 'pt-BR');
}

function alertCellClass(count) {
  if (count >= 3) return 'bg-red-100 text-red-700';
  if (count >= 1) return 'bg-amber-100 text-amber-700';
  return 'text-slate-300';
}

export default function KaizenPortfolio() {
  const navigate = useNavigate();
  const { selectCompany } = useAuth();
  const [companies, setCompanies] = useState([]);
  const [totals, setTotals] = useState(null);
  const [query, setQuery] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    let cancelled = false;
    fetchKaizenPortfolio()
      .then((data) => {
        if (cancelled) return;
        setCompanies(data.companies || []);
        setTotals(data.totals || null);
      })
      .catch((err) => {
        if (!cancelled) setError(err.message || 'Não foi possível carregar o portfólio Kaizen.');
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const visible = useMemo(() => {
    const term = query.trim().toLowerCase();
    const filtered = term
      ? companies.filter((company) => (company.name || '').toLowerCase().includes(term))
      : companies;
    return [...filtered].sort(compareCompanies);
  }, [companies, query]);

  const companiesWithOpen = companies.filter((company) => (company.open_total || 0) > 0).length;

  function openBoard(company) {
    selectCompany({
      id: company.tenant_id,
      name: company.name,
      industry: company.industry,
    });
    navigate('/kaizen/quadro');
  }

  const indicators = [
    {
      label: 'Tickets abertos',
      value: totals?.open_total ?? 0,
      tone: 'text-slate-900',
      hint: `em ${companiesWithOpen} empresas`,
    },
    {
      label: 'Alertas sem contenção',
      value: totals?.Alerta ?? 0,
      tone: 'text-red-600',
      hint: `${totals?.companies_with_alerts ?? 0} empresas afetadas`,
    },
    {
      label: 'Em análise de causa',
      value: totals?.Cinco_Porques ?? 0,
      tone: 'text-sky-600',
      hint: '5 Porquês em andamento',
    },
    {
      label: 'Concluídos',
      value: totals?.Concluido ?? 0,
      tone: 'text-violet-600',
      hint: 'melhorias padronizadas',
    },
  ];

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h2 className="text-2xl font-semibold text-slate-900">Kaizen — visão de portfólio</h2>
          <p className="mt-1 max-w-xl text-sm text-slate-500">
            Uma linha por empresa, ordenada por quem mais precisa de atenção. O quadro de cada uma abre quando você pedir.
          </p>
        </div>
        <label className="block w-full sm:w-72">
          <span className="sr-only">Buscar empresa</span>
          <input
            type="search"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="Buscar empresa..."
            className="w-full rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm text-slate-800 outline-none ring-chameleon/30 focus:ring-2"
          />
        </label>
      </div>

      {error && (
        <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">
          {error}
        </div>
      )}

      {loading ? (
        <p className="text-sm text-slate-500">Carregando empresas…</p>
      ) : (
        <>
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            {indicators.map((item) => (
              <article
                key={item.label}
                className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm"
              >
                <p className="text-[10.5px] font-semibold uppercase tracking-wider text-slate-400">
                  {item.label}
                </p>
                <p className={`mt-1 text-[26px] font-extrabold leading-none ${item.tone}`}>{item.value}</p>
                <p className="mt-2 text-[11.5px] text-slate-500">{item.hint}</p>
              </article>
            ))}
          </div>

          <div className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">
            <div className="overflow-x-auto">
              <table className="min-w-[860px] w-full border-collapse text-left">
                <thead className="bg-slate-50 text-[11px] font-semibold uppercase tracking-wide">
                  <tr>
                    <th className="px-4 py-3 text-slate-400">Empresa</th>
                    {PHASE_COLUMNS.map((column) => (
                      <th key={column.key} className={`px-3 py-3 text-center ${column.tone}`}>
                        {column.label}
                      </th>
                    ))}
                    <th className="px-3 py-3 text-slate-400">Distribuição</th>
                    <th className="px-4 py-3" />
                  </tr>
                </thead>
                <tbody>
                  {visible.length === 0 ? (
                    <tr>
                      <td colSpan={7} className="px-4 py-8 text-center text-sm text-slate-500">
                        Nenhuma empresa encontrada.
                      </td>
                    </tr>
                  ) : (
                    visible.map((company) => {
                      const sector = sectorStyle(company.industry);
                      const alerts = company.stages?.Alerta || 0;
                      const critical = company.critical_alerts || 0;
                      const open = company.open_total || 0;
                      return (
                        <tr key={company.tenant_id} className="h-16 border-t border-slate-100 hover:bg-slate-50">
                          <td className="px-4">
                            <div className="flex items-center gap-3">
                              <span
                                className="flex h-9 w-9 shrink-0 items-center justify-center rounded-[10px] text-xs font-bold"
                                style={{ background: sector.tint, color: sector.color }}
                              >
                                {companyInitials(company.name)}
                              </span>
                              <div className="min-w-0">
                                <p className="truncate text-[13.5px] font-bold text-slate-900">{company.name}</p>
                                <p className="truncate text-[11.5px] text-slate-400">
                                  {sector.label} · {open} abertos
                                  {critical > 0 && (
                                    <span className="text-red-600">
                                      {' '}
                                      · {critical} {critical === 1 ? 'crítico' : 'críticos'}
                                    </span>
                                  )}
                                </p>
                              </div>
                            </div>
                          </td>
                          <td className="px-3 text-center">
                            <span
                              className={`inline-flex h-7 w-7 items-center justify-center rounded-lg text-sm font-bold ${alertCellClass(alerts)}`}
                            >
                              {alerts}
                            </span>
                          </td>
                          {['Contencao', 'Cinco_Porques', 'Padronizacao'].map((key) => (
                            <td key={key} className="px-3 text-center text-[15px] font-bold text-slate-800">
                              {company.stages?.[key] || 0}
                            </td>
                          ))}
                          <td className="px-3">
                            {open === 0 ? (
                              <span className="text-xs text-slate-400">Sem tickets abertos</span>
                            ) : (
                              <div className="flex h-2 w-full min-w-[120px] gap-[2px]">
                                {OPEN_PHASES.filter((phase) => (company.stages?.[phase.key] || 0) > 0).map(
                                  (phase) => (
                                    <div
                                      key={phase.key}
                                      className={`h-2 rounded-full ${phase.bar}`}
                                      style={{ flexGrow: company.stages[phase.key], flexBasis: 0 }}
                                    />
                                  ),
                                )}
                              </div>
                            )}
                          </td>
                          <td className="px-4 text-right">
                            <button
                              type="button"
                              onClick={() => openBoard(company)}
                              className="rounded-full border border-green-200 px-3 py-1.5 text-xs font-semibold text-chameleon-dark hover:bg-green-50"
                            >
                              Abrir quadro →
                            </button>
                          </td>
                        </tr>
                      );
                    })
                  )}
                </tbody>
              </table>
            </div>
            <div className="flex flex-wrap gap-4 border-t border-slate-100 px-4 py-3 text-[11.5px] text-slate-500">
              {OPEN_PHASES.map((phase) => (
                <span key={phase.key} className="inline-flex items-center gap-1.5">
                  <span className={`inline-block h-2.5 w-2.5 rounded-sm ${phase.swatch}`} />
                  {phase.label}
                </span>
              ))}
            </div>
          </div>
        </>
      )}
    </div>
  );
}
