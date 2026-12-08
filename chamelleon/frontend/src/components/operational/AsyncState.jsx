export function LoadingState({ children = 'Carregando…', className = '' }) {
  return <p className={`text-sm text-slate-500 ${className}`}>{children}</p>;
}

export function EmptyState({ children, compact = false }) {
  if (compact) {
    return <p className="text-sm text-slate-500">{children}</p>;
  }
  return (
    <div className="rounded-xl border border-slate-200 bg-slate-50 px-4 py-6 text-sm text-slate-500">
      {children}
    </div>
  );
}
