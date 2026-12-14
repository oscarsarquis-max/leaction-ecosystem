'use client';

import Link from 'next/link';
import { useCallback, useEffect, useMemo, useState } from 'react';
import { ArrowLeft, Loader2, Lock, Plus, Link2, AlertTriangle } from 'lucide-react';
import { useAuthGate } from '@/lib/require-hub-login';

type Peca = {
  content_id: string;
  sistema: string | null;
  canal: string | null;
  formato: string | null;
  titulo: string | null;
  gancho: string | null;
  tema: string | null;
  organico_ou_pago: string | null;
  parceiro: string | null;
  publicado_em: string | null;
  url_publica: string | null;
  estado: string;
  /** vem nulo quando a peça não tem link rastreado */
  tracking_link_slug: string | null;
  cliques: number | null;
  sessoes: number | null;
  conversoes: number | null;
};

type Resposta = {
  ok: boolean;
  pecas?: Peca[];
  error?: string;
};

const CANAIS = ['instagram', 'blog', 'email', 'whatsapp', 'qr', 'impresso', 'parceiro', 'outro'];

const ESTADO_TOM: Record<string, string> = {
  rascunho: 'bg-stone-100 text-stone-600',
  aprovado: 'bg-blue-50 text-blue-700',
  agendado: 'bg-violet-50 text-violet-700',
  publicado: 'bg-emerald-50 text-emerald-800',
  corrigido: 'bg-amber-50 text-amber-800',
  arquivado: 'bg-stone-100 text-stone-500',
};

function tomEstado(estado: string): string {
  return ESTADO_TOM[estado] || 'bg-stone-100 text-stone-600';
}

function idadeEmDias(publicadoEm: string | null): number | null {
  if (!publicadoEm) return null;
  const t = Date.parse(publicadoEm);
  if (Number.isNaN(t)) return null;
  return Math.max(0, Math.floor((Date.now() - t) / 86_400_000));
}

function formatarData(iso: string | null): string {
  if (!iso) return '—';
  const t = Date.parse(iso);
  if (Number.isNaN(t)) return '—';
  return new Intl.DateTimeFormat('pt-BR', {
    day: '2-digit',
    month: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    timeZone: 'America/Fortaleza',
  }).format(new Date(t));
}

/** Taxa só existe quando há link rastreado; sem link, não inventamos número. */
function taxa(peca: Peca): string {
  if (!peca.tracking_link_slug) return '—';
  const cliques = Number(peca.cliques || 0);
  const conv = Number(peca.conversoes || 0);
  if (cliques <= 0) return '0%';
  return `${Math.round((conv / cliques) * 1000) / 10}%`;
}

const LOGIN_NEXT = '/dashboard/crm/conteudo';
const LOGIN_REASON = 'Faça login para acessar as peças do Sponge.';

