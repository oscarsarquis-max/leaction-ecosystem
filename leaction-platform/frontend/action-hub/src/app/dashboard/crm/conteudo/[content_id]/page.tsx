'use client';

import Link from 'next/link';
import { use, useCallback, useEffect, useState } from 'react';
import { ArrowLeft, Loader2, Lock, Copy, Check, AlertTriangle } from 'lucide-react';
import { useAuthGate } from '@/lib/require-hub-login';
import { crmFetch } from '@/lib/crm-fetch';
import { EditarPeca } from '@/components/crm/EditarPeca';

type Etapa = {
  chave: string;
  rotulo: string;
  valor: number | null;
  conv: string | null;
  nota: string | null;
};

type Funil = {
  ok: boolean;
  content_id?: string;
  titulo?: string | null;
  gancho?: string | null;
  canal?: string | null;
  formato?: string | null;
  tema?: string | null;
  estado?: string | null;
  publicado_em?: string | null;
  url_publica?: string | null;
  /** 'forte' quando há link rastreado; 'fraca' quando não há */
  atribuicao?: 'forte' | 'fraca';
  tracking_link_slug?: string | null;
  link_publico?: string | null;
  utm?: Record<string, string | null> | null;
  etapas?: Etapa[];
  error?: string;
};

function formatarData(iso: string | null | undefined): string {
  if (!iso) return '—';
  const t = Date.parse(iso);
  if (Number.isNaN(t)) return '—';
  return new Intl.DateTimeFormat('pt-BR', {
    day: '2-digit',
    month: '2-digit',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
    timeZone: 'America/Fortaleza',
  }).format(new Date(t));
}

function idadeEmDias(iso: string | null | undefined): number | null {
  if (!iso) return null;
  const t = Date.parse(iso);
  if (Number.isNaN(t)) return null;
  return Math.max(0, Math.floor((Date.now() - t) / 86_400_000));
}

