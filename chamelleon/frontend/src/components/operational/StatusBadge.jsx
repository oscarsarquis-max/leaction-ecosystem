const TONE_STYLES = {
  success: 'border-emerald-300 bg-emerald-50',
  danger: 'border-red-300 bg-red-50',
  pending: 'border-slate-200 bg-slate-50',
  neutral: 'border-amber-200 bg-amber-50',
  warning: 'border-amber-200 bg-amber-50',
};

const TONE_DOT = {
  success: 'bg-emerald-500',
  danger: 'bg-red-500',
  pending: 'bg-slate-400',
  neutral: 'bg-amber-400',
  warning: 'bg-amber-400',
};

const PILL_STYLES = {
  success: 'bg-emerald-100 text-emerald-800 ring-emerald-200',
  danger: 'bg-red-100 text-red-800 ring-red-200',
  warning: 'bg-amber-100 text-amber-900 ring-amber-200',
  pending: 'bg-slate-100 text-slate-700 ring-slate-200',
  neutral: 'bg-amber-100 text-amber-900 ring-amber-200',
};

const TILE_STYLES = {
  success: {
    box: 'border-emerald-200 bg-emerald-50',
    value: 'text-emerald-700',
    label: 'text-emerald-800',
  },
  danger: {
    box: 'border-red-200 bg-red-50',
    value: 'text-red-700',
    label: 'text-red-800',
  },
  pending: {
    box: 'border-slate-200 bg-slate-50',
    value: 'text-slate-600',
    label: 'text-slate-700',
  },
  neutral: {
    box: 'border-slate-200 bg-white shadow-sm',
    value: 'text-slate-900',
    label: 'text-slate-600',
  },
  info: {
    box: 'border-indigo-200 bg-indigo-50',
    value: 'text-indigo-700',
    label: 'text-indigo-800',
  },
  accent: {
    box: 'border-violet-200 bg-violet-50',
    value: 'text-violet-700',
    label: 'text-violet-800',
  },
};

export function statusTone(report) {
  if (report?.pending) return 'pending';
  if (report?.goal_achieved === true) return 'success';
  if (report?.goal_achieved === false) return 'danger';
  return 'neutral';
}

export function StatusBadge({ tone = 'neutral', variant = 'dot', children, className = '' }) {
  if (variant === 'pill') {
    return (
      <span
        className={`inline-flex rounded-full px-2 py-0.5 text-[11px] font-semibold ring-1 ring-inset ${
          PILL_STYLES[tone] || PILL_STYLES.neutral
        } ${className}`}
      >
        {children}
      </span>
    );
  }

  return (
    <span className={`inline-flex items-center gap-2 text-sm text-slate-700 ${className}`}>
      <span className={`h-2.5 w-2.5 shrink-0 rounded-full ${TONE_DOT[tone] || TONE_DOT.neutral}`} />
      {children}
    </span>
  );
}

export function ToneCard({ tone = 'neutral', className = '', children }) {
  return (
    <article
      className={`rounded-xl border-2 p-4 shadow-sm ${TONE_STYLES[tone] || TONE_STYLES.neutral} ${className}`}
    >
      {children}
    </article>
  );
}

export function StatTile({ tone = 'neutral', value, label }) {
  const style = TILE_STYLES[tone] || TILE_STYLES.neutral;
  return (
    <div className={`rounded-xl border p-4 text-center ${style.box}`}>
      <p className={`text-2xl font-bold ${style.value}`}>{value}</p>
      <p className={`text-xs font-medium ${style.label}`}>{label}</p>
    </div>
  );
}
