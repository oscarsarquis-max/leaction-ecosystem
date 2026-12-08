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

function finite(value) {
  const number = Number(value);
  return Number.isFinite(number) ? number : null;
}

function formatScore(value) {
  const number = finite(value);
  if (number == null) return '—';
  return number.toLocaleString('pt-BR', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

function formatDay(iso) {
  if (!iso) return '—';
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return '—';
  return date.toLocaleDateString('pt-BR', { day: '2-digit', month: 'short', year: 'numeric' });
}

export function scoredHistory(history = []) {
  return (history || [])
    .map((point) => ({
      ...point,
      score: finite(point.score_global),
      presente: finite(point.pgen_pres),
      futuro: finite(point.pgen_fut),
    }))
    .filter((point) => point.score != null);
}

function baseOptions({ sparkline }) {
  return {
    responsive: true,
    maintainAspectRatio: false,
    animation: false,
    plugins: {
      legend: { display: !sparkline },
      tooltip: {
        callbacks: {
          label(context) {
            return `${context.dataset.label}: ${formatScore(context.parsed.y)}`;
          },
        },
      },
    },
    scales: sparkline
      ? {
          x: { display: false },
          y: { display: false, min: 0, max: 5 },
        }
      : {
          x: {
            ticks: { font: DIAG_CHART.font, color: DIAG_CHART.tick, maxRotation: 0 },
            grid: { display: false },
          },
          y: {
            min: 0,
            max: 5,
            ticks: {
              font: DIAG_CHART.font,
              color: DIAG_CHART.tick,
              stepSize: 1,
              callback: (value) => formatScore(value),
            },
            grid: { color: DIAG_CHART.grid },
          },
        },
  };
}

function lineDataset(label, data, color) {
  return {
    label,
    data,
    borderColor: color.border,
    backgroundColor: color.bg,
    pointBackgroundColor: color.point,
    pointRadius: data.length > 8 ? 2 : 3,
    borderWidth: 2,
    tension: 0.25,
  };
}

export default function CompanyScoreTrend({ history = [], expanded = false }) {
  const points = scoredHistory(history);
  if (points.length < 2) {
    if (points.length === 1) {
      return (
        <p className="text-sm text-slate-500">
          Uma avaliação em {formatDay(points[0].created_at)}, score {formatScore(points[0].score)}.
          Sem histórico suficiente para uma tendência.
        </p>
      );
    }
    return (
      <p className="text-sm text-slate-500">Nenhuma avaliação com score. Sem histórico suficiente.</p>
    );
  }

  const labels = points.map((point) => formatDay(point.created_at));
  const datasets = [
    lineDataset(
      'Score',
      points.map((point) => point.score),
      DIAG_CHART.realidade,
    ),
  ];
  if (expanded && points.some((point) => point.futuro != null)) {
    datasets.push(
      lineDataset(
        'Ambição',
        points.map((point) => point.futuro),
        DIAG_CHART.ambicao,
      ),
    );
  }
  if (expanded && points.some((point) => point.presente != null)) {
    datasets.push(
      lineDataset(
        'Realidade',
        points.map((point) => point.presente),
        DIAG_CHART.setorial,
      ),
    );
  }

  return (
    <div className={expanded ? 'h-52' : 'h-16'}>
      <Line data={{ labels, datasets }} options={baseOptions({ sparkline: !expanded })} />
    </div>
  );
}
