import type { ReactNode } from 'react';

/** Moldura das páginas de entrada (login único do Hub e definir senha). */
export function EntrarCartao({ titulo, subtitulo, children }: { titulo: string; subtitulo?: ReactNode; children: ReactNode }) {
  return (
    <main className="flex min-h-screen items-center justify-center bg-stone-50 px-4 py-10">
      <div className="w-full max-w-sm">
        <div className="mb-6 flex items-center justify-center gap-2.5">
          <img src="/logo.png" alt="" className="size-9 rounded-xl object-cover ring-1 ring-stone-200" />
          <span className="text-lg font-extrabold tracking-tight text-stone-900">ActionHub</span>
        </div>
        <div className="rounded-2xl border border-stone-200 bg-white px-6 py-6 shadow-sm">
          <h1 className="text-lg font-bold text-stone-900">{titulo}</h1>
          {subtitulo && <p className="mt-1 text-sm text-stone-500">{subtitulo}</p>}
          <div className="mt-5">{children}</div>
        </div>
        <p className="mt-4 text-center text-[11px] text-stone-400">Acesso protegido pelo Action Hub</p>
      </div>
    </main>
  );
}

export const campo =
  'mt-1 w-full rounded-lg border border-stone-300 bg-white px-3 py-2.5 text-sm text-stone-900 placeholder:text-stone-400 focus:border-emerald-500 focus:outline-none focus:ring-2 focus:ring-emerald-100';
export const rotulo = 'text-xs font-semibold uppercase tracking-wide text-stone-500';
export const botao =
  'inline-flex w-full items-center justify-center gap-2 rounded-xl bg-emerald-600 px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-emerald-700 disabled:cursor-not-allowed disabled:bg-stone-300';
