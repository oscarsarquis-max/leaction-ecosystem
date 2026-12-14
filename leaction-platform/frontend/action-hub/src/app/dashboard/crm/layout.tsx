'use client';

import Link from 'next/link';
import { usePathname } from 'next/navigation';
import type { ReactNode } from 'react';

/**
 * Casca do produto Action-Sponge: um cabeçalho e uma navegação para todas as
 * telas de /dashboard/crm. As páginas não repetem "voltar" nem links entre si.
 */
const ABAS = [
  { href: '/dashboard/crm', rotulo: 'Visão', exato: true },
  { href: '/dashboard/crm/tracking', rotulo: 'Funil e origens' },
  { href: '/dashboard/crm/conteudo', rotulo: 'Peças' },
  { href: '/dashboard/crm/uso', rotulo: 'Uso' },
  { href: '/dashboard/crm/contas', rotulo: 'Contas' },
  { href: '/dashboard/crm/pos-venda', rotulo: 'Pós-venda' },
  { href: '/dashboard/crm/feedbacks', rotulo: 'Feedbacks' },
  { href: '/dashboard/crm/qualidade', rotulo: 'Qualidade' },
];

function ativa(pathname: string, href: string, exato?: boolean): boolean {
  if (exato) return pathname === href;
  return pathname === href || pathname.startsWith(`${href}/`);
}

export default function SpongeLayout({ children }: { children: ReactNode }) {
  const pathname = usePathname() || '';

  return (
    <div className="min-h-screen bg-stone-50">
      <header className="border-b border-stone-200 bg-white">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center gap-3 px-4 pb-2 pt-4 md:px-6">
          <Link
            href="/"
            className="text-xs font-semibold text-stone-500 transition hover:text-emerald-800"
          >
            ← Hub
          </Link>
          <span className="h-4 w-px bg-stone-200" aria-hidden />
          <Link href="/dashboard/crm" className="flex items-center gap-2.5">
            <span className="flex size-7 items-center justify-center rounded-lg bg-emerald-600">
              <svg
                width="15"
                height="15"
                viewBox="0 0 24 24"
                fill="none"
                stroke="#ffffff"
                strokeWidth="2.2"
                strokeLinecap="round"
                strokeLinejoin="round"
                aria-hidden
              >
                <path d="M3 12h4l3-8 4 16 3-8h4" />
              </svg>
            </span>
            <span>
              <span className="block text-[15px] font-extrabold leading-tight tracking-tight text-stone-900">
                Action-Sponge
              </span>
              <span className="block text-[10.5px] text-stone-500">CRM e radar de uso</span>
            </span>
          </Link>
        </div>
        <nav
          className="mx-auto flex max-w-7xl gap-0.5 overflow-x-auto px-2.5 md:px-4"
          aria-label="Seções do Action-Sponge"
        >
          {ABAS.map((aba) => {
            const on = ativa(pathname, aba.href, aba.exato);
            return (
              <Link
                key={aba.href}
                href={aba.href}
                aria-current={on ? 'page' : undefined}
                className={`shrink-0 border-b-2 px-3 pb-2.5 pt-2 text-[13px] transition ${
                  on
                    ? 'border-emerald-600 font-bold text-emerald-900'
                    : 'border-transparent font-medium text-stone-600 hover:text-stone-900'
                }`}
              >
                {aba.rotulo}
              </Link>
            );
          })}
        </nav>
      </header>
      {children}
    </div>
  );
}
