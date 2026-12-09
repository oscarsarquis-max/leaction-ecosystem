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

function baseOptions({ sparkline, points }) {
  return {
    responsive: true,
    maintainAspectRatio: false,
    animation: false,
    plugins: {
      legend: { display: !sparkline },
      tooltip: {
        callbacks: {
          label(context) {
            const score = `${context.dataset.label}: ${formatScore(context.parsed.y)}`;
            if (context.datasetIndex !== 0) return score;
            const point = points[context.dataIndex];
            const previous = points[context.dataIndex - 1];
            if (
              previous?.framework_id &&
              point?.framework_id &&
              previous.framework_id !== point.framework_id
            ) {
              return [
                score,
                `Framework mudou: ${previous.framework_name || '—'} → ${point.framework_name || '—'}`,
              ];
            }
            if (point?.framework_name) return [score, `Framework: ${point.framework_name}`];
            return score;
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

function sectorKey(value) {
  return String(value || '').trim().toLocaleLowerCase('pt-BR');
}

function shiftIndexes(points) {
  const indexes = [];
  points.forEach((point, index) => {
    const previous = points[index - 1];
    if (!previous) return;
    if (previous.framework_id && point.framework_id && previous.framework_id !== point.framework_id) {
      indexes.push(index);
    }
  });
  return indexes;
}

export function frameworkCaveat(points) {
  const shifts = shiftIndexes(points);
  if (!shifts.length) return '';
  const sectors = [];
  points.forEach((point) => {
    const label = point.framework_sector || point.framework_name || '';
    if (!label) return;
    if (!sectors.length || sectorKey(sectors[sectors.length - 1]) !== sectorKey(label)) {
      sectors.push(label);
    }
  });
  const distinctSectors = new Set(sectors.map(sectorKey));
  if (distinctSectors.size > 1) {
    return `Atenção: ciclos avaliados em frameworks de setores diferentes (${sectors.join(' → ')}). A comparação entre eles é apenas indicativa.`;
  }
  const sector = sectors[0] || 'setor';
  return `Ciclos avaliados em versões diferentes do framework de ${sector}. A comparação é indicativa.`;
}

function frameworkShiftPlugin(indexes) {
  return {
    id: 'frameworkShift',
    afterDatasetsDraw(chart) {
      if (!indexes.length) return;
      const meta = chart.getDatasetMeta(0);
      const { ctx, chartArea } = chart;
      ctx.save();
      ctx.setLineDash([3, 3]);
      ctx.strokeStyle = 'rgba(100, 116, 139, 0.65)';
      ctx.lineWidth = 1;
      indexes.forEach((index) => {
        const current = meta.data[index];
        const previous = meta.data[index - 1];
        if (!current || !previous) return;
        const x = (previous.x + current.x) / 2;
        ctx.beginPath();
        ctx.moveTo(x, chartArea.top);
        ctx.lineTo(x, chartArea.bottom);
        ctx.stroke();
      });
      ctx.restore();
    },
  };
}

function lineDataset(label, data, color, points = []) {
  const shifts = new Set(shiftIndexes(points));
  const baseRadius = data.length > 8 ? 2 : 3;
  return {
    label,
    data,
    borderColor: color.border,
    backgroundColor: color.bg,
    pointBackgroundColor: data.map((_, index) => (shifts.has(index) ? '#fff' : color.point)),
    pointBorderColor: color.border,
    pointBorderWidth: data.map((_, index) => (shifts.has(index) ? 2 : 0)),
    pointStyle: data.map((_, index) => (shifts.has(index) ? 'rectRot' : 'circle')),
    pointRadius: data.map((_, index) => (shifts.has(index) ? baseRadius + 3 : baseRadius)),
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
  const shifts = shiftIndexes(points);
  const caveat = frameworkCaveat(points);
  const datasets = [
    lineDataset(
      'Score',
      points.map((point) => point.score),
      DIAG_CHART.realidade,
      points,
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
    <div>
      {!expanded && caveat && (
        <span
          title={caveat}
          className="mb-1 inline-flex rounded-full border border-amber-200 bg-amber-50 px-2 py-0.5 text-[10px] font-semibold text-amber-700"
        >
          frameworks diferentes
        </span>
      )}
      <div className={expanded ? 'h-52' : 'h-16'}>
        <Line
          data={{ labels, datasets }}
          options={baseOptions({ sparkline: !expanded, points })}
          plugins={[frameworkShiftPlugin(shifts)]}
        />
      </div>
      {expanded && caveat && (
        <p className="mt-2 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-700">
          {caveat}
        </p>
      )}
    </div>
  );
}
