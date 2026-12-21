'use client';

import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { useCallback, useMemo, useState } from 'react';
import { ArrowLeft, Loader2, Lock } from 'lucide-react';
import { useAuthGate } from '@/lib/require-hub-login';
import { crmFetch } from '@/lib/crm-fetch';
import { normalizarUrl } from '@/lib/url-destino';

const CANAIS = ['instagram', 'blog', 'email', 'whatsapp', 'qr', 'impresso', 'parceiro', 'outro'];
const FORMATOS = ['reel', 'carrossel', 'story', 'post', 'artigo', 'receita', 'anuncio'];
const SISTEMAS = ['lepain', 'lojadepaes', 'inove4us', 'inove4us-school', 'centraldopadeiro', 'recipes', 'recipo'];

const LOGIN_NEXT = '/dashboard/crm/conteudo/nova';
const LOGIN_REASON = 'Faça login para registrar peças do Sponge.';

const ID_MAX = 32;

/** O que o usuário digita no identificador vira um slug válido: minúsculas, sem acento, a-z 0-9 - _. */
function limparId(v: string): string {
  return v
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase()
    .replace(/\s+/g, '-')
    .replace(/[^a-z0-9_-]/g, '')
    .replace(/^[-_]+/, '')
    .slice(0, ID_MAX);
}

/** Slug curto e estável: minúsculas, sem acento, só letras, números e hífen. */
function sugerirSlug(titulo: string, canal: string): string {
  const base = titulo
    .normalize('NFD')
    .replace(/[̀-ͯ]/g, '')
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-+|-+$/g, '')
    .split('-')
    .filter(Boolean)
    .slice(0, 3)
    .join('-');
  const prefixo = (canal || 'pc').slice(0, 2);
  return `${prefixo}-${base}`.slice(0, 32).replace(/-+$/, '');
}

