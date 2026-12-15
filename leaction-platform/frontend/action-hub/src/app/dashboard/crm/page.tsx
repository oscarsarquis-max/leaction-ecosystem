'use client';

import { useCallback, useEffect, useMemo, useState, type FormEvent } from 'react';
import { Loader2, Lock, Search, X } from 'lucide-react';
import { useAuthGate } from '@/lib/require-hub-login';
import { crmFetch } from '@/lib/crm-fetch';

/*
 * Contrato de GET /api/crm/sessoes/grupos (prompt 161 do Cursor):
 * { ok, periodo:{desde,ate}, dim, total_sessoes, total_eventos, identificadas, com_origem,
 *   grupos:[{ chave, rotulo, sessoes, eventos, identificadas, ultima_em,
 *             amostra:[{ inicio_em, sistema, canal, ferramenta, instituicao, trafego, eventos }] }] }
 * Contagens podem vir como string (BIGINT do pg) — sempre Number().
 */
type Dim = 'sistema' | 'canal' | 'ferramenta' | 'instituicao' | 'trafego';

type Amostra = {
  inicio_em: string | null;
  sistema: string;
  canal: string;
  ferramenta: string;
  instituicao: string;
  trafego: string;
  eventos: number | string;
};

type Grupo = {
  chave: string;
  rotulo: string;
  sessoes: number | string;
  eventos: number | string;
  identificadas: number | string;
  ultima_em: string | null;
  amostra: Amostra[];
};

type Resposta = {
  ok: boolean;
  error?: string;
  periodo?: { desde: string; ate: string };
  total_sessoes?: number | string;
  total_eventos?: number | string;
  identificadas?: number | string;
  com_origem?: number | string;
  grupos?: Grupo[];
};

type Coleta = { sistema: string; ativo: boolean; estado: string };

type Filtro = { dim: Dim; chave: string; rotulo: string };

type Busca = { texto: string; desde: Date; ate: Date; filtros: Filtro[] };

const DIMS: { id: Dim; rotulo: string }[] = [
  { id: 'sistema', rotulo: 'Sistema' },
  { id: 'canal', rotulo: 'Canal' },
  { id: 'ferramenta', rotulo: 'Ferramenta' },
  { id: 'instituicao', rotulo: 'Instituição' },
  { id: 'trafego', rotulo: 'Tráfego' },
];

const CORES = ['#059669', '#2563eb', '#9333ea', '#d97706', '#0284c7', '#e11d48', '#78716c', '#a8a29e'];

const LOGIN_NEXT = '/dashboard/crm';
const LOGIN_REASON = 'Faça login para abrir o Action-Sponge.';
const DIA = 24 * 60 * 60 * 1000;

function num(v: unknown): number {
  const n = Number(v);
  return Number.isFinite(n) ? n : 0;
}

function haQuanto(iso: string | null | undefined): string {
  if (!iso) return '—';
  const t = Date.parse(iso);
  if (Number.isNaN(t)) return '—';
  const h = Math.floor((Date.now() - t) / 3_600_000);
  if (h < 1) return 'agora';
  if (h < 24) return `há ${h} h`;
  return `há ${Math.round(h / 24)} d`;
}

function dataCurta(d: Date): string {
  return new Intl.DateTimeFormat('pt-BR', {
    day: '2-digit',
    month: '2-digit',
    year: 'numeric',
    timeZone: 'America/Fortaleza',
  }).format(d);
}

/* ---------- busca contextual ---------- */

const SISTEMAS: [RegExp, string, string][] = [
  [/\blepain\b/, 'lepain', 'LePain'],
  [/\bloja\b|padaria da loja|lojadepaes/, 'lojadepaes', 'Loja de Pães'],
  [/\bschool\b|\bescolas?\b/, 'inove4us-school', 'inove4us School'],
  [/\binove|professor/, 'inove4us', 'inove4us'],
  [/\brecipo\b|food manager/, 'recipo', 'Recipo'],
  [/\brecipes\b|gest[aã]o/, 'recipes', 'Recipes'],
  [/\bcentral\b/, 'centraldopadeiro', 'Central do Padeiro'],
  [/chamelleon/, 'chamelleon', 'Chamelleon'],
];