export default function ConteudoPage() {
  const { hydrated, isAuthenticated, requireLogin } = useAuthGate();
  const [carregando, setCarregando] = useState(true);
  const [erro, setErro] = useState<string | null>(null);
  const [pecas, setPecas] = useState<Peca[]>([]);
  const [filtroCanal, setFiltroCanal] = useState('');
  const [filtroEstado, setFiltroEstado] = useState('');

  const carregar = useCallback(async () => {
    setCarregando(true);
    setErro(null);
    try {
      const qs = new URLSearchParams();
      if (filtroCanal) qs.set('canal', filtroCanal);
      if (filtroEstado) qs.set('estado', filtroEstado);
      const sufixo = qs.toString() ? `?${qs.toString()}` : '';
      const resp = await fetch(`/api/crm/conteudo${sufixo}`, { cache: 'no-store' });
      const data: Resposta = await resp.json();
      if (!resp.ok || !data.ok) {
        setErro(data.error || `falha ao carregar (${resp.status})`);
        setPecas([]);
        return;
      }
      setPecas(Array.isArray(data.pecas) ? data.pecas : []);
    } catch (err) {
      setErro(err instanceof Error ? err.message : 'falha de rede');
      setPecas([]);
    } finally {
      setCarregando(false);
    }
  }, [filtroCanal, filtroEstado]);

  useEffect(() => {
    if (!hydrated) return;
    if (!isAuthenticated) {
      requireLogin(LOGIN_NEXT, LOGIN_REASON);
    }
  }, [hydrated, isAuthenticated, requireLogin]);

  useEffect(() => {
    if (!hydrated || !isAuthenticated) return;
    void carregar();
  }, [hydrated, isAuthenticated, carregar]);

  const semLink = useMemo(() => pecas.filter((p) => !p.tracking_link_slug).length, [pecas]);

  if (!hydrated) {
    return (
      <div className="flex min-h-[50vh] items-center justify-center bg-stone-50 text-stone-500">
        <Loader2 className="size-5 animate-spin" aria-hidden />
      </div>
    );
  }

  if (!isAuthenticated) {
    return (
      <div className="flex min-h-[60vh] flex-col items-center justify-center gap-4 bg-stone-50 px-4 text-center">
        <span className="flex size-14 items-center justify-center rounded-2xl bg-emerald-50 text-emerald-600 ring-1 ring-emerald-200">
          <Lock className="size-7" aria-hidden />
        </span>
        <h1 className="text-xl font-bold text-stone-900">Peças protegidas</h1>
        <p className="max-w-md text-sm text-stone-500">
          As peças e os links rastreados do Action-Sponge só podem ser acessados com login no
          Action Hub.
        </p>
        <button
          type="button"
          onClick={() => requireLogin(LOGIN_NEXT, LOGIN_REASON)}
          className="rounded-xl bg-emerald-500 px-5 py-2.5 text-sm font-semibold text-white hover:bg-emerald-600"
        >
          Entrar
        </button>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-stone-50 px-4 py-8 md:px-8">
      <div className="mx-auto max-w-6xl">
        <Link
          href="/dashboard/crm/tracking"
          className="mb-3 inline-flex items-center gap-1.5 text-sm font-medium text-slate-500 transition hover:text-emerald-800"
        >
          <ArrowLeft className="size-4" aria-hidden />
          CRM
        </Link>

        <div className="mb-6 flex flex-wrap items-end justify-between gap-3">
          <div>
            <h1 className="text-2xl font-bold tracking-tight text-stone-900 md:text-3xl">
              Peças e links
            </h1>
            <p className="mt-1 max-w-2xl text-sm text-stone-500">
              Cada peça publicada com link rastreado pode ser seguida até sessão, cadastro e pedido.
              Sem link, a tela mostra só a janela temporal e marca a atribuição como fraca.
            </p>
          </div>
          <Link
            href="/dashboard/crm/conteudo/nova"
            className="inline-flex items-center gap-2 rounded-xl bg-emerald-500 px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-emerald-600"
          >
            <Plus className="size-4" aria-hidden />
            Nova peça e link
          </Link>
        </div>

        {/* Filtros */}
        <div className="mb-5 flex flex-wrap items-center gap-2 rounded-xl border border-stone-200 bg-white px-4 py-3">
          <label className="text-xs font-medium text-stone-500" htmlFor="canal">
            Canal
          </label>
          <select
            id="canal"
            value={filtroCanal}
            onChange={(e) => setFiltroCanal(e.target.value)}
            className="rounded-lg border border-stone-300 bg-white px-2.5 py-1.5 text-sm text-stone-900"
          >
            <option value="">todos</option>
            {CANAIS.map((c) => (
              <option key={c} value={c}>
                {c}
              </option>
            ))}
          </select>

          <span className="mx-1 h-5 w-px bg-stone-200" />

          <label className="text-xs font-medium text-stone-500" htmlFor="estado">
            Estado
          </label>
          <select
            id="estado"
            value={filtroEstado}
            onChange={(e) => setFiltroEstado(e.target.value)}
            className="rounded-lg border border-stone-300 bg-white px-2.5 py-1.5 text-sm text-stone-900"
          >
            <option value="">todos</option>
            {Object.keys(ESTADO_TOM).map((e) => (
              <option key={e} value={e}>
                {e}
              </option>
            ))}
          </select>

          <span className="grow" />
          <span className="text-xs tabular-nums text-stone-400">
            {pecas.length} {pecas.length === 1 ? 'peça' : 'peças'}
          </span>
        </div>

        {semLink > 0 && (
          <div className="mb-5 flex gap-3 rounded-xl border border-amber-300 bg-amber-50 px-4 py-3">
            <AlertTriangle className="mt-0.5 size-4 shrink-0 text-amber-700" aria-hidden />
            <p className="text-sm leading-relaxed text-amber-900">
              <strong className="tabular-nums">
                {semLink} {semLink === 1 ? 'peça' : 'peças'}
              </strong>{' '}
              {semLink === 1 ? 'está' : 'estão'} sem link rastreado. Para elas não há como separar
              quem veio da peça de quem já viria — a atribuição fica fraca e nenhuma conversão é
              creditada.
            </p>
          </div>
        )}

        {erro && (
          <div className="mb-5 rounded-xl border border-rose-300 bg-rose-50 px-4 py-3 text-sm text-rose-900">
            Não foi possível carregar: {erro}
          </div>
        )}

        {carregando ? (
          <div className="flex min-h-[30vh] items-center justify-center text-stone-400">
            <Loader2 className="size-5 animate-spin" aria-hidden />
          </div>
        ) : pecas.length === 0 ? (
          <div className="flex flex-col items-center gap-3 rounded-xl border border-dashed border-stone-300 bg-white px-6 py-14 text-center">
            <Link2 className="size-7 text-stone-400" aria-hidden />
            <p className="text-sm font-semibold text-stone-700">Nenhuma peça registrada</p>
            <p className="max-w-md text-sm leading-relaxed text-stone-500">
              Enquanto não houver peça com link rastreado, nenhum post pode ser ligado a sessão,
              cadastro ou pedido. Começar por uma peça já publicada funciona: o link passa a valer
              dos próximos cliques em diante.
            </p>
          </div>
        ) : (
          <div className="overflow-hidden rounded-xl border border-stone-200 bg-white">
            <div className="overflow-x-auto">
              <table className="w-full min-w-[820px] border-collapse text-sm">
                <thead>
                  <tr className="border-b border-stone-200 bg-stone-50">
                    <th scope="col" className="px-5 py-2.5 text-left text-[11px] font-semibold uppercase tracking-wide text-stone-500">
                      Peça
                    </th>
                    <th scope="col" className="px-3 py-2.5 text-left text-[11px] font-semibold uppercase tracking-wide text-stone-500">
                      Publicada
                    </th>
                    <th scope="col" className="px-3 py-2.5 text-right text-[11px] font-semibold uppercase tracking-wide text-stone-500">
                      Cliques
                    </th>
                    <th scope="col" className="px-3 py-2.5 text-right text-[11px] font-semibold uppercase tracking-wide text-stone-500">
                      Sessões
                    </th>
                    <th scope="col" className="px-3 py-2.5 text-right text-[11px] font-semibold uppercase tracking-wide text-stone-500">
                      Conv.
                    </th>
                    <th scope="col" className="px-3 py-2.5 text-right text-[11px] font-semibold uppercase tracking-wide text-stone-500">
                      Taxa
                    </th>
                    <th scope="col" className="px-5 py-2.5 text-left text-[11px] font-semibold uppercase tracking-wide text-stone-500">
                      Atribuição
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {pecas.map((p) => {
                    const idade = idadeEmDias(p.publicado_em);
                    const temLink = Boolean(p.tracking_link_slug);
                    return (
                      <tr key={p.content_id} className="border-b border-stone-100 last:border-0">
                        <td className="px-5 py-3">
                          <Link
                            href={`/dashboard/crm/conteudo/${encodeURIComponent(p.content_id)}`}
                            className="font-medium text-stone-800 hover:text-emerald-800"
                          >
                            {p.titulo || p.content_id}
                          </Link>
                          <span className="mt-0.5 flex flex-wrap items-center gap-1.5">
                            <span className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${tomEstado(p.estado)}`}>
                              {p.estado}
                            </span>
                            {p.formato && (
                              <span className="text-[11px] text-stone-400">{p.formato}</span>
                            )}
                            {p.canal && (
                              <span className="text-[11px] text-stone-400">· {p.canal}</span>
                            )}
                            <span className="text-[11px] tabular-nums text-stone-400">
                              · {p.content_id}
                            </span>
                          </span>
                        </td>
                        <td className="px-3 py-3 text-stone-600">
                          <span className="tabular-nums">{formatarData(p.publicado_em)}</span>
                          {idade !== null && (
                            <span className="block text-[11px] tabular-nums text-stone-400">
                              {idade === 0 ? 'hoje' : `${idade} ${idade === 1 ? 'dia' : 'dias'}`}
                            </span>
                          )}
                        </td>
                        <td className="px-3 py-3 text-right font-semibold tabular-nums text-stone-800">
                          {temLink ? (p.cliques ?? 0) : <span className="text-stone-400">—</span>}
                        </td>
                        <td className="px-3 py-3 text-right tabular-nums text-stone-700">
                          {temLink ? (p.sessoes ?? 0) : <span className="text-stone-400">—</span>}
                        </td>
                        <td className="px-3 py-3 text-right font-semibold tabular-nums">
                          {temLink ? (
                            <span className={Number(p.conversoes || 0) > 0 ? 'text-emerald-800' : 'text-stone-400'}>
                              {p.conversoes ?? 0}
                            </span>
                          ) : (
                            <span className="text-stone-400">—</span>
                          )}
                        </td>
                        <td className="px-3 py-3 text-right font-semibold tabular-nums text-stone-800">
                          {taxa(p)}
                        </td>
                        <td className="px-5 py-3">
                          {temLink ? (
                            <span className="rounded-full bg-emerald-50 px-2 py-0.5 text-[10px] font-semibold text-emerald-800">
                              forte
                            </span>
                          ) : (
                            <span className="rounded-full bg-amber-50 px-2 py-0.5 text-[10px] font-semibold text-amber-800">
                              fraca · sem link
                            </span>
                          )}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
            <p className="border-t border-stone-200 bg-stone-50 px-5 py-3 text-xs leading-relaxed text-stone-500">
              Taxa é conversão dividida por clique, dentro da janela de atribuição. Peça sem link
              rastreado não recebe número de conversão — é o que impede o painel de dar crédito por
              coincidência de data.
            </p>
          </div>
        )}

        {/* Procedência */}
        <div className="mt-5 rounded-xl border border-stone-200 bg-white px-5 py-4">
          <h2 className="mb-2.5 text-[11px] font-semibold uppercase tracking-wider text-stone-500">
            Procedência desta leitura
          </h2>
          <div className="grid gap-x-6 gap-y-2 text-xs leading-relaxed sm:grid-cols-3">
            <div>
              <p className="text-stone-400">Fuso</p>
              <p className="text-stone-700">America/Fortaleza · base em UTC</p>
            </div>
            <div>
              <p className="text-stone-400">Janela de atribuição</p>
              <p className="text-stone-700">7 dias a partir do clique</p>
            </div>
            <div>
              <p className="text-stone-400">Filtros</p>
              <p className="text-stone-700">Produção · interno e testes fora</p>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
