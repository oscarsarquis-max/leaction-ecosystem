import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { EmptyState, LoadingState } from '../components/operational/AsyncState';
import OccurrencesCharts from '../components/operational/OccurrencesCharts';
import RdoDetailsModal from '../components/operational/RdoDetailsModal';
import SiteSelect from '../components/operational/SiteSelect';
import { StatTile, StatusBadge, ToneCard, statusTone } from '../components/operational/StatusBadge';
import { useOperationalSites } from '../hooks/useOperationalSites';
import {
  getOperationalReportsSummary,
  listOperationalReports,
  reopenOperationalDay,
} from '../services/operationalApi';
import {
  getIndustryLabels,
  getLabelsFromSites,
  industryDisplayName,
  isConstructionIndustry,
  operationalSectionTitles,
} from '../utils/industryLabels';
import { getImpedimentTags, getReportDate } from '../utils/rdoReportUtils';

function reportSiteId(report) {
  return report?.operational_site_id || report?.site_id || '';
}

function ReportCard({ report, onOpenDetails }) {
  const tone = statusTone(report);
  const labels = getIndustryLabels(report.industry_type);
  const impedimentTags = getImpedimentTags(report);
  const reportDate = getReportDate(report);

  const siteId = reportSiteId(report);

  return (
    <ToneCard tone={tone}>
      <div className="flex items-start justify-between gap-3">
        <div className="flex min-w-0 flex-1 items-start gap-3">
          <StatusBadge tone={tone} className="mt-1.5" />
          <div className="min-w-0">
            <p className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">
              {reportDate}
            </p>
            <p className="mt-1 text-[11px] font-semibold uppercase tracking-wide text-slate-500">
              {labels.unit}
            </p>
            <h3 className="font-semibold text-slate-900">
              {siteId ? (
                <Link to={`/operational/planning?siteId=${siteId}`} className="hover:underline">
                  {report.site_name}
                </Link>
              ) : (
                report.site_name
              )}
            </h3>
            {siteId && (
              <Link
                to={`/operational/reports?siteId=${siteId}`}
                className="text-xs font-medium text-chameleon-dark hover:underline"
              >
                Consolidado desta unidade
              </Link>
            )}
            {report.site_location && (
              <p className="text-xs text-slate-600">{report.site_location}</p>
            )}
            <p className="mt-2 text-sm text-slate-700">
              {report.pending &&
                (isConstructionIndustry(report.industry_type)
                  ? `Sem RDO assinado neste(a) ${labels.unit.toLowerCase()}.`
                  : `Sem relatório assinado neste(a) ${labels.unit.toLowerCase()}.`)}
              {!report.pending && report.goal_achieved === true && 'Meta atingida no Gemba.'}
              {!report.pending && report.goal_achieved === false && 'Meta não atingida.'}
              {!report.pending && report.goal_achieved == null && 'Daily sem resposta de meta.'}
            </p>
            {report.sprint_daily_goal && (
              <p className="mt-2 text-xs text-slate-600">
                <span className="font-medium">Meta:</span> {report.sprint_daily_goal}
              </p>
            )}
            {impedimentTags.length > 0 && (
              <div className="mt-3 flex flex-wrap gap-1.5">
                {impedimentTags.map((tag) => (
                  <StatusBadge key={tag.id} tone={tag.tone || 'warning'} variant="pill">
                    {tag.label}
                  </StatusBadge>
                ))}
              </div>
            )}
          </div>
        </div>
      </div>
      {!report.pending && (
        <div className="mt-4 flex flex-wrap gap-2">
          <button
            type="button"
            className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-800 hover:bg-slate-50"
            onClick={() => onOpenDetails(report)}
          >
            Ver Relatório Completo
          </button>
        </div>
      )}
    </ToneCard>
  );
}