const CANAIS: [RegExp, string, string][] = [
  [/instagram|\binsta\b/, 'instagram', 'Instagram'],
  [/\bbusca\b|google|pesquisa/, 'busca_organica', 'Busca orgânica'],
  [/whats/, 'whatsapp', 'WhatsApp'],
  [/\bdireto\b/, 'direto', 'Direto'],
  [/indica[cç][aã]o|refer[eê]ncia/, 'referencia', 'Indicação'],
];

const MESES = ['janeiro', 'fevereiro', 'marco', 'abril', 'maio', 'junho', 'julho', 'agosto', 'setembro', 'outubro', 'novembro', 'dezembro'];

function interpretar(texto: string, agora = new Date()): Busca | null {
  const t = texto
    .toLowerCase()
    .normalize('NFD')
    .replace(/[̀-ͯ]/g, '');
  const filtros: Filtro[] = [];

  const sis = SISTEMAS.find(([re]) => re.test(t));
  if (sis) filtros.push({ dim: 'sistema', chave: sis[1], rotulo: sis[2] });
  const can = CANAIS.find(([re]) => re.test(t));
  if (can) filtros.push({ dim: 'canal', chave: can[1], rotulo: can[2] });

  let desde: Date | null = null;
  let ate: Date | null = null;
  const mesIdx = MESES.findIndex((m) => t.includes(m));
  const datas = [...t.matchAll(/(\d{1,2})\/(\d{1,2})(?:\/(\d{2,4}))?/g)];

  if (datas.length) {
    const conv = (m: RegExpMatchArray) => {
      const ano = m[3] ? (m[3].length === 2 ? 2000 + Number(m[3]) : Number(m[3])) : agora.getFullYear();
      return new Date(ano, Number(m[2]) - 1, Number(m[1]));
    };
    desde = conv(datas[0]);
    ate = new Date((datas[1] ? conv(datas[1]) : desde).getTime() + DIA);
  } else if (mesIdx >= 0) {
    const ano = mesIdx > agora.getMonth() ? agora.getFullYear() - 1 : agora.getFullYear();
    desde = new Date(ano, mesIdx, 1);
    ate = new Date(ano, mesIdx + 1, 1);
  } else if (/mes passado/.test(t)) {
    desde = new Date(agora.getFullYear(), agora.getMonth() - 1, 1);
    ate = new Date(agora.getFullYear(), agora.getMonth(), 1);
  } else if (/semana passada/.test(t)) {
    ate = new Date(agora.getTime() - 7 * DIA);
    desde = new Date(agora.getTime() - 14 * DIA);
  } else if (/ultimos?\s+(\d+)\s+dias/.test(t)) {
    const n = Number(t.match(/ultimos?\s+(\d+)\s+dias/)![1]);
    desde = new Date(agora.getTime() - Math.min(n, 366) * DIA);
    ate = agora;
  }

  if (!desde || !ate) {
    if (!filtros.length) return null;
    desde = new Date(agora.getTime() - 90 * DIA);
    ate = agora;
  }
  return { texto, desde, ate, filtros };
}

/* ---------- página ---------- */

