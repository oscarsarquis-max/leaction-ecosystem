import { useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { EmptyState, LoadingState } from '../components/operational/AsyncState';
import { StatusBadge } from '../components/operational/StatusBadge';
import { useOperationalSites } from '../hooks/useOperationalSites';
import {
  createOperationalSite,
  deleteOperationalSite,
  listGembaPoints,
  listOperationalUsers,
  syncOperationalSiteSatellite,
  syncOperationalSiteRoster,
  updateOperationalSite,
} from '../services/operationalApi';
import { listOrganizationalUnits } from '../services/organizationApi';
import { getSiteComplianceStatus } from '../services/complianceApi';
import {
  getIndustryLabels,
  INDUSTRY_TYPE_OPTIONS,
  isConstructionIndustry,
  operationalSectionTitles,
} from '../utils/industryLabels';

const EMPTY_SITE = {
  name: '',
  location: '',
  industry_type: 'Construcao',
  manager_id: '',
  organizational_unit_id: '',
  inove_instituicao_id: '',
  inove_last_sync_at: '',
};

function blankSiteForm(industryType = EMPTY_SITE.industry_type) {
  return { ...EMPTY_SITE, industry_type: industryType };
}

function GembaPointList({ label, points }) {
  return (
    <div className="mt-2 text-xs text-slate-600">
      <p className="font-semibold text-slate-700">{label}</p>
      {points.length === 0 ? (
        <p className="text-slate-400">Nenhum registro ainda.</p>
      ) : (
        <ul className="mt-1 space-y-0.5">
          {points.map((point) => (
            <li key={point.id}>
              {point.name}
              {' — '}
              {point.occurrences_7d} em 7 dias
              {point.open_kaizen ? ' — Kaizen aberto' : ''}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

function complianceTone(compliance) {
  if ((compliance?.pendentes || 0) > 0) return 'danger';
  if ((compliance?.atencao || 0) > 0) return 'warning';
  if ((compliance?.total_professionals || 0) > 0) return 'success';
  return 'neutral';
}

export default function OperationalSitesManager() {
  const { gemba } = useAuth();
  const {
    sites,
    loading,
    error: loadError,
    reload,
    labels: listLabels,
    allConstruction,
  } = useOperationalSites();
  const [managers, setManagers] = useState([]);
  const [organizationalUnits, setOrganizationalUnits] = useState([]);
  const [siteCompliance, setSiteCompliance] = useState({});
  const [gembaBySite, setGembaBySite] = useState({});
  const [error, setError] = useState('');
  const [message, setMessage] = useState('');
  const [siteForm, setSiteForm] = useState(() => blankSiteForm());
  const [editingSiteId, setEditingSiteId] = useState(null);
  const [sectorTouched, setSectorTouched] = useState(false);
  const [saving, setSaving] = useState(false);
  const pageTitle = operationalSectionTitles(listLabels, { construction: allConstruction })[
    '/operational/sites'
  ];

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const [usersRes, unitsRes] = await Promise.all([
          listOperationalUsers(),
          listOrganizationalUnits().catch(() => ({ units: [] })),
        ]);
        if (cancelled) return;
        setManagers(
          (usersRes.users || []).filter((u) => u.system_role === 'led' && u.is_active !== false),
        );
        setOrganizationalUnits(unitsRes.units || []);
      } catch (err) {
        if (!cancelled) setError(err.message || 'Erro ao carregar unidades operacionais.');
      }
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    if (editingSiteId || sectorTouched) return;
    const types = [...new Set(sites.map((site) => site.industry_type).filter(Boolean))];
    if (types.length !== 1) return;
    setSiteForm((prev) => {
      const draftBlank =
        !prev.name &&
        !prev.location &&
        !prev.manager_id &&
        !prev.organizational_unit_id &&
        !prev.inove_instituicao_id;
      if (!draftBlank || prev.industry_type === types[0]) return prev;
      return blankSiteForm(types[0]);
    });
  }, [sites, editingSiteId, sectorTouched]);

  useEffect(() => {
    let cancelled = false;
    const constructionSites = sites.filter((site) => isConstructionIndustry(site.industry_type));
    if (!constructionSites.length) {
      setSiteCompliance({});
      return undefined;
    }
    (async () => {
      const complianceEntries = await Promise.all(
        constructionSites.map(async (site) => {
          try {
            const status = await getSiteComplianceStatus(site.id);
            return [site.id, status];
          } catch {
            return [site.id, null];
          }
        }),
      );
      if (!cancelled) setSiteCompliance(Object.fromEntries(complianceEntries));
    })();
    return () => {
      cancelled = true;
    };
  }, [sites]);

  useEffect(() => {
    let cancelled = false;
    const pointSites = sites.filter((site) => site.gemba?.level === 'point');
    if (!pointSites.length) {
      setGembaBySite({});
      return undefined;
    }
    (async () => {
      const entries = await Promise.all(
        pointSites.map(async (site) => {
          try {
            const payload = await listGembaPoints(site.id);
            return [site.id, payload];
          } catch {
            return [site.id, null];
          }
        }),
      );
      if (!cancelled) setGembaBySite(Object.fromEntries(entries));
    })();
    return () => {
      cancelled = true;
    };
  }, [sites]);

  const formLabels = useMemo(
    () => getIndustryLabels(siteForm.industry_type),
    [siteForm.industry_type],
  );
  const unitNameById = useMemo(() => {
    const map = {};
    for (const u of organizationalUnits) map[u.id] = u.name;
    return map;
  }, [organizationalUnits]);

  async function handleSaveSite(e) {
    e.preventDefault();
    setSaving(true);
    setError('');
    setMessage('');
    try {
      const payload = {
        ...siteForm,
        manager_id: siteForm.manager_id || null,
        organizational_unit_id: siteForm.organizational_unit_id || null,
      };
      delete payload.inove_last_sync_at;
      const labels = getIndustryLabels(payload.industry_type);
      if (editingSiteId) {
        await updateOperationalSite(editingSiteId, payload);
        setMessage(`${labels.unit} atualizado(a).`);
      } else {
        const res = await createOperationalSite(payload);
        if (res.site?.sync_warning) {
          setMessage(res.site.sync_warning);
        } else if (
          res.site?.satellite_site_id &&
          isConstructionIndustry(payload.industry_type)
        ) {
          setMessage(`${labels.unit} criado(a) e sincronizado(a) com o Diário de Obra.`);
        } else {
          setMessage(`${labels.unit} criado(a) com sucesso.`);
        }
      }
      await reload();
      closeEditor();
    } catch (err) {
      setError(err.message || 'Erro ao salvar unidade.');
    } finally {
      setSaving(false);
    }
  }

  function closeEditor() {
    setEditingSiteId(null);
    setSectorTouched(false);
    setSiteForm(blankSiteForm());
  }

  async function handleDeactivateSite(site) {
    const labels = getIndustryLabels(site?.industry_type);
    if (!window.confirm(`Desativar este(a) ${labels.unit.toLowerCase()}?`)) return;
    try {
      await deleteOperationalSite(site.id);
      setMessage(`${labels.unit} desativado(a).`);
      await reload();
    } catch (err) {
      setError(err.message || `Erro ao desativar ${labels.unit.toLowerCase()}.`);
    }
  }

  async function handleSyncSatellite(siteId) {
    setSaving(true);
    setError('');
    setMessage('');
    try {
      const res = await syncOperationalSiteSatellite(siteId);
      setMessage(res.site?.message || 'Sincronização concluída.');
      await reload();
    } catch (err) {
      const site = sites.find((item) => item.id === siteId);
      setError(
        err.message ||
          (isConstructionIndustry(site?.industry_type)
            ? 'Falha ao sincronizar com o Diário de Obra.'
            : 'Falha ao sincronizar a unidade.'),
      );
      await reload();
    } finally {
      setSaving(false);
    }
  }

  async function handleSyncRoster(siteId) {
    setSaving(true);
    setError('');
    setMessage('');
    try {
      const site = sites.find((item) => item.id === siteId);
      const siteLabels = getIndustryLabels(site?.industry_type);
      const res = await syncOperationalSiteRoster(siteId);
      const count = res.roster_count ?? 0;
      setMessage(
        count
          ? `Equipe sincronizada com o Diário (${count} pessoa(s) no roster).`
          : `Equipe sincronizada — nenhum profissional de campo vinculado a este(a) ${siteLabels.unit.toLowerCase()}.`,
      );
      await reload();
    } catch (err) {
      const site = sites.find((item) => item.id === siteId);
      setError(
        err.message ||
          (isConstructionIndustry(site?.industry_type)
            ? 'Falha ao sincronizar equipe com o Diário de Obra.'
            : 'Falha ao sincronizar a equipe.'),
      );
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <header>
        <h1 className="text-2xl font-bold text-slate-900">{pageTitle}</h1>
        <p className="mt-1 text-sm text-slate-600">
          Cadastre e mantenha {listLabels.unitPlural.toLowerCase()} do tenant. Os rótulos
          adaptam-se ao setor de cada unidade.
        </p>
      </header>

      {(error || loadError) && (
        <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">
          {error || loadError}
        </div>
      )}
      {message && (
        <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">
          {message}
        </div>
      )}

      {loading ? (
        <LoadingState>Carregando {listLabels.unitPlural.toLowerCase()}…</LoadingState>
      ) : (
        <div className="grid gap-6 lg:grid-cols-2">
          <form
            onSubmit={handleSaveSite}
            className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm"
          >
            <h2 className="text-lg font-semibold text-slate-900">
              {editingSiteId ? `Editar ${formLabels.unit}` : `Novo(a) ${formLabels.unit}`}
            </h2>
            <div className="mt-4 space-y-3">
              <label className="block text-sm">
                <span className="font-medium text-slate-700">Setor (indústria)</span>
                <select
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2"
                  value={siteForm.industry_type}
                  onChange={(e) => {
                    setSectorTouched(true);
                    setSiteForm({ ...siteForm, industry_type: e.target.value });
                  }}
                >
                  {INDUSTRY_TYPE_OPTIONS.map((opt) => (
                    <option key={opt.value} value={opt.value}>
                      {opt.label}
                    </option>
                  ))}
                </select>
                <span className="mt-1 block text-xs text-slate-500">
                  Define os rótulos da interface (ex.: Canteiro, Loja, Squad).
                </span>
              </label>
              <label className="block text-sm">
                <span className="font-medium text-slate-700">{formLabels.nameColumn}</span>
                <input
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2"
                  value={siteForm.name}
                  onChange={(e) => setSiteForm({ ...siteForm, name: e.target.value })}
                  required
                  placeholder={`Ex.: ${formLabels.unit} Centro`}
                />
              </label>
              <label className="block text-sm">
                <span className="font-medium text-slate-700">Localização</span>
                <input
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2"
                  value={siteForm.location}
                  onChange={(e) => setSiteForm({ ...siteForm, location: e.target.value })}
                />
              </label>
              <label className="block text-sm">
                <span className="font-medium text-slate-700">{formLabels.manager}</span>
                <select
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2"
                  value={siteForm.manager_id}
                  onChange={(e) => setSiteForm({ ...siteForm, manager_id: e.target.value })}
                >
                  <option value="">— Não definido —</option>
                  {managers.map((u) => (
                    <option key={u.user_id} value={u.user_id}>
                      {u.name}
                    </option>
                  ))}
                </select>
              </label>
              <label className="block text-sm">
                <span className="font-medium text-slate-700">Unidade organizacional / Filial</span>
                <select
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2"
                  value={siteForm.organizational_unit_id}
                  onChange={(e) =>
                    setSiteForm({ ...siteForm, organizational_unit_id: e.target.value })
                  }
                >
                  <option value="">— Nenhuma —</option>
                  {organizationalUnits
                    .filter(
                      (u) =>
                        u.is_active !== false ||
                        u.id === siteForm.organizational_unit_id,
                    )
                    .map((u) => (
                      <option key={u.id} value={u.id}>
                        {u.name} ({u.unit_type})
                        {u.is_active === false ? ' — inativa' : ''}
                      </option>
                    ))}
                </select>
                <span className="mt-1 block text-xs text-slate-500">
                  Opcional. Cadastre filiais em Cadastro Organizacional.
                </span>
              </label>
              {(gemba?.planning_view === 'semana_escola' ||
                sites.some((site) => site.gemba?.planning_view === 'semana_escola')) && (
                <label className="block text-sm">
                  <span className="font-medium text-slate-700">Conectar ao inove4us</span>
                  <input
                    className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2"
                    value={siteForm.inove_instituicao_id}
                    onChange={(e) =>
                      setSiteForm({ ...siteForm, inove_instituicao_id: e.target.value })
                    }
                    placeholder="Id da instituição no inove4us"
                  />
                  <span className="mt-1 block text-xs text-slate-500">
                    Ao salvar, as pendências dessa instituição entram na escola. Apagar o id desliga novos eventos; o histórico fica.
                  </span>
                  {siteForm.inove_last_sync_at && (
                    <span className="mt-1 block text-xs text-slate-600">
                      Última atualização do inove4us: {new Date(siteForm.inove_last_sync_at).toLocaleString('pt-BR')}
                    </span>
                  )}
                </label>
              )}
            </div>
            <div className="mt-4 flex gap-2">
              <button
                type="submit"
                disabled={saving}
                className="rounded-lg bg-chameleon px-4 py-2 text-sm font-semibold text-white hover:bg-chameleon-dark disabled:opacity-60"
              >
                {saving
                  ? 'Salvando…'
                  : editingSiteId
                    ? 'Atualizar'
                    : `Criar ${formLabels.unit.toLowerCase()}`}
              </button>
              {editingSiteId && (
                <button
                  type="button"
                  className="rounded-lg border border-slate-300 px-4 py-2 text-sm"
                  onClick={closeEditor}
                >
                  Cancelar
                </button>
              )}
            </div>
          </form>

          <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
            <h2 className="text-lg font-semibold text-slate-900">
              {listLabels.unitPlural} cadastrado(a)s
            </h2>
            <div className="mt-3 overflow-x-auto">
              <table className="w-full min-w-[420px] text-left text-sm">
                <thead>
                  <tr className="border-b border-slate-200 text-xs uppercase tracking-wide text-slate-500">
                    <th className="px-1 py-2 font-semibold">{listLabels.nameColumn}</th>
                    <th className="px-1 py-2 font-semibold">Filial</th>
                    <th className="px-1 py-2 font-semibold">Equipe apta</th>
                    <th className="px-1 py-2 font-semibold">Setor</th>
                    <th className="px-1 py-2 font-semibold">Status</th>
                    <th className="px-1 py-2 font-semibold text-right">Ações</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {sites.length === 0 && (
                    <tr>
                      <td colSpan={6} className="px-1 py-4">
                        <EmptyState compact>
                          Nenhum(a) {listLabels.unit.toLowerCase()} cadastrado(a).
                        </EmptyState>
                      </td>
                    </tr>
                  )}
                  {sites.map((site) => {
                    const siteLabels = getIndustryLabels(site.industry_type);
                    const compliance = siteCompliance[site.id];
                    const complianceBadge = compliance
                      ? `${compliance.aptos ?? 0}/${compliance.total_professionals ?? 0}`
                      : null;
                    return (
                      <tr key={site.id}>
                        <td className="px-1 py-3 align-top">
                          <Link
                            to={`/operational/planning?siteId=${site.id}`}
                            className="font-medium text-slate-900 hover:underline"
                          >
                            {site.name}
                          </Link>
                          {site.location && (
                            <p className="text-xs text-slate-500">{site.location}</p>
                          )}
                          {site.gemba?.level === 'point' && (
                            <GembaPointList
                              label={site.gemba.point_label_plural || 'Pontos'}
                              points={gembaBySite[site.id]?.points || []}
                            />
                          )}
                          <Link
                            to={`/operational/reports?siteId=${site.id}`}
                            className="mt-0.5 block text-xs font-medium text-chameleon-dark hover:underline"
                          >
                            Relatórios
                          </Link>
                        </td>
                        <td className="px-1 py-3 align-top text-xs text-slate-600">
                          {site.organizational_unit_id
                            ? unitNameById[site.organizational_unit_id] || '—'
                            : '—'}
                        </td>
                        <td className="px-1 py-3 align-top text-xs">
                          {complianceBadge ? (
                            <StatusBadge tone={complianceTone(compliance)} variant="pill">
                              {complianceBadge}
                            </StatusBadge>
                          ) : (
                            <span className="text-slate-400">—</span>
                          )}
                        </td>
                        <td className="px-1 py-3 align-top text-xs text-slate-600">
                          {siteLabels.unit}
                        </td>
                        <td className="px-1 py-3 align-top text-xs">
                          {site.satellite_site_id ? (
                            <span className="text-emerald-700">
                              Satélite ({String(site.satellite_site_id).slice(0, 8)}…)
                            </span>
                          ) : String(site.industry_type || '')
                              .toLowerCase()
                              .startsWith('constr') ? (
                            <span className="text-amber-700">Pendente sync</span>
                          ) : (
                            <span className="text-slate-500">Hub only</span>
                          )}
                        </td>
                        <td className="px-1 py-3 align-top">
                          <div className="flex flex-col items-end gap-1">
                            <button
                              type="button"
                              className="text-xs font-medium text-chameleon-dark hover:underline"
                              onClick={() => {
                                setSectorTouched(false);
                                setEditingSiteId(site.id);
                                setSiteForm({
                                  name: site.name,
                                  location: site.location || '',
                                  industry_type: site.industry_type,
                                  manager_id: site.manager_id || '',
                                  organizational_unit_id: site.organizational_unit_id || '',
                                  inove_instituicao_id: site.inove_instituicao_id || '',
                                  inove_last_sync_at: site.inove_last_sync_at || '',
                                });
                              }}
                            >
                              Editar
                            </button>
                            {!site.satellite_site_id &&
                              String(site.industry_type || '')
                                .toLowerCase()
                                .startsWith('constr') && (
                                <button
                                  type="button"
                                  className="text-xs font-medium text-sky-700 hover:underline"
                                  disabled={saving}
                                  onClick={() => handleSyncSatellite(site.id)}
                                >
                                  Sincronizar satélite
                                </button>
                              )}
                            {site.satellite_site_id &&
                              String(site.industry_type || '')
                                .toLowerCase()
                                .startsWith('constr') && (
                                <button
                                  type="button"
                                  className="text-xs font-medium text-sky-700 hover:underline"
                                  disabled={saving}
                                  onClick={() => handleSyncRoster(site.id)}
                                >
                                  Sincronizar equipe
                                </button>
                              )}
                            <button
                              type="button"
                              className="text-xs font-medium text-red-600 hover:underline"
                              onClick={() => handleDeactivateSite(site)}
                            >
                              Desativar
                            </button>
                          </div>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
