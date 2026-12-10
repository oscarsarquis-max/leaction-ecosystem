import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import CompanyExecutionTrend, { executionPoints } from '../components/CompanyExecutionTrend';
import CompanyScoreTrend, { scoredHistory } from '../components/CompanyScoreTrend';
import { StatusBadge } from '../components/operational/StatusBadge';
import { getCompaniesOverview, setCompanyBenchmark } from '../services/api';
import { getIndustryLabels, INDUSTRY_TYPE_OPTIONS } from '../utils/industryLabels';

const FRAMEWORK_STATUS = {
  active: { label: 'Ativo', tone: 'success' },
  inactive: { label: 'Inativo', tone: 'pending' },
};

const ASSESSMENT_STATUS = {
  completed: { label: 'Concluído', tone: 'success' },
  in_progress: { label: 'Em andamento', tone: 'warning' },
  not_started: { label: 'Não iniciado', tone: 'pending' },
};

const SPRINT_STAGES = [
  ['Backlog', 'Backlog'],
  ['Kaizen_Entrada', 'Entrada Kaizen'],
  ['Planejada', 'Planejada'],
  ['Execucao', 'Em execução'],
  ['Concluida', 'Concluída'],
];

const ACTIVITY_STATUSES = [
  ['Backlog', 'Backlog'],
  ['Em_Andamento', 'Em andamento'],
  ['Concluida', 'Concluída'],
  ['Bloqueada', 'Bloqueada'],
];

function sectorLabel(industry) {
  if (!industry) return 'Setor não informado';
  const option = INDUSTRY_TYPE_OPTIONS.find((item) => item.value === industry);
  if (option) return option.label;
  const labels = getIndustryLabels(industry);
  if (!industry.includes(' ') && labels.unit !== 'Unidade Operacional') return labels.unit;
  return industry;
}

function formatWhen(iso) {
  if (!iso) return 'Sem atividade registrada';
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return 'Sem atividade registrada';
  return date.toLocaleString('pt-BR', { dateStyle: 'short', timeStyle: 'short' });
}

