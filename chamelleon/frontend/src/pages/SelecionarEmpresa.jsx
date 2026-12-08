import { useEffect, useMemo, useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { getCompaniesOverview } from '../services/api';
import { companyInitials, sectorStyle } from '../utils/sectorColors';
import { useAuth } from '../context/AuthContext';

function latestScore(history) {
  const points = (history || []).filter((point) => Number.isFinite(point.score_global));
  if (!points.length) return '—';
  return points[points.length - 1].score_global.toLocaleString('pt-BR', {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
}

function activityLabel(iso) {
  if (!iso) return { text: 'nunca', tone: 'text-red-600' };
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return { text: 'nunca', tone: 'text-red-600' };
  const dayStart = (value) => new Date(value.getFullYear(), value.getMonth(), value.getDate());
  const diff = Math.round((dayStart(new Date()) - dayStart(date)) / 86400000);
  if (diff === 0) return { text: 'hoje', tone: 'text-emerald-700' };
  if (diff === 1) return { text: 'ontem', tone: 'text-emerald-700' };
  return { text: date.toLocaleDateString('pt-BR'), tone: 'text-slate-600' };
}

function safeNext(raw) {
  if (!raw || !raw.startsWith('/') || raw.startsWith('//') || raw.startsWith('/selecionar-empresa')) {
    return '/operational/planning';
  }
  return raw;
}

export default function SelecionarEmpresa() {
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const { selectCompany } = useAuth();
  const [companies, setCompanies] = useState([]);
  const [query, setQuery] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    let cancelled = false;
    getCompaniesOverview()
      .then((data) => {
        if (!cancelled) setCompanies(data.companies || []);
      })
      .catch((err) => {
        if (!cancelled) setError(err.message || 'Não foi possível listar as empresas.');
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
    if (!term) return companies;
    return companies.filter((company) => (company.name || '').toLowerCase().includes(term));
  }, [companies, query]);

  function enter(company) {
    selectCompany({
      id: company.tenant_id,
      name: company.name,
      industry: company.industry,
    });
    navigate(safeNext(params.get('next')), { replace: true });
  }

  return (
    <div>
      <div className="mb-6 flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h2 className="text-2xl font-semibold text-slate-900">Em qual empresa você quer trabalhar?</h2>
          <p className="mt-1 max-w-xl text-sm text-slate-500">
            Gestão Operacional e Estratégia/TD são telas de uma empresa só. Escolha aqui — e troque quando quiser pelo topo da tela.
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

      {loading && <p className="text-sm text-slate-500">Carregando empresas...</p>}
      {error && <p className="text-sm text-red-600">{error}</p>}

      {!loading && !error && visible.length === 0 && (
        <div className="rounded-2xl border border-slate-200 bg-white p-8 text-center text-sm text-slate-500 shadow-sm">
          Nenhuma empresa com esse nome.
        </div>
      )}

      <div className="grid grid-cols-1 gap-[18px] md:grid-cols-2 xl:grid-cols-3">
        {visible.map((company) => {
          const sector = sectorStyle(company.industry);
          const activity = activityLabel(company.last_activity_at);
          return (
            <article
              key={company.tenant_id}
              className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm"
            >
              <div className="h-1" style={{ background: sector.color }} />
              <div className="p-4">
                <div className="flex items-start gap-3">
                  <div
                    className="flex h-10 w-10 shrink-0 items-center justify-center rounded-[10px] text-sm font-semibold"
                    style={{ background: sector.tint, color: sector.color }}
                  >
                    {companyInitials(company.name)}
                  </div>
                  <div className="min-w-0">
                    <h3 className="truncate text-[15px] font-semibold text-slate-900">{company.name}</h3>
                    <p className="truncate text-[11.5px] text-slate-400">
                      {company.framework_name || 'Sem framework'}
                    </p>
                  </div>
                </div>

                <div className="mt-4 grid grid-cols-3 gap-2 rounded-[10px] bg-slate-50 px-3 py-2">
                  <div>
                    <p className="text-[10px] uppercase tracking-wide text-slate-400">Maturidade</p>
                    <p className="text-sm font-semibold text-slate-800">{latestScore(company.history)}</p>
                  </div>
                  <div>
                    <p className="text-[10px] uppercase tracking-wide text-slate-400">Usuários</p>
                    <p className="text-sm font-semibold text-slate-800">{company.users_count ?? 0}</p>
                  </div>
                  <div>
                    <p className="text-[10px] uppercase tracking-wide text-slate-400">Atividade</p>
                    <p className={`text-sm font-semibold ${activity.tone}`}>{activity.text}</p>
                  </div>
                </div>

                <div className="mt-4 flex items-center justify-between gap-3">
                  <span
                    className="rounded-full px-2.5 py-1 text-[11px] font-semibold"
                    style={{ background: sector.tint, color: sector.color }}
                  >
                    {sector.label}
                  </span>
                  <button
                    type="button"
                    onClick={() => enter(company)}
                    className="rounded-lg bg-chameleon-dark px-3 py-1.5 text-sm font-semibold text-white"
                  >
                    Entrar →
                  </button>
                </div>
              </div>
            </article>
          );
        })}
      </div>
    </div>
  );
}
