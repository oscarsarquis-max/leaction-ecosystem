import { useEffect, useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import {
  connectSchoolToInove,
  fetchOrganizationPortfolio,
  fetchOrganizationPortfolioDetail,
} from '../services/organizationApi';
import { companyInitials, sectorStyle } from '../utils/sectorColors';

const UNIT_TYPE_LABELS = {
  Escritorio: 'Escritório',
  Deposito: 'Depósito',
};

function unitTypeLabel(unitType) {
  return UNIT_TYPE_LABELS[unitType] || unitType || '—';
}

function formatInt(value) {
  return Number(value || 0).toLocaleString('pt-BR');
}

function leaderLabel(leaders) {
  if (!leaders?.length) return '—';
  if (leaders.length === 1) return leaders[0];
  return `${leaders[0]} +${leaders.length - 1}`;
}

export default function OrganizationPortfolio() {
  const navigate = useNavigate();
  const { selectCompany } = useAuth();
  const [companies, setCompanies] = useState([]);
  const [totals, setTotals] = useState(null);
  const [query, setQuery] = useState('');
  const [selectedId, setSelectedId] = useState('');
  const [detail, setDetail] = useState(null);
  const [loading, setLoading] = useState(true);
  const [detailLoading, setDetailLoading] = useState(false);
  const [error, setError] = useState('');
  const [detailError, setDetailError] = useState('');
  const [inoveDrafts, setInoveDrafts] = useState({});

  useEffect(() => {
    let cancelled = false;
    fetchOrganizationPortfolio()
      .then((data) => {
        if (cancelled) return;
        const rows = data.companies || [];
        setCompanies(rows);
        setTotals(data.totals || null);
        setSelectedId((current) => current || rows[0]?.tenant_id || '');
      })
      .catch((err) => {
        if (!cancelled) setError(err.message || 'Não foi possível carregar as empresas.');
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    if (!selectedId) {
      setDetail(null);
      return undefined;
    }
    let cancelled = false;
    setDetailLoading(true);
    setDetailError('');
    fetchOrganizationPortfolioDetail(selectedId)
      .then((data) => {
        if (!cancelled) setDetail(data);
      })
      .catch((err) => {
        if (!cancelled) {
          setDetail(null);
          setDetailError(err.message || 'Não foi possível carregar o cadastro.');
        }
      })
      .finally(() => {
        if (!cancelled) setDetailLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [selectedId]);

  const visible = useMemo(() => {
    const term = query.trim().toLowerCase();
    if (!term) return companies;
    return companies.filter((company) => {
      const name = (company.name || '').toLowerCase();
      const document = (company.document || '').toLowerCase();
      return name.includes(term) || document.includes(term);
    });
  }, [companies, query]);

  useEffect(() => {
    if (!visible.length) return;
    if (!visible.some((company) => company.tenant_id === selectedId)) {
      setSelectedId(visible[0].tenant_id);
    }
  }, [visible, selectedId]);

  function openCompany(company) {
    selectCompany({
      id: company.tenant_id,
      name: company.name,
      industry: company.industry,
    });
    navigate('/settings/organization/empresa');
  }

  const selected = detail && detail.tenant_id === selectedId ? detail : null;
  const sector = sectorStyle(selected?.industry);
  const missingEmployees = totals?.companies_without_employee_count || 0;

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-4 lg:flex-row lg:items-end lg:justify-between">
        <div>
          <h2 className="text-2xl font-semibold text-slate-900">Empresas e unidades organizacionais</h2>
          <p className="mt-1 max-w-xl text-sm text-slate-500">
            Escolha uma empresa à esquerda; o cadastro e as unidades dela aparecem ao lado.
          </p>
        </div>
        <div className="grid gap-3 sm:grid-cols-3">
          <article className="rounded-2xl border border-slate-200 bg-white px-4 py-3 shadow-sm">
            <p className="text-[10.5px] font-semibold uppercase tracking-wider text-slate-400">Empresas</p>
            <p className="mt-1 text-xl font-extrabold text-slate-900">{formatInt(totals?.companies)}</p>
          </article>
          <article className="rounded-2xl border border-slate-200 bg-white px-4 py-3 shadow-sm">
            <p className="text-[10.5px] font-semibold uppercase tracking-wider text-slate-400">
              Unidades organizacionais
            </p>
            <p className="mt-1 text-xl font-extrabold text-slate-900">{formatInt(totals?.org_units)}</p>
          </article>
          <article className="rounded-2xl border border-slate-200 bg-white px-4 py-3 shadow-sm">
            <p className="text-[10.5px] font-semibold uppercase tracking-wider text-slate-400">
              Colaboradores declarados
            </p>
            <p className="mt-1 text-xl font-extrabold text-slate-900">
              {formatInt(totals?.employee_count_declared)}
            </p>
            {missingEmployees > 0 && (
              <p className="mt-1 text-[11px] text-slate-500">{missingEmployees} empresas sem informar</p>
            )}
          </article>
        </div>
      </div>

      {error && (
        <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">
          {error}
        </div>
      )}

      {loading ? (
        <p className="text-sm text-slate-500">Carregando empresas…</p>
      ) : (
        <div className="grid items-start gap-4 lg:grid-cols-[340px_minmax(0,1fr)]">
          <section className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
            <label className="block">
              <span className="sr-only">Buscar empresa ou CNPJ</span>
              <input
                type="search"
                value={query}
                onChange={(event) => setQuery(event.target.value)}
                placeholder="Buscar empresa ou CNPJ..."
                className="w-full rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm text-slate-800 outline-none ring-chameleon/30 focus:ring-2"
              />
            </label>
            <p className="mt-3 text-[11.5px] font-semibold uppercase tracking-wider text-slate-400">
              {visible.length} empresas
            </p>
            <div className="mt-2 max-h-[70vh] space-y-1 overflow-y-auto">
              {visible.length === 0 ? (
                <p className="px-2 py-6 text-center text-sm text-slate-500">Nenhuma empresa encontrada.</p>
              ) : (
                visible.map((company) => {
                  const rowSector = sectorStyle(company.industry);
                  const active = company.tenant_id === selectedId;
                  return (
                    <button
                      key={company.tenant_id}
                      type="button"
                      onClick={() => setSelectedId(company.tenant_id)}
                      className={[
                        'flex w-full items-center gap-3 rounded-xl border px-2 py-2 text-left',
                        active
                          ? 'border-chameleon-dark bg-green-50 ring-2 ring-chameleon/20'
                          : 'border-transparent hover:bg-slate-50',
                      ].join(' ')}
                    >
                      <span
                        className="flex h-[38px] w-[38px] shrink-0 items-center justify-center rounded-[10px] text-xs font-bold"
                        style={{ background: rowSector.tint, color: rowSector.color }}
                      >
                        {companyInitials(company.name)}
                      </span>
                      <span className="min-w-0 flex-1">
                        <span className="block truncate text-sm font-bold text-slate-900">{company.name}</span>
                        <span className="block truncate text-[11.5px] text-slate-500">{rowSector.label}</span>
                      </span>
                      <span className="shrink-0 rounded-full bg-slate-100 px-2 py-0.5 text-xs font-semibold text-slate-600">
                        {company.org_units_total || 0} un.
                      </span>
                    </button>
                  );
                })
              )}
            </div>
          </section>

          <div className="space-y-4">
            {detailError && (
              <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">
                {detailError}
              </div>
            )}
            {detailLoading && <p className="text-sm text-slate-500">Carregando cadastro…</p>}
            {selected && visible.some((company) => company.tenant_id === selectedId) && !detailLoading && (
              <>
                <article className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">
                  <div className="h-1.5" style={{ background: sector.color }} />
                  <div className="p-5">
                    <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
                      <div className="flex min-w-0 items-center gap-4">
                        <span
                          className="flex h-[52px] w-[52px] shrink-0 items-center justify-center rounded-[10px] text-base font-bold"
                          style={{ background: sector.tint, color: sector.color }}
                        >
                          {companyInitials(selected.name)}
                        </span>
                        <div className="min-w-0">
                          <h3 className="truncate text-[20px] font-extrabold text-slate-900">{selected.name}</h3>
                          <div className="mt-2 flex flex-wrap gap-2">
                            <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-semibold text-slate-600">
                              {sector.label}
                            </span>
                            <span
                              className={
                                selected.has_active_project
                                  ? 'rounded-full bg-green-100 px-2.5 py-0.5 text-xs font-semibold text-green-800'
                                  : 'rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-semibold text-slate-500'
                              }
                            >
                              {selected.has_active_project ? 'Projeto ativo' : 'Sem projeto ativo'}
                            </span>
                          </div>
                        </div>
                      </div>
                      <button
                        type="button"
                        onClick={() => openCompany(selected)}
                        className="shrink-0 rounded-lg border border-green-200 px-3 py-1.5 text-sm font-semibold text-chameleon-dark hover:bg-green-50"
                      >
                        Editar cadastro
                      </button>
                    </div>
                    <div className="mt-5 grid grid-cols-2 gap-4 border-t border-slate-100 pt-4 lg:grid-cols-4">
                      <div>
                        <p className="text-[10.5px] font-semibold uppercase tracking-wider text-slate-400">CNPJ</p>
                        <p className="mt-1 whitespace-nowrap text-sm font-semibold text-slate-900">
                          {selected.document || '—'}
                        </p>
                      </div>
                      <div>
                        <p className="text-[10.5px] font-semibold uppercase tracking-wider text-slate-400">
                          Colaboradores
                        </p>
                        <p className="mt-1 text-sm font-semibold text-slate-900">
                          {selected.employee_count == null ? '—' : formatInt(selected.employee_count)}
                        </p>
                      </div>
                      <div>
                        <p className="text-[10.5px] font-semibold uppercase tracking-wider text-slate-400">Framework</p>
                        <p className="mt-1 text-sm font-semibold text-slate-900">{selected.framework_name || '—'}</p>
                      </div>
                      <div>
                        <p className="text-[10.5px] font-semibold uppercase tracking-wider text-slate-400">Líder</p>
                        <p className="mt-1 text-sm font-semibold text-slate-900">{leaderLabel(selected.leaders)}</p>
                      </div>
                    </div>
                    {selected.address && (
                      <p className="mt-4 text-sm text-slate-600">{selected.address}</p>
                    )}
                  </div>
                </article>

                <article className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
                  <h3 className="text-base font-bold text-slate-900">Conectar ao inove4us</h3>
                  <p className="mt-0.5 text-sm text-slate-500">
                    Informe o id da instituição. Salvar processa as pendências. Apagar o id desliga novos eventos.
                  </p>
                  {(selected.schools || []).filter((school) =>
                    String(school.industry_type || '').toLowerCase().startsWith('educ'),
                  ).length === 0 ? (
                    <p className="mt-3 text-sm text-slate-500">Nenhuma escola nesta empresa.</p>
                  ) : (
                    <ul className="mt-3 space-y-3">
                      {selected.schools
                        .filter((school) =>
                          String(school.industry_type || '').toLowerCase().startsWith('educ'),
                        )
                        .map((school) => (
                          <li key={school.id} className="rounded-xl border border-slate-200 p-3">
                            <p className="text-sm font-semibold text-slate-900">{school.name}</p>
                            <form
                              className="mt-2 flex flex-wrap items-end gap-2"
                              onSubmit={async (event) => {
                                event.preventDefault();
                                setDetailError('');
                                try {
                                  await connectSchoolToInove(
                                    school.id,
                                    inoveDrafts[school.id] ?? school.inove_instituicao_id ?? '',
                                  );
                                  const data = await fetchOrganizationPortfolioDetail(selectedId);
                                  setDetail(data);
                                } catch (err) {
                                  setDetailError(err.message || 'Não foi possível conectar ao inove4us.');
                                }
                              }}
                            >
                              <input
                                className="w-64 rounded-lg border border-slate-300 px-2 py-1 text-sm"
                                value={inoveDrafts[school.id] ?? school.inove_instituicao_id ?? ''}
                                onChange={(event) =>
                                  setInoveDrafts((prev) => ({
                                    ...prev,
                                    [school.id]: event.target.value,
                                  }))
                                }
                                placeholder="Id da instituição"
                              />
                              <button
                                type="submit"
                                className="rounded-lg bg-chameleon-dark px-3 py-1 text-sm font-semibold text-white"
                              >
                                Salvar
                              </button>
                              {school.inove_last_sync_at && (
                                <span className="text-xs text-slate-500">
                                  Última atualização do inove4us:{' '}
                                  {new Date(school.inove_last_sync_at).toLocaleString('pt-BR')}
                                </span>
                              )}
                            </form>
                          </li>
                        ))}
                    </ul>
                  )}
                </article>

                <article className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
                  <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                    <div>
                      <h3 className="text-base font-bold text-slate-900">Unidades organizacionais</h3>
                      <p className="mt-0.5 text-sm text-slate-500">
                        {selected.units?.length || 0} unidades cadastradas nesta empresa
                      </p>
                    </div>
                    <button
                      type="button"
                      onClick={() => openCompany(selected)}
                      className="shrink-0 rounded-lg bg-chameleon-dark px-3 py-1.5 text-sm font-semibold text-white hover:bg-chameleon"
                    >
                      + Nova unidade
                    </button>
                  </div>
                  {selected.units?.length ? (
                    <div className="mt-4 grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
                      {selected.units.map((unit) => (
                        <div key={unit.id} className="rounded-2xl border border-slate-200 p-4">
                          <span className="inline-flex rounded-full bg-slate-100 px-2 py-0.5 text-[11px] font-semibold text-slate-600">
                            {unitTypeLabel(unit.unit_type)}
                          </span>
                          <p className="mt-2 text-sm font-bold text-slate-900">{unit.name}</p>
                          {unit.address && (
                            <p className="mt-1 text-xs text-slate-500">{unit.address}</p>
                          )}
                          <div className="mt-3 flex items-end justify-between gap-2 border-t border-slate-100 pt-3 text-xs text-slate-500">
                            <p>
                              {unit.responsible_name ? (
                                <>
                                  Responsável <strong className="text-slate-800">{unit.responsible_name}</strong>
                                </>
                              ) : (
                                'Sem responsável'
                              )}
                            </p>
                            <p className="shrink-0 text-right">{unit.operational_sites_total || 0} unidades operacionais</p>
                          </div>
                        </div>
                      ))}
                    </div>
                  ) : (
                    <div className="mt-4 rounded-xl border border-dashed border-slate-200 px-4 py-8 text-center">
                      <p className="text-sm text-slate-500">Nenhuma unidade organizacional cadastrada.</p>
                      <button
                        type="button"
                        onClick={() => openCompany(selected)}
                        className="mt-3 rounded-lg bg-chameleon-dark px-3 py-1.5 text-sm font-semibold text-white hover:bg-chameleon"
                      >
                        + Nova unidade
                      </button>
                    </div>
                  )}
                </article>
              </>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