function CompanyCard({ company, onBenchmark }) {
  const [open, setOpen] = useState(false);
  const framework = FRAMEWORK_STATUS[company.framework_status] || {
    label: company.framework_status ? 'Sem vínculo ativo' : 'Sem framework',
    tone: 'pending',
  };
  const assessment = ASSESSMENT_STATUS[company.assessment?.status] || {
    label: 'Não iniciado',
    tone: 'pending',
  };
  const progress = company.assessment || { progress_pct: 0, answered: 0, total: 0 };
  const points = scoredHistory(company.history);
  const roadmap = company.roadmap || { started: false, sprints: {}, activities: {}, execution: [] };
  const execution = executionPoints(roadmap.execution);
  const canExpand = points.length >= 2 || execution.length >= 2;
  const builderTo = company.framework_id
    ? `/builder?framework=${encodeURIComponent(company.framework_id)}`
    : null;

  return (
    <article className="flex flex-col rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <h2 className="truncate text-lg font-semibold text-slate-900">{company.name}</h2>
          <p className="mt-0.5 text-sm text-slate-500">{sectorLabel(company.industry)}</p>
          {company.framework_name && (
            <p className="mt-0.5 truncate text-xs text-slate-400">{company.framework_name}</p>
          )}
        </div>
        <StatusBadge tone={framework.tone} variant="pill">
          {framework.label}
        </StatusBadge>
      </div>

      <dl className="mt-4 grid grid-cols-2 gap-3 text-sm">
        <div>
          <dt className="text-xs font-semibold uppercase tracking-wide text-slate-400">Assessment</dt>
          <dd className="mt-1">
            <StatusBadge tone={assessment.tone} variant="pill">
              {assessment.label}
            </StatusBadge>
          </dd>
        </div>
        <div>
          <dt className="text-xs font-semibold uppercase tracking-wide text-slate-400">
            Última atividade
          </dt>
          <dd className="mt-1 text-slate-700">{formatWhen(company.last_activity_at)}</dd>
        </div>
      </dl>

      <div className="mt-4">
        <div className="flex items-center justify-between text-xs text-slate-500">
          <span>
            {progress.total
              ? `${progress.answered} de ${progress.total} questões`
              : 'Questionário ainda sem catálogo'}
          </span>
          <span className="font-semibold text-slate-700">{Math.round(progress.progress_pct || 0)}%</span>
        </div>
        <div className="mt-1 h-2 overflow-hidden rounded-full bg-slate-100">
          <div
            className="h-full rounded-full bg-[#7c2d12]"
            style={{ width: `${Math.min(100, progress.progress_pct || 0)}%` }}
          />
        </div>
        {progress.cycle_framework_name && (
          <p className="mt-2 text-xs text-amber-800">
            Ciclo em andamento no framework anterior: {progress.cycle_framework_name}
          </p>
        )}
      </div>

      <div className="mt-4">
        <p className="text-xs font-semibold uppercase tracking-wide text-slate-400">Roadmap</p>
        {roadmap.started ? (
          <div className="mt-2 space-y-2">
            <ul className="flex flex-wrap gap-1.5">
              {SPRINT_STAGES.map(([key, label]) => (
                <li
                  key={key}
                  className="rounded-full bg-slate-100 px-2 py-0.5 text-xs text-slate-700"
                >
                  {label}: {roadmap.sprints?.[key] || 0}
                </li>
              ))}
            </ul>
            {(roadmap.activities?.total || 0) > 0 && (
              <div>
                <p className="text-xs text-slate-400">Atividades</p>
                <ul className="mt-1 flex flex-wrap gap-1.5">
                  {ACTIVITY_STATUSES.map(([key, label]) => (
                    <li
                      key={key}
                      className="rounded-full bg-amber-50 px-2 py-0.5 text-xs text-amber-900"
                    >
                      {label}: {roadmap.activities?.[key] || 0}
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </div>
        ) : (
          <p className="mt-2 text-sm text-slate-500">Roadmap ainda não iniciado.</p>
        )}
      </div>

      <div className="mt-4 grid gap-4 sm:grid-cols-2">
        <div>
          <p className="text-xs font-semibold uppercase tracking-wide text-slate-400">
            Evolução do score
          </p>
          <div className="mt-2">
            <CompanyScoreTrend history={company.history} expanded={open && points.length >= 2} />
          </div>
        </div>
        <div>
          <p className="text-xs font-semibold uppercase tracking-wide text-slate-400">
            Evolução da execução
          </p>
          <div className="mt-2">
            <CompanyExecutionTrend
              execution={roadmap.execution}
              started={roadmap.started}
              expanded={open && execution.length >= 2}
            />
          </div>
        </div>
      </div>

      <label className="mt-4 flex items-center gap-2 text-sm text-slate-700">
        <input
          type="checkbox"
          checked={company.include_in_benchmark !== false}
          onChange={(event) => onBenchmark(company.tenant_id, event.target.checked)}
        />
        Entra na referência do setor
      </label>

      <div className="mt-4 flex flex-wrap items-center gap-3">
        {canExpand && (
          <button
            type="button"
            className="text-sm font-semibold text-chameleon-dark hover:underline"
            onClick={() => setOpen((value) => !value)}
          >
            {open ? 'Recolher gráficos' : 'Ampliar evolução'}
          </button>
        )}
        {builderTo ? (
          <Link
            to={builderTo}
            className="text-sm font-semibold text-chameleon-dark hover:underline"
          >
            Abrir no Builder
          </Link>
        ) : (
          <span className="text-sm text-slate-400">Sem framework para abrir</span>
        )}
      </div>
    </article>
  );
}

export default function SysadminOverview() {
  const [companies, setCompanies] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  function onBenchmark(tenantId, include) {
    setCompanies((rows) =>
      rows.map((row) => (row.tenant_id === tenantId ? { ...row, include_in_benchmark: include } : row)),
    );
    setCompanyBenchmark(tenantId, include).catch((err) => {
      setCompanies((rows) =>
        rows.map((row) => (row.tenant_id === tenantId ? { ...row, include_in_benchmark: !include } : row)),
      );
      setError(err.message || 'Não foi possível atualizar a referência do setor.');
    });
  }

  useEffect(() => {
    let cancelled = false;
    getCompaniesOverview()
      .then((data) => {
        if (!cancelled) setCompanies(data.companies || []);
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

  return (
    <div className="space-y-6">
      <header>
        <p className="text-xs font-semibold uppercase tracking-wider text-chameleon">
          Sysadmin · Empresas
        </p>
        <h1 className="text-2xl font-bold text-slate-900">Visão consolidada</h1>
        <p className="mt-1 max-w-2xl text-sm text-slate-500">
          Cada empresa com o setor, o framework, o andamento do questionário, a tendência do
          score e a execução do roadmap.
        </p>
      </header>

      {error && (
        <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">
          {error}
        </div>
      )}

      {loading ? (
        <p className="text-sm text-slate-500">Carregando empresas…</p>
      ) : companies.length === 0 ? (
        <p className="rounded-xl border border-dashed border-slate-200 bg-white px-4 py-8 text-center text-sm text-slate-500">
          Nenhuma empresa cadastrada.
        </p>
      ) : (
        <div className="grid gap-4 xl:grid-cols-2">
          {companies.map((company) => (
            <CompanyCard key={company.tenant_id} company={company} onBenchmark={onBenchmark} />
          ))}
        </div>
      )}
    </div>
  );
}