export default function SpongeVisaoPage() {
  const { hydrated, isAuthenticated, requireLogin } = useAuthGate();
  const [dim, setDim] = useState<Dim>('sistema');
  const [filtros, setFiltros] = useState<Filtro[]>([]);
  const [abertos, setAbertos] = useState<Record<string, boolean>>({});
  const [busca, setBusca] = useState<Busca | null>(null);
  const [textoBusca, setTextoBusca] = useState('');
  const [avisoBusca, setAvisoBusca] = useState<string | null>(null);
  const [dados, setDados] = useState<Resposta | null>(null);
  const [coleta, setColeta] = useState<Coleta[] | null>(null);
  const [carregando, setCarregando] = useState(true);
  const [erro, setErro] = useState<string | null>(null);

  const carregar = useCallback(async () => {
    setCarregando(true);
    setErro(null);
    try {
      const ate = busca ? busca.ate : new Date();
      const desde = busca ? busca.desde : new Date(ate.getTime() - 7 * DIA);
      const qs = new URLSearchParams({ dim, desde: desde.toISOString(), ate: ate.toISOString() });
      for (const f of filtros) qs.set(f.dim, f.chave);
      const resp = await crmFetch(`/api/crm/sessoes/grupos?${qs.toString()}`, { cache: 'no-store' });
      const data: Resposta = await resp.json();
      if (!resp.ok || !data.ok) {
        setErro(data.error || `falha ao carregar (${resp.status})`);
        setDados(null);
        return;
      }
      setDados(data);
    } catch (err) {
      setErro(err instanceof Error ? err.message : 'falha de rede');
      setDados(null);
    } finally {
      setCarregando(false);
    }
  }, [dim, filtros, busca]);

  // Vindo do Funil com ?sistema=…: abre a Visão já filtrada naquele sistema, agrupada por canal.
  useEffect(() => {
    const slug = (new URLSearchParams(window.location.search).get('sistema') || '').trim().toLowerCase();
    if (!slug) return;
    const nome = SISTEMAS.find(([, s]) => s === slug)?.[2] || slug;
    setFiltros([{ dim: 'sistema', chave: slug, rotulo: nome }]);
    setDim('canal');
  }, []);

  useEffect(() => {
    if (!hydrated) return;
    if (!isAuthenticated) requireLogin(LOGIN_NEXT, LOGIN_REASON);
  }, [hydrated, isAuthenticated, requireLogin]);

  useEffect(() => {
    if (!hydrated || !isAuthenticated) return;
    void carregar();
  }, [hydrated, isAuthenticated, carregar]);

  useEffect(() => {
    if (!hydrated || !isAuthenticated) return;
    crmFetch('/api/crm/qualidade', { cache: 'no-store' })
      .then((r) => r.json())
      .then((d) => setColeta(Array.isArray(d?.coleta) ? d.coleta : null))
      .catch(() => setColeta(null));
  }, [hydrated, isAuthenticated]);

  const grupos = useMemo(
    () => [...(dados?.grupos || [])].sort((a, b) => num(b.sessoes) - num(a.sessoes)),
    [dados]
  );
  const total = num(dados?.total_sessoes);
  const maior = grupos.length ? num(grupos[0].sessoes) : 1;
  const dimsLivres = DIMS.filter((d) => !filtros.some((f) => f.dim === d.id));
  const outrasCols = DIMS.filter((d) => d.id !== dim).slice(0, 3);

  const coletaResumo = useMemo(() => {
    if (!coleta) return null;
    const ativos = coleta.filter((c) => c.ativo);
    return {
      ok: ativos.filter((c) => c.estado === 'ok').length,
      ativos: ativos.length,
      aguardando: ativos.filter((c) => c.estado === 'aguardando_primeira_coleta').map((c) => c.sistema),
      paradas: ativos.filter((c) => c.estado === 'parada').map((c) => c.sistema),
    };
  }, [coleta]);

  function escolherDim(d: Dim) {
    setDim(d);
    setAbertos({});
  }

  function detalhar(g: Grupo) {
    const novo = [...filtros, { dim, chave: g.chave, rotulo: g.rotulo }];
    const proxima = DIMS.find((d) => !novo.some((f) => f.dim === d.id));
    setFiltros(novo);
    if (proxima) setDim(proxima.id);
    setAbertos({});
  }

  function tirarFiltro(i: number) {
    setFiltros(filtros.filter((_, j) => j !== i));
    setAbertos({});
  }

  function buscar(e: FormEvent) {
    e.preventDefault();
    const texto = textoBusca.trim();
    if (!texto) return;
    const b = interpretar(texto);
    if (!b) {
      setAvisoBusca(
        'Não reconheci período nem sistema. Tente: "LePain em novembro", "Loja vindas do Instagram de 01/11 a 15/11", "School mês passado".'
      );
      return;
    }
    setAvisoBusca(null);
    setBusca(b);
    setFiltros(b.filtros);
    const proxima = DIMS.find((d) => !b.filtros.some((f) => f.dim === d.id));
    setDim(proxima ? proxima.id : 'sistema');
    setAbertos({});
  }

  function limparBusca() {
    setBusca(null);
    setFiltros([]);
    setDim('sistema');
    setTextoBusca('');
    setAvisoBusca(null);
    setAbertos({});
  }

  if (!hydrated) {
    return (
      <div className="flex min-h-[50vh] items-center justify-center text-stone-500">
        <Loader2 className="size-5 animate-spin" aria-hidden />
      </div>
    );
  }

  if (!isAuthenticated) {
    return (
      <div className="flex min-h-[60vh] flex-col items-center justify-center gap-4 px-4 text-center">
        <span className="flex size-14 items-center justify-center rounded-2xl bg-emerald-50 text-emerald-600 ring-1 ring-emerald-200">
          <Lock className="size-7" aria-hidden />
        </span>
        <h1 className="text-xl font-bold text-stone-900">Action-Sponge</h1>
        <p className="max-w-md text-sm text-stone-500">O Action-Sponge só pode ser acessado com login no Action Hub.</p>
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

  const rotuloDim = DIMS.find((d) => d.id === dim)?.rotulo || '';
  const kpis = [
    {
      rotulo: busca ? 'Sessões no período' : 'Sessões · 7 dias',
      valor: dados ? String(total) : '—',
      nota: 'interno e testes fora',
      cor: 'border-t-emerald-500',
    },
    {
      rotulo: 'Identificadas',
      valor: dados ? String(num(dados.identificadas)) : '—',
      nota: 'com usuário ou conta',
      cor: 'border-t-blue-600',
    },
    {
      rotulo: 'Com origem',
      valor: dados ? String(num(dados.com_origem)) : '—',
      nota: 'canal declarado pelo sistema',
      cor: 'border-t-violet-600',
    },
    {
      rotulo: 'Coleta',
      valor: coletaResumo ? `${coletaResumo.ok} de ${coletaResumo.ativos}` : '—',
      nota: coletaResumo
        ? coletaResumo.paradas.length
          ? `parada: ${coletaResumo.paradas.join(', ')}`
          : coletaResumo.aguardando.length
            ? `aguardando 1ª coleta: ${coletaResumo.aguardando.join(', ')}`
            : 'todos os sistemas coletando'
        : 'sistemas ativos coletando',
      cor: coletaResumo && coletaResumo.paradas.length ? 'border-t-rose-500' : 'border-t-amber-500',
    },
  ];

  return (
    <div className="mx-auto max-w-7xl px-4 py-6 md:px-6">
      {/* indicadores */}
      <div className="mb-5 grid grid-cols-2 gap-3 lg:grid-cols-4">
        {kpis.map((k) => (
          <div key={k.rotulo} className={`rounded-xl border border-stone-200 border-t-[3px] bg-white px-4 py-3.5 ${k.cor}`}>
            <p className="text-[10.5px] font-semibold uppercase tracking-wider text-stone-500">{k.rotulo}</p>
            <p className="mt-1.5 text-2xl font-extrabold tabular-nums tracking-tight text-stone-900">{k.valor}</p>
            <p className="mt-0.5 truncate text-[11px] text-stone-400">{k.nota}</p>
          </div>
        ))}
      </div>

      {/* sessões agrupáveis */}
      <section className="overflow-hidden rounded-2xl border border-stone-200 bg-white">
        <div className="flex flex-wrap items-end justify-between gap-3 px-5 pb-3 pt-4">
          <div className="min-w-0">
            <h2 className="text-base font-bold text-stone-900">
              {busca ? 'Resultado da busca' : 'Sessões dos últimos 7 dias'}
            </h2>
            <p className="mt-0.5 text-xs tabular-nums text-stone-500">
              {dados ? `${total} sessões · ${num(dados.total_eventos)} eventos · ` : ''}
              agrupadas por {rotuloDim.toLowerCase()}
              {busca ? ` · ${dataCurta(busca.desde)} a ${dataCurta(new Date(busca.ate.getTime() - 1))}` : ''}
            </p>
          </div>
          <div role="group" aria-label="Agrupar por" className="flex flex-wrap items-center gap-1 rounded-xl bg-stone-100 p-1">
            <span className="px-2 text-[11px] font-semibold text-stone-500">Agrupar por</span>
            {DIMS.map((d) => {
              const bloqueada = filtros.some((f) => f.dim === d.id);
              const on = d.id === dim;
              return (
                <button
                  key={d.id}
                  type="button"
                  disabled={bloqueada}
                  onClick={() => escolherDim(d.id)}
                  className={`min-h-[30px] rounded-lg px-3 text-xs transition ${
                    on
                      ? 'bg-white font-bold text-emerald-900 shadow-sm'
                      : bloqueada
                        ? 'cursor-not-allowed text-stone-300'
                        : 'font-medium text-stone-600 hover:text-stone-900'
                  }`}
                >
                  {d.rotulo}
                </button>
              );
            })}
          </div>
        </div>

        {(filtros.length > 0 || busca) && (
          <div className="flex flex-wrap items-center gap-2 border-t border-stone-100 px-5 py-2.5">
            <span className="text-[11px] font-semibold text-stone-500">Filtrando:</span>
            {filtros.map((f, i) => (
              <span key={`${f.dim}:${f.chave}`} className="inline-flex items-center gap-1.5 rounded-full bg-emerald-50 px-2.5 py-1 text-xs font-semibold text-emerald-900 ring-1 ring-emerald-200">
                {DIMS.find((d) => d.id === f.dim)?.rotulo}: {f.rotulo}
                <button type="button" onClick={() => tirarFiltro(i)} aria-label={`Remover filtro ${f.rotulo}`} className="text-emerald-700 hover:text-emerald-950">
                  <X className="size-3" aria-hidden />
                </button>
              </span>
            ))}
            {busca && (
              <button type="button" onClick={limparBusca} className="ml-auto text-xs font-semibold text-emerald-700 hover:text-emerald-900">
                voltar aos últimos 7 dias
              </button>
            )}
          </div>
        )}

        <div className="overflow-x-auto">
          <div className="min-w-[760px]">
            <div className="grid grid-cols-[minmax(170px,2.2fr)_80px_minmax(0,1.4fr)_80px_110px_90px_110px] gap-3 border-y border-stone-200 bg-stone-50 px-5 py-2 text-[10.5px] font-bold uppercase tracking-wider text-stone-500">
              <span>{rotuloDim}</span>
              <span className="text-right">Sessões</span>
              <span>Participação</span>
              <span className="text-right">Eventos</span>
              <span className="text-right">Identificadas</span>
              <span className="text-right">Última</span>
              <span />
            </div>

            {erro && <p className="px-5 py-6 text-sm text-rose-800">Não foi possível carregar: {erro}</p>}

            {carregando && !dados ? (
              <div className="flex justify-center py-10 text-stone-400">
                <Loader2 className="size-5 animate-spin" aria-hidden />
              </div>
            ) : grupos.length === 0 && !erro ? (
              <p className="px-5 py-8 text-center text-sm text-stone-400">Nenhuma sessão neste recorte.</p>
            ) : (
              grupos.map((g, i) => {
                const aberto = Boolean(abertos[g.chave]);
                const n = num(g.sessoes);
                const ident = num(g.identificadas);
                const cor = CORES[i % CORES.length];
                return (
                  <div key={g.chave} className="border-b border-stone-100 last:border-0">
                    <div className={`grid grid-cols-[minmax(170px,2.2fr)_80px_minmax(0,1.4fr)_80px_110px_90px_110px] items-center gap-3 px-5 py-2.5 ${aberto ? 'bg-emerald-50/50' : ''}`}>
                      <button
                        type="button"
                        onClick={() => setAbertos({ ...abertos, [g.chave]: !aberto })}
                        aria-expanded={aberto}
                        className="flex min-w-0 items-center gap-2.5 text-left"
                      >
                        <span className="w-3 text-[11px] text-stone-400">{aberto ? '▾' : '▸'}</span>
                        <span className="size-2.5 shrink-0 rounded-[3px]" style={{ background: cor }} />
                        <span className="truncate text-[13.5px] font-semibold text-stone-900">{g.rotulo}</span>
                      </button>
                      <span className="text-right text-sm font-extrabold tabular-nums">{n}</span>
                      <span className="flex items-center gap-2">
                        <span className="h-1.5 grow overflow-hidden rounded-full bg-stone-100">
                          <span className="block h-full rounded-full" style={{ width: `${Math.max(3, Math.round((n / maior) * 100))}%`, background: cor }} />
                        </span>
                        <span className="w-10 text-[11.5px] tabular-nums text-stone-500">{total ? `${Math.round((n / total) * 100)}%` : '—'}</span>
                      </span>
                      <span className="text-right text-[13px] tabular-nums text-stone-700">{num(g.eventos)}</span>
                      <span className={`text-right text-[13px] tabular-nums ${ident ? 'text-emerald-800' : 'text-stone-400'}`}>
                        {ident ? `${ident} de ${n}` : '—'}
                      </span>
                      <span className="text-right text-xs tabular-nums text-stone-500">{haQuanto(g.ultima_em)}</span>
                      <span className="text-right">
                        {dimsLivres.length > 1 ? (
                          <button type="button" onClick={() => detalhar(g)} className="text-xs font-semibold text-emerald-700 hover:text-emerald-900">
                            detalhar →
                          </button>
                        ) : null}
                      </span>
                    </div>
                    {aberto && (
                      <div className="bg-stone-50 pb-3 pl-14 pr-5 pt-1">
                        {(g.amostra || []).map((s, j) => (
                          <div key={j} className="grid grid-cols-[80px_minmax(0,1fr)_minmax(0,1fr)_minmax(0,1fr)_60px] gap-3 border-b border-dashed border-stone-200 py-1.5 text-xs text-stone-700">
                            <span className="tabular-nums text-stone-500">{haQuanto(s.inicio_em)}</span>
                            {outrasCols.map((c) => (
                              <span key={c.id} className="truncate">{s[c.id]}</span>
                            ))}
                            <span className="text-right tabular-nums">{num(s.eventos)} ev.</span>
                          </div>
                        ))}
                        <p className="mt-2 text-xs text-stone-500">
                          {n > (g.amostra || []).length
                            ? `${(g.amostra || []).length} mais recentes de ${n}. `
                            : 'Todas as sessões do grupo. '}
                          {dimsLivres.length > 1 ? (
                            <button type="button" onClick={() => detalhar(g)} className="font-semibold text-emerald-700 hover:text-emerald-900">
                              Detalhar este grupo →
                            </button>
                          ) : null}
                        </p>
                      </div>
                    )}
                  </div>
                );
              })
            )}
          </div>
        </div>

        {/* limite de 7 dias e busca contextual */}
        <form onSubmit={buscar} className="flex flex-wrap items-center gap-3 border-t border-stone-200 bg-stone-50 px-5 py-3.5">
          <p className="min-w-[240px] flex-1 text-xs leading-relaxed text-stone-500">
            Aqui ficam só os <strong className="text-stone-700">últimos 7 dias</strong>. Para antes disso, busque pelo contexto.
          </p>
          <label className="flex min-w-[300px] flex-[2] items-center gap-2 rounded-xl border border-stone-300 bg-white px-3 py-2">
            <Search className="size-4 text-stone-400" aria-hidden />
            <input
              type="search"
              value={textoBusca}
              onChange={(e) => setTextoBusca(e.target.value)}
              placeholder="ex.: sessões do LePain vindas do Instagram em novembro"
              aria-label="Busca contextual de sessões"
              className="min-w-0 grow bg-transparent text-sm text-stone-900 outline-none placeholder:text-stone-400"
            />
            <button type="submit" className="rounded-lg bg-emerald-600 px-3 py-1 text-xs font-semibold text-white hover:bg-emerald-700">
              Buscar
            </button>
          </label>
          {avisoBusca && <p className="w-full text-xs text-amber-800">{avisoBusca}</p>}
        </form>
      </section>
    </div>
  );
}