export default function NovaPecaPage() {
  const router = useRouter();
  const { hydrated, isAuthenticated, requireLogin } = useAuthGate();

  const [titulo, setTitulo] = useState('');
  const [gancho, setGancho] = useState('');
  const [sistema, setSistema] = useState('lepain');
  const [canal, setCanal] = useState('instagram');
  const [formato, setFormato] = useState('reel');
  const [tema, setTema] = useState('');
  const [hipotese, setHipotese] = useState('');
  const [destinoUrl, setDestinoUrl] = useState('');
  const [pago, setPago] = useState('organico');
  const [contentId, setContentId] = useState('');
  const [criarLink, setCriarLink] = useState(true);

  const [salvando, setSalvando] = useState(false);
  const [erro, setErro] = useState<string | null>(null);

  const slugSugerido = useMemo(() => sugerirSlug(titulo, canal), [titulo, canal]);
  const idFinal = (contentId || slugSugerido).trim();

  const destinoFinal = normalizarUrl(destinoUrl);
  const destinoInvalido = destinoUrl.trim() !== '' && destinoFinal === null;
  const podeSalvar = Boolean(titulo.trim() && destinoFinal && idFinal && !salvando);

  const salvar = useCallback(async () => {
    if (!podeSalvar) return;
    setSalvando(true);
    setErro(null);
    try {
      const resp = await crmFetch('/api/crm/conteudo', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          content_id: idFinal,
          sistema,
          canal,
          formato,
          titulo: titulo.trim(),
          gancho: gancho.trim() || null,
          tema: tema.trim() || null,
          hipotese: hipotese.trim() || null,
          destino_url: destinoFinal,
          organico_ou_pago: pago,
          estado: 'rascunho',
          criar_link: criarLink,
        }),
      });
      const data = await resp.json();
      if (!resp.ok || !data.ok) {
        setErro(data.error || `não foi possível salvar (${resp.status})`);
        return;
      }
      router.push(`/dashboard/crm/conteudo/${encodeURIComponent(idFinal)}`);
    } catch (err) {
      setErro(err instanceof Error ? err.message : 'falha de rede');
    } finally {
      setSalvando(false);
    }
  }, [podeSalvar, idFinal, sistema, canal, formato, titulo, gancho, tema, hipotese, destinoFinal, pago, criarLink, router]);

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
        <h1 className="text-xl font-bold text-stone-900">Registro protegido</h1>
        <p className="max-w-md text-sm text-stone-500">
          Registrar peças do Action-Sponge exige login no Action Hub.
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
      <div className="mx-auto max-w-3xl">
        <Link
          href="/dashboard/crm/conteudo"
          className="mb-3 inline-flex items-center gap-1.5 text-sm font-medium text-slate-500 transition hover:text-emerald-800"
        >
          <ArrowLeft className="size-4" aria-hidden />
          Todas as peças
        </Link>

        <h1 className="text-2xl font-bold tracking-tight text-stone-900">Nova peça e link</h1>
        <p className="mt-1 max-w-2xl text-sm leading-relaxed text-stone-500">
          A peça e o link rastreado são criados juntos. O link é o que permite seguir esta
          publicação até sessão, cadastro e pedido — sem ele, a atribuição fica fraca.
        </p>

        {erro && (
          <div className="mt-5 rounded-xl border border-rose-300 bg-rose-50 px-4 py-3 text-sm text-rose-900">
            {erro}
          </div>
        )}

        <form
          className="mt-5 space-y-5"
          onSubmit={(e) => {
            e.preventDefault();
            void salvar();
          }}
        >
          <div className="rounded-xl border border-stone-200 bg-white px-5 py-5">
            <div className="space-y-4">
              <label className="block">
                <span className="text-xs font-semibold uppercase tracking-wide text-stone-500">
                  Título
                </span>
                <input
                  type="text"
                  value={titulo}
                  onChange={(e) => setTitulo(e.target.value)}
                  required
                  placeholder="Por que sua massa não cresce no inverno"
                  className="mt-1 w-full rounded-lg border border-stone-300 px-3 py-2 text-sm text-stone-900 placeholder:text-stone-400"
                />
              </label>

              <label className="block">
                <span className="text-xs font-semibold uppercase tracking-wide text-stone-500">
                  Gancho
                </span>
                <textarea
                  value={gancho}
                  onChange={(e) => setGancho(e.target.value)}
                  rows={2}
                  placeholder="A temperatura da cozinha, não o fermento."
                  className="mt-1 w-full rounded-lg border border-stone-300 px-3 py-2 text-sm text-stone-900 placeholder:text-stone-400"
                />
              </label>

              <div className="grid gap-4 sm:grid-cols-3">
                <label className="block">
                  <span className="text-xs font-semibold uppercase tracking-wide text-stone-500">
                    Sistema
                  </span>
                  <select
                    value={sistema}
                    onChange={(e) => setSistema(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-stone-300 bg-white px-3 py-2 text-sm text-stone-900"
                  >
                    {SISTEMAS.map((s) => (
                      <option key={s} value={s}>
                        {s}
                      </option>
                    ))}
                  </select>
                </label>

                <label className="block">
                  <span className="text-xs font-semibold uppercase tracking-wide text-stone-500">
                    Canal
                  </span>
                  <select
                    value={canal}
                    onChange={(e) => setCanal(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-stone-300 bg-white px-3 py-2 text-sm text-stone-900"
                  >
                    {CANAIS.map((c) => (
                      <option key={c} value={c}>
                        {c}
                      </option>
                    ))}
                  </select>
                </label>

                <label className="block">
                  <span className="text-xs font-semibold uppercase tracking-wide text-stone-500">
                    Formato
                  </span>
                  <select
                    value={formato}
                    onChange={(e) => setFormato(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-stone-300 bg-white px-3 py-2 text-sm text-stone-900"
                  >
                    {FORMATOS.map((f) => (
                      <option key={f} value={f}>
                        {f}
                      </option>
                    ))}
                  </select>
                </label>
              </div>

              <div className="grid gap-4 sm:grid-cols-2">
                <label className="block">
                  <span className="text-xs font-semibold uppercase tracking-wide text-stone-500">
                    Tema
                  </span>
                  <input
                    type="text"
                    value={tema}
                    onChange={(e) => setTema(e.target.value)}
                    placeholder="fermentação"
                    className="mt-1 w-full rounded-lg border border-stone-300 px-3 py-2 text-sm text-stone-900 placeholder:text-stone-400"
                  />
                </label>

                <label className="block">
                  <span className="text-xs font-semibold uppercase tracking-wide text-stone-500">
                    Orgânico ou pago
                  </span>
                  <select
                    value={pago}
                    onChange={(e) => setPago(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-stone-300 bg-white px-3 py-2 text-sm text-stone-900"
                  >
                    <option value="organico">orgânico</option>
                    <option value="pago">pago</option>
                  </select>
                </label>
              </div>

              <label className="block">
                <span className="text-xs font-semibold uppercase tracking-wide text-stone-500">
                  Hipótese
                </span>
                <input
                  type="text"
                  value={hipotese}
                  onChange={(e) => setHipotese(e.target.value)}
                  placeholder="dor concreta atrai leitor novo"
                  className="mt-1 w-full rounded-lg border border-stone-300 px-3 py-2 text-sm text-stone-900 placeholder:text-stone-400"
                />
                <span className="mt-1 block text-[11px] text-stone-400">
                  O que você espera que aconteça. É o que torna o resultado interpretável depois.
                </span>
              </label>
            </div>
          </div>

          <div className="rounded-xl border border-stone-200 bg-white px-5 py-5">
            <div className="space-y-4">
              <label className="block">
                <span className="text-xs font-semibold uppercase tracking-wide text-stone-500">
                  Destino do link
                </span>
                <input
                  type="text"
                  inputMode="url"
                  autoComplete="url"
                  value={destinoUrl}
                  onChange={(e) => setDestinoUrl(e.target.value)}
                  onBlur={() => {
                    const n = normalizarUrl(destinoUrl);
                    if (n) setDestinoUrl(n);
                  }}
                  required
                  aria-invalid={destinoInvalido}
                  placeholder="lepain.lojadepaes.com.br/insights/massa-inverno"
                  className={`mt-1 w-full rounded-lg border px-3 py-2 text-sm text-stone-900 placeholder:text-stone-400 ${
                    destinoInvalido ? 'border-rose-400' : 'border-stone-300'
                  }`}
                />
                <span className={`mt-1 block text-[11px] ${destinoInvalido ? 'text-rose-700' : 'text-stone-400'}`}>
                  {destinoInvalido
                    ? 'Isso não parece um endereço de site. Exemplo: inove4us.com.br/treinamento'
                    : 'Pode digitar sem https:// — ele é completado sozinho.'}
                </span>
              </label>

              <label className="block">
                <span className="text-xs font-semibold uppercase tracking-wide text-stone-500">
                  Identificador da peça
                </span>
                <input
                  type="text"
                  value={contentId}
                  onChange={(e) => setContentId(limparId(e.target.value))}
                  maxLength={ID_MAX}
                  aria-describedby="id-ajuda"
                  placeholder={slugSugerido || 'ig-massa-inverno'}
                  className="mt-1 w-full rounded-lg border border-stone-300 px-3 py-2 text-sm tabular-nums text-stone-900 placeholder:text-stone-400"
                />
                <span id="id-ajuda" className="mt-1 flex justify-between gap-3 text-[11px] text-stone-400">
                  <span>Até {ID_MAX} caracteres: letras minúsculas, números, hífen e sublinhado.</span>
                  <span className={`tabular-nums ${idFinal.length >= ID_MAX ? 'font-semibold text-amber-700' : ''}`}>
                    {idFinal.length}/{ID_MAX}
                  </span>
                </span>
                <span className="mt-1 block text-[11px] text-stone-400">
                  Vira o <code className="tabular-nums">utm_content</code> e o slug do link curto.
                  Deixe vazio para usar{' '}
                  <strong className="tabular-nums text-stone-600">{slugSugerido || '—'}</strong>.
                  Curto e estável: ele não deve mudar depois de publicado.
                </span>
              </label>

              <label className="flex items-start gap-2.5">
                <input
                  type="checkbox"
                  checked={criarLink}
                  onChange={(e) => setCriarLink(e.target.checked)}
                  className="mt-0.5 size-4 rounded border-stone-300"
                />
                <span className="text-sm leading-relaxed text-stone-700">
                  Criar o link rastreado junto
                  <span className="mt-0.5 block text-[11px] text-stone-400">
                    Sem o link, a peça entra na lista com atribuição fraca e nenhuma conversão é
                    creditada a ela.
                  </span>
                </span>
              </label>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-3">
            <button
              type="submit"
              disabled={!podeSalvar}
              className="inline-flex items-center gap-2 rounded-xl bg-emerald-500 px-5 py-2.5 text-sm font-semibold text-white transition hover:bg-emerald-600 disabled:cursor-not-allowed disabled:bg-stone-300"
            >
              {salvando && <Loader2 className="size-4 animate-spin" aria-hidden />}
              {salvando ? 'Salvando' : 'Criar peça e link'}
            </button>
            <Link
              href="/dashboard/crm/conteudo"
              className="text-sm font-medium text-stone-500 hover:text-stone-800"
            >
              Cancelar
            </Link>
          </div>
        </form>
      </div>
    </div>
  );
}