export default function FichaPecaPage({
  params,
}: {
  params: Promise<{ content_id: string }>;
}) {
  const { content_id } = use(params);
  const { hydrated, isAuthenticated, requireLogin } = useAuthGate();
  const loginNext = `/dashboard/crm/conteudo/${content_id}`;
  const loginReason = 'Faça login para acessar a ficha da peça.';

  const [carregando, setCarregando] = useState(true);
  const [erro, setErro] = useState<string | null>(null);
  const [funil, setFunil] = useState<Funil | null>(null);
  const [copiado, setCopiado] = useState(false);
  const [editando, setEditando] = useState(false);

  const carregar = useCallback(async () => {
    setCarregando(true);
    setErro(null);
    try {
      const resp = await crmFetch(
        `/api/crm/conteudo/${encodeURIComponent(content_id)}/funil`,
        { cache: 'no-store' }
      );
      const data: Funil = await resp.json();
      if (!resp.ok || !data.ok) {
        setErro(data.error || `falha ao carregar (${resp.status})`);
        setFunil(null);
        return;
      }
      setFunil(data);
    } catch (err) {
      setErro(err instanceof Error ? err.message : 'falha de rede');
      setFunil(null);
    } finally {
      setCarregando(false);
    }
  }, [content_id]);

  useEffect(() => {
    if (!hydrated) return;
    if (!isAuthenticated) requireLogin(loginNext, loginReason);
  }, [hydrated, isAuthenticated, requireLogin, loginNext]);

  useEffect(() => {
    if (!hydrated || !isAuthenticated) return;
    void carregar();
  }, [hydrated, isAuthenticated, carregar]);

  const copiarLink = useCallback(async () => {
    const link = funil?.link_publico;
    if (!link) return;
    try {
      await navigator.clipboard.writeText(link);
      setCopiado(true);
      window.setTimeout(() => setCopiado(false), 2000);
    } catch {
      /* clipboard bloqueado: o campo fica selecionável do mesmo jeito */
    }
  }, [funil?.link_publico]);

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
        <h1 className="text-xl font-bold text-stone-900">Ficha protegida</h1>
        <p className="max-w-md text-sm text-stone-500">
          A ficha da peça só pode ser acessada com login no Action Hub.
        </p>
        <button
          type="button"
          onClick={() => requireLogin(loginNext, loginReason)}
          className="rounded-xl bg-emerald-500 px-5 py-2.5 text-sm font-semibold text-white hover:bg-emerald-600"
        >
          Entrar
        </button>
      </div>
    );
  }

  const fraca = funil?.atribuicao === 'fraca';
  const idade = idadeEmDias(funil?.publicado_em);
  const etapas = funil?.etapas || [];
  const base = etapas.length > 0 ? Number(etapas[0]?.valor || 0) : 0;

  return (
    <div className="min-h-screen bg-stone-50 px-4 py-8 md:px-8">
      <div className="mx-auto max-w-5xl">
        <Link
          href="/dashboard/crm/conteudo"
          className="mb-3 inline-flex items-center gap-1.5 text-sm font-medium text-slate-500 transition hover:text-emerald-800"
        >
          <ArrowLeft className="size-4" aria-hidden />
          Todas as peças
        </Link>

        {erro && (
          <div className="mb-5 rounded-xl border border-rose-300 bg-rose-50 px-4 py-3 text-sm text-rose-900">
            Não foi possível carregar: {erro}
          </div>
        )}

        {carregando ? (
          <div className="flex min-h-[40vh] items-center justify-center text-stone-400">
            <Loader2 className="size-5 animate-spin" aria-hidden />
          </div>
        ) : !funil ? null : (
          <>
            {editando && (
              <EditarPeca
                contentId={content_id}
                onFechar={() => setEditando(false)}
                onSalvo={() => {
                  setEditando(false);
                  void carregar();
                }}
              />
            )}

            {/* Cabeçalho */}
            <div className={`mb-5 rounded-xl border border-stone-200 bg-white px-6 py-5 ${editando ? 'hidden' : ''}`}>
              <div className="flex flex-wrap items-center gap-2">
                {funil.formato && (
                  <span className="rounded-full bg-violet-50 px-2.5 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-violet-700">
                    {funil.formato}
                  </span>
                )}
                {funil.canal && (
                  <span className="rounded-full bg-blue-50 px-2.5 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-blue-700">
                    {funil.canal}
                  </span>
                )}
                <span
                  className={`rounded-full px-2.5 py-0.5 text-[10px] font-semibold uppercase tracking-wide ${
                    fraca ? 'bg-amber-50 text-amber-800' : 'bg-emerald-50 text-emerald-800'
                  }`}
                >
                  {fraca ? 'atribuição fraca' : 'atribuição forte'}
                </span>
                <span className="text-[11px] tabular-nums text-stone-400">{content_id}</span>
                <button
                  type="button"
                  onClick={() => setEditando(true)}
                  className="ml-auto rounded-lg border border-stone-300 bg-white px-3 py-1 text-xs font-semibold text-stone-700 hover:border-emerald-400 hover:text-emerald-800"
                >
                  Editar
                </button>
              </div>

              <h1 className="mt-2 text-2xl font-bold leading-tight tracking-tight text-stone-900">
                {funil.titulo || content_id}
              </h1>
              {funil.gancho && (
                <p className="mt-1.5 max-w-2xl text-sm leading-relaxed text-stone-600">
                  {funil.gancho}
                </p>
              )}

              <div className="mt-3 flex flex-wrap gap-5 text-xs text-stone-500">
                <span>
                  Publicada{' '}
                  <strong className="tabular-nums text-stone-700">
                    {formatarData(funil.publicado_em)}
                  </strong>
                </span>
                {idade !== null && (
                  <span>
                    Idade{' '}
                    <strong className="tabular-nums text-stone-700">
                      {idade === 0 ? 'hoje' : `${idade} ${idade === 1 ? 'dia' : 'dias'}`}
                    </strong>
                  </span>
                )}
                {funil.url_publica && (
                  <a
                    href={funil.url_publica}
                    target="_blank"
                    rel="noreferrer noopener"
                    className="font-medium text-emerald-700 hover:text-emerald-900"
                  >
                    Ver publicação ↗
                  </a>
                )}
              </div>

              {/* Link rastreado */}
              {funil.link_publico ? (
                <div className="mt-4 border-t border-stone-100 pt-4">
                  <p className="mb-1.5 text-[10px] font-semibold uppercase tracking-wider text-stone-500">
                    Link rastreado
                  </p>
                  <div className="flex flex-wrap items-center gap-2">
                    <input
                      type="text"
                      readOnly
                      value={funil.link_publico}
                      aria-label="Link rastreado"
                      className="min-w-0 grow rounded-lg border border-stone-300 bg-stone-50 px-3 py-2 text-xs tabular-nums text-stone-700"
                    />
                    <button
                      type="button"
                      onClick={copiarLink}
                      className="inline-flex shrink-0 items-center gap-1.5 rounded-lg bg-emerald-500 px-3.5 py-2 text-xs font-semibold text-white transition hover:bg-emerald-600"
                    >
                      {copiado ? (
                        <>
                          <Check className="size-3.5" aria-hidden /> Copiado
                        </>
                      ) : (
                        <>
                          <Copy className="size-3.5" aria-hidden /> Copiar
                        </>
                      )}
                    </button>
                  </div>
                  {funil.utm && (
                    <p className="mt-2 text-[11px] leading-relaxed tabular-nums text-stone-400">
                      {Object.entries(funil.utm)
                        .filter(([, v]) => v)
                        .map(([k, v]) => `${k}=${v}`)
                        .join(' · ')}
                    </p>
                  )}
                </div>
              ) : null}
            </div>

            {/* Aviso de atribuição fraca */}
            {fraca && (
              <div className="mb-5 flex gap-3 rounded-xl border border-amber-300 bg-amber-50 px-5 py-4">
                <AlertTriangle className="mt-0.5 size-4 shrink-0 text-amber-700" aria-hidden />
                <div>
                  <p className="text-sm font-semibold text-amber-900">
                    Esta peça não tem link rastreado
                  </p>
                  <p className="mt-1 text-sm leading-relaxed text-amber-900">
                    Sem link, não há como separar quem veio da peça de quem já viria. A ficha mostra
                    apenas a janela temporal — nenhuma conversão é creditada aqui, e coincidência de
                    data não é atribuição.
                  </p>
                </div>
              </div>
            )}

            {/* Funil */}
            {!fraca && etapas.length > 0 && (
              <div className="mb-5 rounded-xl border border-stone-200 bg-white px-6 py-5">
                <h2 className="text-base font-bold tracking-tight text-stone-900">
                  Da peça ao resultado
                </h2>
                <p className="mt-0.5 text-xs text-stone-500">
                  as mesmas sessões em cada etapa, na ordem — não contagens soltas
                </p>

                <div className="mt-4 space-y-2">
                  {etapas.map((e) => {
                    const valor = Number(e.valor || 0);
                    const zero = valor === 0;
                    const largura = base > 0 ? Math.max(2, Math.round((valor / base) * 100)) : 2;
                    return (
                      <div
                        key={e.chave}
                        className="flex flex-wrap items-center gap-3 rounded-lg border border-stone-200 bg-stone-50 px-4 py-3"
                      >
                        <div className="w-44 shrink-0">
                          <p className="text-[11px] font-semibold uppercase tracking-wide text-stone-500">
                            {e.rotulo}
                          </p>
                          {e.nota && (
                            <p className="mt-0.5 text-[11px] leading-snug text-stone-400">
                              {e.nota}
                            </p>
                          )}
                        </div>
                        <div className="h-2 min-w-[120px] grow overflow-hidden rounded-full bg-stone-200">
                          <div
                            className={`h-full rounded-full ${zero ? 'bg-stone-300' : 'bg-emerald-500'}`}
                            style={{ width: `${largura}%` }}
                          />
                        </div>
                        <span
                          className={`w-16 shrink-0 text-right text-xl font-bold tabular-nums ${
                            zero ? 'text-stone-400' : 'text-stone-900'
                          }`}
                        >
                          {e.valor === null ? 'n/d' : valor}
                        </span>
                        <span className="w-28 shrink-0 text-right text-xs font-semibold tabular-nums text-stone-500">
                          {e.conv || '—'}
                        </span>
                      </div>
                    );
                  })}
                </div>
              </div>
            )}

            {/* Procedência */}
            <div className="rounded-xl border border-stone-200 bg-white px-5 py-4">
              <h2 className="mb-2.5 text-[11px] font-semibold uppercase tracking-wider text-stone-500">
                Procedência desta leitura
              </h2>
              <div className="grid gap-x-6 gap-y-2 text-xs leading-relaxed sm:grid-cols-3">
                <div>
                  <p className="text-stone-400">Atribuição</p>
                  <p className={fraca ? 'font-semibold text-amber-800' : 'font-semibold text-emerald-800'}>
                    {fraca ? 'Fraca · sem link' : 'Forte · link rastreado'}
                  </p>
                </div>
                <div>
                  <p className="text-stone-400">Janela</p>
                  <p className="text-stone-700">7 dias a partir do clique</p>
                </div>
                <div>
                  <p className="text-stone-400">Fuso</p>
                  <p className="text-stone-700">America/Fortaleza · base em UTC</p>
                </div>
              </div>
              <p className="mt-3 border-t border-stone-100 pt-3 text-xs leading-relaxed text-stone-500">
                As etapas contam <strong>sessões</strong>, não pessoas. Uma pessoa que clicou em dois
                dias diferentes aparece duas vezes no topo — por isso a ficha nunca chama isto de
                &ldquo;pessoas&rdquo;.
              </p>
            </div>
          </>
        )}
      </div>
    </div>
  );
}