function DailyFarolTab({ reportDate, setReportDate, reports, loading, error, onOpenDetails, onReload }) {
  const [reopeningKey, setReopeningKey] = useState('');
  const [reopenMessage, setReopenMessage] = useState('');

  async function handleReopen(report) {
    const siteId = report.operational_site_id || report.site_id;
    if (!siteId) return;
    const key = `${siteId}-${reportDate}`;
    const diaryLabel = isConstructionIndustry(report.industry_type) ? 'o RDO' : 'o relatório';
    if (!window.confirm(`Reabrir o dia ${reportDate} em ${report.site_name}? O executor poderá editar ${diaryLabel} novamente.`)) {
      return;
    }
    setReopeningKey(key);
    setReopenMessage('');
    try {
      await reopenOperationalDay({ siteId, date: reportDate });
      setReopenMessage(`Dia reaberto em ${report.site_name}.`);
      onReload?.();
    } catch (err) {
      setReopenMessage(err.message || 'Não foi possível reabrir o dia.');
    } finally {
      setReopeningKey('');
    }
  }

  const listLabels = useMemo(
    () => getLabelsFromSites(reports.map((r) => ({ industry_type: r.industry_type }))),
    [reports],
  );

  const stats = {
    success: reports.filter((r) => r.goal_achieved === true).length,
    danger: reports.filter((r) => r.goal_achieved === false).length,
    pending: reports.filter((r) => r.pending).length,
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <p className="text-sm text-slate-600">
          Farol consolidado {listLabels.unitArticle === 'a' ? 'das' : 'dos'}{' '}
          {listLabels.unitPlural.toLowerCase()} no dia selecionado.
        </p>
        <label className="block text-sm">
          <span className="font-medium text-slate-700">Data</span>
          <input
            type="date"
            className="mt-1 rounded-lg border border-slate-300 px-3 py-2"
            value={reportDate}
            onChange={(e) => setReportDate(e.target.value)}
          />
        </label>
      </div>

      {reopenMessage && (
        <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-900">
          {reopenMessage}
        </div>
      )}

      {error && (
        <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">
          {error}
        </div>
      )}

      <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white shadow-sm">
        <table className="w-full min-w-[520px] text-left text-sm">
          <thead>
            <tr className="border-b border-slate-200 bg-slate-50 text-xs uppercase tracking-wide text-slate-500">
              <th className="px-4 py-3 font-semibold">{listLabels.nameColumn}</th>
              <th className="px-4 py-3 font-semibold">Setor</th>
              <th className="px-4 py-3 font-semibold">Farol</th>
              <th className="px-4 py-3 font-semibold text-right">Ações</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {loading && (
              <tr>
                <td colSpan={4} className="px-4 py-6">
                  <LoadingState>Carregando farol…</LoadingState>
                </td>
              </tr>
            )}
            {!loading && reports.length === 0 && (
              <tr>
                <td colSpan={4} className="px-4 py-6">
                  <EmptyState compact>
                    Nenhum(a) {listLabels.unit.toLowerCase()} cadastrado(a).
                  </EmptyState>
                </td>
              </tr>
            )}
            {!loading && reports.map((report) => {
              const labels = getIndustryLabels(report.industry_type);
              const tone = statusTone(report);
              const farolLabel =
                tone === 'success'
                  ? 'Meta batida'
                  : tone === 'danger'
                    ? 'Meta perdida'
                    : tone === 'pending'
                      ? 'Sem relatório'
                      : 'Sem resposta';
              return (
                <tr
                  key={
                    report.id ||
                    `${report.operational_site_id || report.site_id}-${report.report_date}`
                  }
                >
                  <td className="px-4 py-3">
                    {reportSiteId(report) ? (
                      <Link
                        to={`/operational/planning?siteId=${reportSiteId(report)}`}
                        className="font-medium text-slate-900 hover:underline"
                      >
                        {report.site_name}
                      </Link>
                    ) : (
                      <p className="font-medium text-slate-900">{report.site_name}</p>
                    )}
                    <p className="text-xs text-slate-500">{labels.unit}</p>
                    {reportSiteId(report) && (
                      <Link
                        to={`/operational/reports?siteId=${reportSiteId(report)}`}
                        className="text-xs font-medium text-chameleon-dark hover:underline"
                      >
                        Consolidado
                      </Link>
                    )}
                  </td>
                  <td className="px-4 py-3 text-xs text-slate-600">
                    {industryDisplayName(report.industry_type)}
                  </td>
                  <td className="px-4 py-3">
                    <StatusBadge tone={tone}>{farolLabel}</StatusBadge>
                  </td>
                  <td className="px-4 py-3 text-right">
                    <div className="flex flex-wrap justify-end gap-2">
                      {!report.pending && (
                        <button
                          type="button"
                          className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
                          onClick={() => onOpenDetails(report)}
                        >
                          Ver relatório
                        </button>
                      )}
                      {!report.pending && (
                        <button
                          type="button"
                          disabled={reopeningKey === `${report.operational_site_id || report.site_id}-${reportDate}`}
                          className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-60"
                          onClick={() => handleReopen(report)}
                        >
                          {reopeningKey === `${report.operational_site_id || report.site_id}-${reportDate}`
                            ? 'Reabrindo…'
                            : 'Reabrir dia'}
                        </button>
                      )}
                    </div>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      <div className="grid grid-cols-3 gap-3">
        <StatTile tone="success" value={stats.success} label="Metas batidas" />
        <StatTile tone="danger" value={stats.danger} label="Metas perdidas" />
        <StatTile tone="pending" value={stats.pending} label="Sem relatório" />
      </div>

      {!loading && reports.length > 0 && (
        <div className="grid gap-4 sm:grid-cols-2">
          {reports.map((report) => (
            <ReportCard
              key={`card-${report.id || report.operational_site_id || report.site_id}-${report.report_date}`}
              report={report}
              onOpenDetails={onOpenDetails}
            />
          ))}
        </div>
      )}
    </div>
  );
}

function ConsolidatedTab({
  startDate,
  endDate,
  siteId,
  sites,
  summary,
  loading,
  error,
  onStartDate,
  onEndDate,
  onSiteId,
  onReload,
  onOpenDetails,
  plannerLanguage,
}) {
  const listLabels = useMemo(() => getLabelsFromSites(sites), [sites]);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end gap-4">
        <label className="block text-sm">
          <span className="font-medium text-slate-700">De</span>
          <input
            type="date"
            className="mt-1 block rounded-lg border border-slate-300 px-3 py-2"
            value={startDate}
            onChange={(e) => onStartDate(e.target.value)}
          />
        </label>
        <label className="block text-sm">
          <span className="font-medium text-slate-700">Até</span>
          <input
            type="date"
            className="mt-1 block rounded-lg border border-slate-300 px-3 py-2"
            value={endDate}
            onChange={(e) => onEndDate(e.target.value)}
          />
        </label>
        <label className="block min-w-[200px] flex-1 text-sm">
          <span className="font-medium text-slate-700">{listLabels.unit}</span>
          <SiteSelect
            sites={sites}
            value={siteId}
            labels={listLabels}
            allowAll
            onChange={onSiteId}
          />
        </label>
        <button
          type="button"
          className="rounded-lg bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-800"
          onClick={onReload}
        >
          Atualizar
        </button>
      </div>

      {error && (
        <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">
          {error}
        </div>
      )}

      {loading && <LoadingState>Carregando consolidado…</LoadingState>}

      {!loading && summary && (
        <>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <StatTile
              tone="neutral"
              value={summary.total_days_planned ?? 0}
              label="Dias planejados / reportados"
            />
            <StatTile
              tone="success"
              value={summary.total_goals_achieved ?? 0}
              label="Metas atingidas"
            />
            <StatTile tone="info" value={`${summary.success_rate ?? 0}%`} label="Taxa de sucesso" />
            <StatTile
              tone="accent"
              value={`${summary.ppc ?? 0}%`}
              label={
                plannerLanguage
                  ? `PPC (${summary.total_commitments_completed ?? 0}/${summary.total_commitments_promised ?? 0} compromissos)`
                  : `Cumprimento do plano (${summary.total_commitments_completed ?? 0}/${summary.total_commitments_promised ?? 0} compromissos)`
              }
            />
          </div>

          <section className="space-y-4">
            <div>
              <h2 className="text-base font-semibold text-slate-900">Dashboard de ocorrências</h2>
              <p className="mt-1 text-sm text-slate-600">
                Visão gráfica das falhas e alertas reportados no período.
              </p>
            </div>
            <OccurrencesCharts
              occurrencesByType={summary.occurrences_by_type || []}
              occurrencesOverTime={summary.occurrences_over_time || []}
            />
          </section>

          <section className="space-y-4">
            <div>
              <h2 className="text-base font-semibold text-slate-900">
                {plannerLanguage
                  ? 'Restrições de planejamento (Last Planner)'
                  : 'Restrições de planejamento'}
              </h2>
              <p className="mt-1 text-sm text-slate-600">
                {plannerLanguage
                  ? 'Bloqueios categorizados que impediram compromissos — material, mão de obra, equipamento, frente de trabalho.'
                  : 'Bloqueios categorizados que impediram os compromissos do período.'}
              </p>
            </div>
            <OccurrencesCharts
              occurrencesByType={summary.restrictions_by_category || []}
              occurrencesOverTime={summary.restrictions_over_time || []}
              typeTitle="Restrições por categoria"
              typeSubtitle="Distribuição das restrições registradas no período."
              timeTitle="Restrições ao longo do tempo"
              timeSubtitle="Volume diário de restrições categorizadas."
              emptyMessage="Nenhuma restrição categorizada no período selecionado."
            />
          </section>

          <section>
            <h2 className="text-base font-semibold text-slate-900">Impeditivos consolidados</h2>
            <p className="mt-1 text-sm text-slate-600">
              Dias em que a meta não foi atingida no período selecionado.
            </p>

            <div className="mt-4 space-y-3">
              {(summary.consolidated_impediments || []).length === 0 && (
                <EmptyState>Nenhum impeditivo no período.</EmptyState>
              )}
              {(summary.consolidated_impediments || []).map((item) => {
                const labels = getIndustryLabels(item.industry_type);
                return (
                  <article
                    key={item.id}
                    className="rounded-xl border border-red-200 bg-red-50/40 p-4 shadow-sm"
                  >
                    <div className="flex flex-wrap items-start justify-between gap-3">
                      <div>
                        <p className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">
                          {labels.unit} · {item.date}
                        </p>
                        <h3 className="font-semibold text-slate-900">
                          {reportSiteId(item) ? (
                            <Link
                              to={`/operational/planning?siteId=${reportSiteId(item)}`}
                              className="hover:underline"
                            >
                              {item.site_name}
                            </Link>
                          ) : (
                            item.site_name
                          )}
                        </h3>
                        {item.sprint_daily_goal && (
                          <p className="mt-1 text-xs text-slate-600">
                            Meta: {item.sprint_daily_goal}
                          </p>
                        )}
                        {item.restrictions?.length > 0 && (
                          <div className="mt-2 flex flex-wrap gap-1.5">
                            {item.restrictions.map((restr, idx) => (
                              <StatusBadge
                                key={`${item.id}-r-${idx}-${restr.category}`}
                                tone="warning"
                                variant="pill"
                              >
                                <span title={restr.title || restr.category}>{restr.category}</span>
                              </StatusBadge>
                            ))}
                          </div>
                        )}
                      </div>
                      <button
                        type="button"
                        className="rounded-lg border border-red-200 bg-white px-3 py-1.5 text-xs font-medium text-red-700 hover:bg-red-50"
                        onClick={() => onOpenDetails(item)}
                      >
                        Ver relatório completo
                      </button>
                    </div>
                    <p className="mt-3 line-clamp-2 text-sm text-slate-700">
                      {item.impediment_details || 'Sem detalhes registrados.'}
                    </p>
                  </article>
                );
              })}
            </div>
          </section>
        </>
      )}
    </div>
  );
}

function defaultRange() {
  const end = new Date();
  const start = new Date();
  start.setDate(end.getDate() - 6);
  return {
    start: start.toISOString().slice(0, 10),
    end: end.toISOString().slice(0, 10),
  };
}

export default function OperationalReports() {
  const [searchParams, setSearchParams] = useSearchParams();
  const siteIdParam = searchParams.get('siteId') || '';
  const { sites, labels, allConstruction } = useOperationalSites();
  const [activeTab, setActiveTab] = useState(() => (siteIdParam ? 'consolidated' : 'daily'));
  const [reportDate, setReportDate] = useState(() => new Date().toISOString().slice(0, 10));
  const [reports, setReports] = useState([]);
  const [dailyLoading, setDailyLoading] = useState(true);
  const [dailyError, setDailyError] = useState('');
  const [selected, setSelected] = useState(null);

  const range = useMemo(() => defaultRange(), []);
  const [startDate, setStartDate] = useState(range.start);
  const [endDate, setEndDate] = useState(range.end);
  const [siteId, setSiteId] = useState(siteIdParam);
  const [summary, setSummary] = useState(null);
  const [summaryLoading, setSummaryLoading] = useState(false);
  const [summaryError, setSummaryError] = useState('');
  const pageTitle = operationalSectionTitles(labels, { construction: allConstruction })[
    '/operational/reports'
  ];
  const pluralArticle = labels.unitArticle === 'a' ? 'das' : 'dos';

  const loadDaily = useCallback(async () => {
    setDailyLoading(true);
    setDailyError('');
    try {
      const data = await listOperationalReports(reportDate);
      setReports(data.reports || []);
    } catch (err) {
      setDailyError(err.message || 'Erro ao carregar farol operacional.');
      setReports([]);
    } finally {
      setDailyLoading(false);
    }
  }, [reportDate]);

  const loadSummary = useCallback(async () => {
    setSummaryLoading(true);
    setSummaryError('');
    try {
      const data = await getOperationalReportsSummary({
        startDate,
        endDate,
        siteId: siteId || undefined,
      });
      setSummary(data);
    } catch (err) {
      setSummaryError(err.message || 'Erro ao carregar relatório consolidado.');
      setSummary(null);
    } finally {
      setSummaryLoading(false);
    }
  }, [startDate, endDate, siteId]);

  useEffect(() => {
    loadDaily();
  }, [loadDaily]);

  const appliedSiteParam = useRef(undefined);
  useEffect(() => {
    const paramChanged = appliedSiteParam.current !== siteIdParam;
    appliedSiteParam.current = siteIdParam;
    if (siteIdParam && !sites.length) return;
    const known = !siteIdParam || sites.some((site) => site.id === siteIdParam);
    if (siteIdParam && !known) {
      const params = new URLSearchParams(searchParams);
      params.delete('siteId');
      setSearchParams(params, { replace: true });
      setSiteId('');
      return;
    }
    setSiteId(siteIdParam);
    if (paramChanged && siteIdParam) setActiveTab('consolidated');
  }, [siteIdParam, sites, searchParams, setSearchParams]);

  useEffect(() => {
    if (activeTab === 'consolidated') {
      loadSummary();
    }
  }, [activeTab, loadSummary]);

  function handleSiteId(nextId) {
    setSiteId(nextId);
    const params = new URLSearchParams(searchParams);
    if (nextId) params.set('siteId', nextId);
    else params.delete('siteId');
    setSearchParams(params, { replace: true });
  }

  const selectedSite = sites.find((site) => site.id === siteId);
  const plannerLanguage = selectedSite
    ? isConstructionIndustry(selectedSite.industry_type)
    : allConstruction;

  const tabs = [
    { id: 'daily', label: 'Visão Diária (Farol)' },
    { id: 'consolidated', label: 'Relatório Consolidado' },
  ];

  return (
    <div className="mx-auto max-w-5xl space-y-6">
      <header>
        <h1 className="text-2xl font-bold text-slate-900">{pageTitle}</h1>
        <p className="mt-1 text-sm text-slate-600">
          Acompanhe o farol do dia e o desempenho consolidado {pluralArticle}{' '}
          {labels.unitPlural.toLowerCase()}.
        </p>
      </header>

      <div className="flex gap-1 border-b border-slate-200" role="tablist">
        {tabs.map((tab) => (
          <button
            key={tab.id}
            type="button"
            role="tab"
            aria-selected={activeTab === tab.id}
            className={`px-4 py-2.5 text-sm font-medium transition-colors ${
              activeTab === tab.id
                ? 'border-b-2 border-slate-900 text-slate-900'
                : 'text-slate-500 hover:text-slate-800'
            }`}
            onClick={() => setActiveTab(tab.id)}
          >
            {tab.label}
          </button>
        ))}
      </div>

      {activeTab === 'daily' && (
        <DailyFarolTab
          reportDate={reportDate}
          setReportDate={setReportDate}
          reports={reports}
          loading={dailyLoading}
          error={dailyError}
          onOpenDetails={setSelected}
          onReload={loadDaily}
        />
      )}

      {activeTab === 'consolidated' && (
        <ConsolidatedTab
          startDate={startDate}
          endDate={endDate}
          siteId={siteId}
          sites={sites}
          summary={summary}
          loading={summaryLoading}
          error={summaryError}
          onStartDate={setStartDate}
          onEndDate={setEndDate}
          onSiteId={handleSiteId}
          onReload={loadSummary}
          onOpenDetails={setSelected}
          plannerLanguage={plannerLanguage}
        />
      )}

      <RdoDetailsModal report={selected} onClose={() => setSelected(null)} />
    </div>
  );
}
