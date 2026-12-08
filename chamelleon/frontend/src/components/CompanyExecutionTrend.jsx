import {
  Chart as ChartJS,
  CategoryScale,
  LinearScale,
  PointElement,
  LineElement,
  Tooltip,
  Legend,
} from 'chart.js';
import { Line } from 'react-chartjs-2';
import { DIAG_CHART } from '../utils/diagChartConfig';

ChartJS.register(CategoryScale, LinearScale, PointElement, LineElement, Tooltip, Legend);

function formatDay(iso) {
  if (!iso) return '—';
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return '—';
  return date.toLocaleDateString('pt-BR', { day: '2-digit', month: 'short', year: 'numeric' });
}

export function executionPoints(execution = []) {
  return (execution || []).filter((point) => point?.at);
}

export default function CompanyExecutionTrend({ execution = [], expanded = false, started = false }) {
  const points = executionPoints(execution);
  if (!started) {
    return <p className="text-sm text-slate-500">Roadmap ainda não iniciado.</p>;
  }
  if (points.length < 2) {
    if (points.length === 1) {
      const done = points[0].sprints_concluidas || 0;
      const tasks = points[0].atividades_concluidas || 0;
      return (
        <p className="text-sm text-slate-500">
          {done} {done === 1 ? 'sprint concluída' : 'sprints concluídas'} e {tasks}{' '}
          {tasks === 1 ? 'atividade concluída' : 'atividades concluídas'} em{' '}
          {formatDay(points[0].at)}. Sem histórico suficiente para uma curva.
        </p>
      );
    }
    return (
      <p className="text-sm text-slate-500">
        Nenhuma sprint concluída ainda. A curva aparece quando houver conclusões.
      </p>
    );
  }

  const labels = points.map((point) => formatDay(point.at));
  const datasets = [
    {
      label: 'Sprints concluídas',
      data: points.map((point) => point.sprints_concluidas || 0),
      borderColor: DIAG_CHART.ambicao.border,
      backgroundColor: DIAG_CHART.ambicao.bg,
      pointBackgroundColor: DIAG_CHART.ambicao.point,
      pointRadius: points.length > 8 ? 2 : 3,
      borderWidth: 2,
      tension: 0.25,
    },
  ];
  if (points.some((point) => (point.atividades_concluidas || 0) > 0)) {
    datasets.push({
      label: 'Atividades concluídas',
      data: points.map((point) => point.atividades_concluidas || 0),
      borderColor: DIAG_CHART.setorial.border,
      backgroundColor: DIAG_CHART.setorial.bg,
      pointBackgroundColor: DIAG_CHART.setorial.point,
      pointRadius: points.length > 8 ? 2 : 3,
      borderWidth: 2,
      tension: 0.25,
    });
  }

  const options = {
    responsive: true,
    maintainAspectRatio: false,
    animation: false,
    plugins: {
      legend: { display: expanded },
      tooltip: {
        callbacks: {
          label(context) {
            const value = context.parsed.y;
            return `${context.dataset.label}: ${value}`;
          },
        },
      },
    },
    scales: expanded
      ? {
          x: {
            ticks: { font: DIAG_CHART.font, color: DIAG_CHART.tick, maxRotation: 0 },
            grid: { display: false },
          },
          y: {
            beginAtZero: true,
            ticks: {
              font: DIAG_CHART.font,
              color: DIAG_CHART.tick,
              precision: 0,
            },
            grid: { color: DIAG_CHART.grid },
          },
        }
      : {
          x: { display: false },
          y: { display: false, beginAtZero: true },
        },
  };

  return (
    <div className={expanded ? 'h-52' : 'h-16'}>
      <Line data={{ labels, datasets }} options={options} />
    </div>
  );
}
