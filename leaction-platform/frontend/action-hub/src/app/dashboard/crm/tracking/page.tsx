'use client';

import { FormEvent, useCallback, useEffect, useMemo, useState } from 'react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import {
  ArrowLeft,
  ArrowUpRight,
  CalendarDays,
  Clock3,
  Download,
  Loader2,
  Lock,
  Percent,
  Plus,
  RotateCcw,
  Users,
  ChevronDown,
  type LucideIcon,
} from 'lucide-react';
import { useAuthGate } from '@/lib/require-hub-login';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  LabelList,
  Line,
  LineChart,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';

const COLOR_PRIMARY = '#123f2a';
const COLOR_SECONDARY = '#1f6f4a';
const COLOR_ACCENT = '#1f6f4a';
const COLOR_NEUTRAL = '#cbd5e1';
const LOJA_FILLS = ['#123f2a', '#1f6f4a', '#8a9a7b', '#c4a574', '#cbd5e1'];

type OrigemItem = {
  slug: string;
  nome: string;
  descricao?: string | null;
  ativo?: boolean;
  sessoes?: number;
  fonte?: string;
};

type LiveFeedItem = {
  id: string;
  ipHash: string;
  ferramenta: string;
  ferramentaKey: 'mesa' | 'solucionador' | 'home' | 'outro';
  tempoSessao: string;
  qtdEventos: number;
  instituicaoId: string | null;
  instituicaoNome: string | null;
  usuarioOrigemRef: string | null;
  usuarioNome: string | null;
};

type LiveFeedGroup = {
  key: string;
  instituicaoId: string | null;
  instituicaoNome: string;
  sessoes: number;
  eventos: number;
  items: LiveFeedItem[];
};

type DashboardViewModel = {
  kpis: {
    totalVisitas: number;
    taxaConversaoFreemium: number;
    tempoMedioUsoLabel: string;
    taxaRetencao: number;
    tendencias: { visitas: number; conversao: number; tempo: number; retencao: number };
  };
  evolucao: Array<{ dia: string; pageviews: number; eventos: number }>;
  dispositivos: Array<{ name: string; value: number; color: string }>;
  funil: Array<{ etapa: string; valor: number; fill: string }>;
  liveFeed: LiveFeedItem[];
  funilModelo?: string;
  isSchool?: boolean;
  isInove?: boolean;
  isLoja?: boolean;
  funilNota?: string | null;
  funilFallbackDe?: string | null;
  funilRotulos?: string[];
  funilRamos?: Array<{
    rotulo: string;
    sessoes: number;
    pct: number;
    sobre_sessoes: number;
    nota?: string;
  }>;
};

type HomologacaoResumo = {
  eventos: number;
  sessoes: number;
  visitas: number;
  desafios: number;
  planos: number;
  sessoesRecentes: Array<{ id: string; ferramenta: string; qtdEventos: number; usuario: string | null }>;
};

function mapHomologacao(api: any, chave: 'homologacao' | 'interno' = 'homologacao'): HomologacaoResumo | null {
  const h = api?.[chave];
  if (!h || typeof h !== 'object') return null;
  const f = h.funil || {};
  const resumo: HomologacaoResumo = {
    eventos: Number(f.total_eventos || 0),
    sessoes: Number(f.total_sessoes || 0),
    visitas: Number(f.visitas_home || 0),
    desafios: Number(f.desafios_estruturados || 0),
    planos: Number(f.planos_gerados || 0),
    sessoesRecentes: (Array.isArray(h.sessoes_recentes) ? h.sessoes_recentes : []).map((r: any) => ({
      id: String(r.id_sessao || ''),
      ferramenta: inferFerramenta(r.ultima_url, r.ultimo_evento).ferramenta,
      qtdEventos: Number(r.qtd_eventos || 0),
      usuario: r.usuario_nome ? String(r.usuario_nome) : r.usuario_origem_ref ? String(r.usuario_origem_ref) : null,
    })),
  };
  return resumo.eventos > 0 || resumo.sessoesRecentes.length ? resumo : null;
}

const BLOCO_ESTILO = {
  homologacao: {
    rotulo: 'Homologação',
    nota: 'testes funcionais externos, fora dos números acima',
    caixa: 'border-violet-200 bg-violet-50/60',
    selo: 'bg-violet-100 text-violet-800 ring-violet-200',
    texto: 'text-violet-950',
    suave: 'text-violet-700/80',
    link: 'text-violet-800',
    lista: 'divide-violet-100 ring-violet-100',
    pill: 'bg-violet-50 text-violet-800 ring-violet-100',
  },
  interno: {
    rotulo: 'Interno',
    nota: 'uso da equipe (conta administrativa), fora dos números acima',
    caixa: 'border-sky-200 bg-sky-50/60',
    selo: 'bg-sky-100 text-sky-800 ring-sky-200',
    texto: 'text-sky-950',
    suave: 'text-sky-700/80',
    link: 'text-sky-800',
    lista: 'divide-sky-100 ring-sky-100',
    pill: 'bg-sky-50 text-sky-800 ring-sky-100',
  },
} as const;

function BlocoAParte({
  tipo,
  resumo,
  aberto,
  onToggle,
}: {
  tipo: keyof typeof BLOCO_ESTILO;
  resumo: HomologacaoResumo;
  aberto: boolean;
  onToggle: () => void;
}) {
  const e = BLOCO_ESTILO[tipo];
  return (
    <section
      className={`mb-4 rounded-xl border p-4 shadow-sm ${e.caixa}`}
      aria-label={`${e.rotulo}, contado à parte`}
    >
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex min-w-0 items-center gap-3">
          <span
            className={`rounded-full px-2.5 py-1 text-[11px] font-semibold uppercase tracking-wide ring-1 ${e.selo}`}
          >
            {e.rotulo}
          </span>
          <p className={`text-sm ${e.texto}`}>
            <span className="font-semibold tabular-nums">{resumo.eventos}</span> eventos ·{' '}
            <span className="font-semibold tabular-nums">{resumo.sessoes}</span>{' '}
            {resumo.sessoes === 1 ? 'sessão' : 'sessões'}
            {resumo.desafios ? (
              <>
                {' '}· <span className="font-semibold tabular-nums">{resumo.desafios}</span>{' '}
                {resumo.desafios === 1 ? 'desafio' : 'desafios'}
              </>
            ) : null}
            {resumo.planos ? (
              <>
                {' '}· <span className="font-semibold tabular-nums">{resumo.planos}</span>{' '}
                {resumo.planos === 1 ? 'plano' : 'planos'}
              </>
            ) : null}
            <span className={e.suave}> — {e.nota}</span>
          </p>
        </div>
        {resumo.sessoesRecentes.length ? (
          <button
            type="button"
            onClick={onToggle}
            aria-expanded={aberto}
            className={`text-xs font-semibold hover:underline ${e.link}`}
          >
            {aberto ? 'Ocultar sessões' : `Ver sessões (${resumo.sessoesRecentes.length})`}
          </button>
        ) : null}
      </div>
      {aberto && resumo.sessoesRecentes.length ? (
        <ul className={`mt-3 divide-y rounded-lg bg-white/70 text-xs ring-1 ${e.lista}`}>
          {resumo.sessoesRecentes.map((r) => (
            <li key={r.id} className="grid grid-cols-[8rem_1fr_auto_4rem] items-center gap-3 px-3 py-2">
              <span className={`font-mono ${e.suave}`}>{r.id.slice(0, 12)}…</span>
              <span className={`truncate ${e.texto}`}>{r.usuario || '—'}</span>
              <span className={`justify-self-start rounded-full px-2 py-0.5 ring-1 ${e.pill}`}>
                {r.ferramenta}
              </span>
              <span className={`text-right tabular-nums ${e.texto}`}>{r.qtdEventos} evt</span>
            </li>
          ))}
        </ul>
      ) : null}
    </section>
  );
}

type UsoLinha = {
  chave: string;
  rotulo: string;
  eventos: number;
  sessoes: number;
  pessoas: number;
  pct_eventos: number;
};

type UsoResumo = {
  eventos: number;
  sessoes: number;
  pessoas: number;
  linhas: UsoLinha[];
};

const EMPTY_DASHBOARD: DashboardViewModel = {
  kpis: {
    totalVisitas: 0,
    taxaConversaoFreemium: 0,
    tempoMedioUsoLabel: '0s',
    taxaRetencao: 0,
    tendencias: { visitas: 0, conversao: 0, tempo: 0, retencao: 0 },
  },
  evolucao: [],
  dispositivos: [
    { name: 'Desktop', value: 0, color: COLOR_PRIMARY },
    { name: 'Mobile', value: 0, color: COLOR_ACCENT },
  ],
  funil: [
    { etapa: 'Home', valor: 0, fill: COLOR_PRIMARY },
    { etapa: 'Interesse (Clique)', valor: 0, fill: COLOR_SECONDARY },
    { etapa: 'Uso Real', valor: 0, fill: COLOR_ACCENT },
  ],
  liveFeed: [],
  isSchool: false,
  isInove: false,
};

function formatNumber(n: number): string {
  return new Intl.NumberFormat('pt-BR').format(n);
}

function funilDropoffs(funil: DashboardViewModel['funil']) {
  return funil.map((step, i) => {
    if (i === 0) return { ...step, convPct: 100, dropoffPct: 0 };
    const prev = funil[i - 1].valor;
    const conv = prev > 0 ? Math.round((step.valor / prev) * 1000) / 10 : 0;
    return {
      ...step,
      convPct: Math.min(100, conv),
      dropoffPct: Math.max(0, Math.round((100 - Math.min(100, conv)) * 10) / 10),
    };
  });
}

function inferFerramenta(url: string | null | undefined, evento: string | null | undefined) {
  const path = String(url || '').toLowerCase();
  const ev = String(evento || '').toLowerCase();
  if (ev.includes('pagamento_aprovado') || ev.includes('checkout_iniciar')) {
    return { ferramenta: 'Pagamento / assinatura', ferramentaKey: 'solucionador' as const };
  }
  if (ev.includes('plano_gerar') || path.includes('etapa=plano')) {
    return { ferramenta: 'Elaborou plano', ferramentaKey: 'solucionador' as const };
  }
  if (ev.includes('desafio_estruturar') || ev.includes('caminho_selecionar')) {
    return { ferramenta: 'Criou desafio', ferramentaKey: 'mesa' as const };
  }
  if (path.includes('/desafio')) {
    return { ferramenta: 'Desafio', ferramentaKey: 'mesa' as const };
  }
  if (path.includes('mesa') || ev.includes('mesa') || path.includes('/inovador')) {
    return { ferramenta: 'Mesa do Inovador', ferramentaKey: 'mesa' as const };
  }
  if (path.includes('solucionador') || path.includes('consultor') || ev.includes('solucionador')) {
    return { ferramenta: 'Solucionador', ferramentaKey: 'solucionador' as const };
  }
  if (!path || path.endsWith('/') || path.includes('/acesso') || path.includes('/home')) {
    return { ferramenta: 'Home', ferramentaKey: 'home' as const };
  }
  return { ferramenta: evento || 'Sessão', ferramentaKey: 'outro' as const };
}

function mapApiToDashboard(api: any): DashboardViewModel {
  const funil = api?.funil || {};
  const eng = api?.engajamento || {};
  const ret = api?.retencao || {};
  const dev = api?.dispositivos || {};
  const modelo = String(api?.funil_modelo || '');
  const isSchool =
    modelo === 'inove4us_school_b2b' || api?.sistema_origem === 'inove4us-school';
  const isLoja =
    modelo === 'lojadepaes_fornada' || api?.sistema_origem === 'lojadepaes';
  const isInove =
    !isSchool &&
    !isLoja &&
    (modelo.startsWith('inove4us_') || api?.sistema_origem === 'inove4us');

  const visitas = Number(funil.visitas_home || funil.total_sessoes || 0);
  const cliques = Number(
    isInove || isSchool
      ? funil.desafios_estruturados || funil.cliques_ferramentas || 0
      : funil.cliques_ferramentas || 0
  );
  const uso = Number(
    isInove || isSchool
      ? funil.planos_gerados || funil.acesso_ferramentas || 0
      : funil.acesso_ferramentas || 0
  );
  const pagamentos = Number(funil.pagamentos_aprovados || 0);
  const conv = Number(
    (isInove || isSchool
      ? funil.taxas_conversao?.plano_para_pagamento_pct ??
        funil.taxas_conversao?.home_para_uso_pct
      : funil.taxas_conversao?.home_para_uso_pct) || 0
  );
  const retencao = Number(ret.taxa_retencao_pct || 0);

  const avgMesa = Number(eng.mesa_do_inovador?.segundos || 0);
  const avgSol = Number(eng.solucionador?.segundos || 0);
  const amostrasMesa = Number(eng.mesa_do_inovador?.amostras || 0);
  const amostrasSol = Number(eng.solucionador?.amostras || 0);
  const amostraTotal = amostrasMesa + amostrasSol;
  const tempoMedioSeg =
    amostraTotal > 0
      ? (avgMesa * amostrasMesa + avgSol * amostrasSol) / amostraTotal
      : avgMesa || avgSol || 0;
  const mins = Math.floor(tempoMedioSeg / 60);
  const secs = Math.round(tempoMedioSeg % 60);
  const tempoLabel = mins > 0 ? `${mins}m ${secs}s` : `${secs}s`;

  const liveFeed: LiveFeedItem[] = (api?.sessoes_recentes || []).map((r: any) => {
    const tool = inferFerramenta(r.ultima_url, r.ultimo_evento);
    const instId = r.instituicao_id ? String(r.instituicao_id) : null;
    const userRef = r.usuario_origem_ref ? String(r.usuario_origem_ref) : null;
    const instNome = r.instituicao_nome ? String(r.instituicao_nome).trim() : '';
    const userNome = r.usuario_nome ? String(r.usuario_nome).trim() : '';
    return {
      id: String(r.id_sessao),
      ipHash: String(r.id_sessao).slice(0, 12) + '…',
      ferramenta: tool.ferramenta,
      ferramentaKey: tool.ferramentaKey,
      tempoSessao: `${Number(r.qtd_eventos || 0)} evt`,
      qtdEventos: Number(r.qtd_eventos || 0),
      instituicaoId: instId,
      instituicaoNome: instNome || instId,
      usuarioOrigemRef: userRef,
      usuarioNome: userNome || userRef,
    };
  });

  const evolucao = Array.isArray(api?.evolucao_acessos)
    ? api.evolucao_acessos.map((d: any) => ({
        dia: String(d.dia),
        pageviews: Number(d.pageviews || 0),
        eventos: Number(d.eventos || 0),
      }))
    : [];

  return {
    kpis: {
      totalVisitas: visitas,
      taxaConversaoFreemium: conv,
      tempoMedioUsoLabel: tempoLabel,
      taxaRetencao: retencao,
      tendencias: { visitas: 0, conversao: 0, tempo: 0, retencao: 0 },
    },
    evolucao,
    dispositivos: [
      { name: 'Desktop', value: Number(dev.desktop || 0), color: COLOR_PRIMARY },
      { name: 'Mobile', value: Number(dev.mobile || 0), color: COLOR_ACCENT },
      ...(Number(dev.desconhecido || 0) > 0
        ? [{ name: 'Desconhecido', value: Number(dev.desconhecido || 0), color: COLOR_NEUTRAL }]
        : []),
    ],
    funil: isLoja
      ? (Array.isArray(api?.funil_etapas) && api.funil_etapas.length
          ? api.funil_etapas
          : [
              { rotulo: 'Visita', sessoes: visitas },
              { rotulo: 'Escolha', sessoes: 0 },
              { rotulo: 'Pedido enviado', sessoes: 0 },
              { rotulo: 'Aceite da padaria', sessoes: 0 },
              { rotulo: 'Pagamento', sessoes: 0 },
            ]
        ).map((etapa: { rotulo?: string; sessoes?: number }, index: number) => ({
          etapa: String(etapa.rotulo || ''),
          valor: Number(etapa.sessoes || 0),
          fill: LOJA_FILLS[index % LOJA_FILLS.length],
        }))
      : isSchool
        ? [
            { etapa: 'Acesso', valor: visitas, fill: COLOR_PRIMARY },
            { etapa: 'Login', valor: cliques, fill: COLOR_SECONDARY },
            { etapa: 'Checkout', valor: uso, fill: COLOR_ACCENT },
            { etapa: 'Pagou', valor: pagamentos, fill: COLOR_NEUTRAL },
          ]
        : isInove
          ? [
              { etapa: 'Acesso / Mesa', valor: visitas, fill: COLOR_PRIMARY },
              { etapa: 'Criou desafio', valor: cliques, fill: COLOR_SECONDARY },
              { etapa: 'Elaborou plano', valor: uso, fill: COLOR_ACCENT },
              {
                etapa: 'Pagou / assinou',
                valor: pagamentos,
                fill: COLOR_NEUTRAL,
              },
            ]
          : (Array.isArray(api?.funil_etapas) && api.funil_etapas.length
              ? api.funil_etapas.map(
                  (etapa: { rotulo?: string; sessoes?: number }, index: number) => ({
                    etapa: String(etapa.rotulo || ''),
                    valor: Number(etapa.sessoes || 0),
                    fill: [COLOR_PRIMARY, COLOR_SECONDARY, COLOR_ACCENT, COLOR_NEUTRAL][index % 4],
                  })
                )
              : [
                  { etapa: 'Visita', valor: visitas, fill: COLOR_PRIMARY },
                  { etapa: 'Acesso', valor: cliques, fill: COLOR_SECONDARY },
                  { etapa: 'Uso', valor: uso, fill: COLOR_ACCENT },
                ]),
    liveFeed,
    funilModelo: modelo,
    isSchool,
    isInove,
    isLoja,
    funilNota: isLoja
      ? String(
          api?.funil_nota ||
            'Pedido enviado não reserva a fornada. O aceite da padaria é que ocupa a data.'
        )
      : null,
    funilRamos: isLoja && Array.isArray(api?.funil_ramos) ? api.funil_ramos : [],
    funilFallbackDe: api?.fallbackDe ? String(api.fallbackDe) : null,
    funilRotulos: Array.isArray(api?.funil_etapas)
      ? api.funil_etapas
          .map((e: { rotulo?: string }) => String(e.rotulo || ''))
          .filter(Boolean)
      : [],
  };
}

function groupLiveFeed(items: LiveFeedItem[]): LiveFeedGroup[] {
  const map = new Map<string, LiveFeedGroup>();
  const order: string[] = [];
  for (const item of items) {
    const key = item.instituicaoId || '__none__';
    let group = map.get(key);
    if (!group) {
      group = {
        key,
        instituicaoId: item.instituicaoId,
        instituicaoNome: item.instituicaoId
          ? item.instituicaoNome || item.instituicaoId
          : 'Sem instituição',
        sessoes: 0,
        eventos: 0,
        items: [],
      };
      map.set(key, group);
      order.push(key);
    }
    group.items.push(item);
    group.sessoes += 1;
    group.eventos += item.qtdEventos;
  }
  const named = order.filter((k) => k !== '__none__').map((k) => map.get(k)!);
  const none = map.get('__none__');
  return none ? [...named, none] : named;
}

export default function CrmTrackingConversionPage() {
  const router = useRouter();
  const { hydrated, isAuthenticated, requireLogin } = useAuthGate();
  const [loading, setLoading] = useState(true);
  const [data, setData] = useState<DashboardViewModel | null>(null);
  const [origens, setOrigens] = useState<OrigemItem[]>([]);
  const [sistema, setSistema] = useState('inove4us');
  const [loadError, setLoadError] = useState('');
  const [showNovaOrigem, setShowNovaOrigem] = useState(false);
  const [novaSlug, setNovaSlug] = useState('');
  const [novaNome, setNovaNome] = useState('');
  const [novaDesc, setNovaDesc] = useState('');
  const [savingOrigem, setSavingOrigem] = useState(false);
  const [origemMsg, setOrigemMsg] = useState('');
  const [filtroInstituicao, setFiltroInstituicao] = useState('');
  const [uso, setUso] = useState<UsoResumo | null>(null);
  const [homo, setHomo] = useState<HomologacaoResumo | null>(null);
  const [homoAberto, setHomoAberto] = useState(false);
  const [interno, setInterno] = useState<HomologacaoResumo | null>(null);
  const [internoAberto, setInternoAberto] = useState(false);
  const [incluirTeste, setIncluirTeste] = useState(false);

  useEffect(() => {
    if (!hydrated) return;
    if (!isAuthenticated) {
      requireLogin(
        '/dashboard/crm/tracking',
        'Faça login para acessar o Action-Sponge Analytics.'
      );
    }
  }, [hydrated, isAuthenticated, requireLogin]);

  useEffect(() => {
    const qs = new URLSearchParams(window.location.search);
    const inst = qs.get('instituicao_id');
    setFiltroInstituicao(inst?.trim() || '');
    const origem = (qs.get('sistema') || '').trim().toLowerCase();
    if (origem) setSistema(origem);
  }, []);

  const liveFeedGroups = useMemo(
    () => groupLiveFeed(data?.liveFeed || []),
    [data?.liveFeed]
  );

  const loadOrigens = useCallback(async () => {
    const res = await fetch('/api/crm/origens', { cache: 'no-store' });
    const json = await res.json().catch(() => ({}));
    if (!res.ok || !json?.ok) {
      throw new Error(json?.error || 'Falha ao listar origens');
    }
    const list: OrigemItem[] = Array.isArray(json.origens) ? json.origens : [];
    setOrigens(list);
    return list;
  }, []);

  const loadDashboard = useCallback(async (sistemaAtual: string, comTeste: boolean) => {
    const qs = new URLSearchParams();
    qs.set('sistema', sistemaAtual);
    if (comTeste) qs.set('incluir_teste', '1');
    if (typeof window !== 'undefined') {
      const inst = new URLSearchParams(window.location.search).get('instituicao_id');
      if (inst && inst.trim()) qs.set('instituicao_id', inst.trim());
    }
    const res = await fetch(
      `/api/crm/dashboard/funil-freemium?${qs.toString()}`,
      { cache: 'no-store' }
    );
    const json = await res.json().catch(() => ({}));
    if (!res.ok || json?.ok === false) {
      throw new Error(json?.error || 'Falha ao carregar analytics');
    }
    setData(mapApiToDashboard(json));
    setHomo(mapHomologacao(json, 'homologacao'));
    setInterno(mapHomologacao(json, 'interno'));

    const usoQs = new URLSearchParams(qs);
    const usoRes = await fetch(`/api/crm/uso?${usoQs.toString()}`, { cache: 'no-store' });
    const usoJson = await usoRes.json().catch(() => ({}));
    if (usoRes.ok && usoJson?.ok !== false) {
      const funcs = Array.isArray(usoJson.funcionalidades) ? usoJson.funcionalidades : [];
      const outros = usoJson.outros && Number(usoJson.outros.eventos) > 0 ? [usoJson.outros] : [];
      setUso({
        eventos: Number(usoJson.totais?.eventos || 0),
        sessoes: Number(usoJson.totais?.sessoes || 0),
        pessoas: Number(usoJson.totais?.pessoas || 0),
        linhas: [...funcs, ...outros].map((f: UsoLinha) => ({
          chave: String(f.chave || ''),
          rotulo: String(f.rotulo || f.chave || 'Outro'),
          eventos: Number(f.eventos || 0),
          sessoes: Number(f.sessoes || 0),
          pessoas: Number(f.pessoas || 0),
          pct_eventos: Number(f.pct_eventos || 0),
        })),
      });
    } else {
      setUso(null);
    }
  }, []);

  useEffect(() => {
    if (!hydrated || !isAuthenticated) return;
    let cancelled = false;

    async function boot() {
      try {
        const list = await loadOrigens();
        if (cancelled || !list.length) return;
        if (!list.some((o) => o.slug === sistema)) {
          setSistema(list.find((o) => o.slug === 'inove4us')?.slug || list[0].slug);
        }
      } catch (err) {
        if (!cancelled) {
          setLoadError(err instanceof Error ? err.message : 'Erro ao listar origens');
        }
      }
    }

    void boot();
    return () => {
      cancelled = true;
    };
  }, [hydrated, isAuthenticated, loadOrigens, sistema]);

  useEffect(() => {
    if (!hydrated || !isAuthenticated || !sistema) return;
    let cancelled = false;
    async function reload() {
      setLoading(true);
      setLoadError('');
      try {
        await loadDashboard(sistema, incluirTeste);
      } catch (err) {
        if (!cancelled) {
          setData(EMPTY_DASHBOARD);
          setHomo(null);
          setInterno(null);
          setLoadError(err instanceof Error ? err.message : 'Erro ao carregar');
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    }
    void reload();
    return () => {
      cancelled = true;
    };
  }, [sistema, incluirTeste, hydrated, isAuthenticated, loadDashboard]);

  async function handleCreateOrigem(e: FormEvent) {
    e.preventDefault();
    setSavingOrigem(true);
    setOrigemMsg('');
    try {
      const res = await fetch('/api/crm/origens', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          slug: novaSlug,
          nome: novaNome || novaSlug,
          descricao: novaDesc,
        }),
      });
      const json = await res.json().catch(() => ({}));
      if (!res.ok || !json?.ok) {
        throw new Error(json?.error || 'Não foi possível cadastrar a origem');
      }
      const slug = String(json.origem?.slug || novaSlug).toLowerCase();
      await loadOrigens();
      setSistema(slug);
      setShowNovaOrigem(false);
      setNovaSlug('');
      setNovaNome('');
      setNovaDesc('');
      setOrigemMsg(`Origem “${json.origem?.nome || slug}” disponível para análise.`);
    } catch (err) {
      setOrigemMsg(err instanceof Error ? err.message : 'Erro ao cadastrar');
    } finally {
      setSavingOrigem(false);
    }
  }

  const funilComDropoff = useMemo(
    () => funilDropoffs(data?.funil ?? EMPTY_DASHBOARD.funil),
    [data]
  );

  const deviceTotal = useMemo(() => {
    const list = data?.dispositivos ?? EMPTY_DASHBOARD.dispositivos;
    return list.reduce((acc, d) => acc + d.value, 0) || 1;
  }, [data]);

  const origemAtual = origens.find((o) => o.slug === sistema);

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
        <div>
          <h1 className="text-xl font-bold text-stone-900">Analytics protegido</h1>
          <p className="mt-1 max-w-md text-sm text-stone-500">
            O Action-Sponge Analytics só pode ser acessado com login no ActionHub.
          </p>
        </div>
        <button
          type="button"
          onClick={() =>
            requireLogin(
              '/dashboard/crm/tracking',
              'Faça login para acessar o Action-Sponge Analytics.'
            )
          }
          className="rounded-xl bg-emerald-500 px-5 py-2.5 text-sm font-semibold text-white transition hover:bg-emerald-600"
        >
          Ir para login
        </button>
        <button
          type="button"
          onClick={() => router.push('/')}
          className="text-sm font-medium text-stone-500 hover:text-stone-800"
        >
          Voltar à home
        </button>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-slate-50 text-slate-800">
      <div className="mx-auto max-w-7xl px-4 py-8 md:px-6 md:py-10">
        <header className="mb-8 flex flex-col gap-4">
          <div className="min-w-0">
            <Link
              href="/"
              className="mb-3 inline-flex items-center gap-1.5 text-sm font-medium text-slate-500 transition hover:text-emerald-800"
            >
              <ArrowLeft className="size-4" aria-hidden />
              Voltar ao Action Hub
            </Link>
            <div className="min-w-0">
              <h1 className="text-2xl font-bold tracking-tight text-stone-900 md:text-3xl">
                Action-Sponge Analytics
              </h1>
              <p className="mt-1 text-sm text-stone-500">
                CRM · Funil PLG · Análise por origem
                {origemAtual ? ` · ${origemAtual.nome}` : ''}
              </p>
            </div>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <Link
              href="/dashboard/crm/pos-venda"
              className="inline-flex items-center gap-2 rounded-lg border border-slate-200 bg-white px-3.5 py-2 text-sm font-medium text-slate-700 shadow-sm hover:bg-slate-50"
            >
              Pós-venda
            </Link>
            <Link
              href="/dashboard/crm/uso"
              className="inline-flex items-center gap-2 rounded-lg border border-slate-200 bg-white px-3.5 py-2 text-sm font-medium text-slate-700 shadow-sm hover:bg-slate-50"
            >
              Uso
            </Link>
            <Link
              href="/dashboard/crm/qualidade"
              className="inline-flex items-center gap-2 rounded-lg border border-slate-200 bg-white px-3.5 py-2 text-sm font-medium text-slate-700 shadow-sm hover:bg-slate-50"
            >
              Qualidade do dado
            </Link>
            <Link
              href="/dashboard/crm/contas"
              className="inline-flex items-center gap-2 rounded-lg border border-slate-200 bg-white px-3.5 py-2 text-sm font-medium text-slate-700 shadow-sm hover:bg-slate-50"
            >
              Contas
            </Link>
            <label className="inline-flex items-center gap-2 rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm shadow-sm">
              <span className="text-xs font-semibold uppercase tracking-wide text-slate-400">
                Origem
              </span>
              <select
                value={sistema}
                onChange={(e) => setSistema(e.target.value)}
                className="min-w-[10rem] border-0 bg-transparent text-sm font-semibold text-slate-800 outline-none"
              >
                {origens.length === 0 ? (
                  <option value={sistema}>{sistema}</option>
                ) : (
                  origens.map((o) => (
                    <option key={o.slug} value={o.slug}>
                      {o.nome}
                      {typeof o.sessoes === 'number' ? ` (${o.sessoes})` : ''}
                    </option>
                  ))
                )}
              </select>
            </label>
            <button
              type="button"
              onClick={() => {
                setShowNovaOrigem((v) => !v);
                setOrigemMsg('');
              }}
              className="inline-flex items-center gap-2 rounded-lg border border-emerald-200 bg-emerald-50 px-3.5 py-2 text-sm font-semibold text-emerald-800 transition hover:bg-emerald-100"
            >
              <Plus className="size-4" aria-hidden />
              Nova origem
            </button>
            <button
              type="button"
              aria-pressed={incluirTeste}
              onClick={() => setIncluirTeste((v) => !v)}
              title="Contas e escolas de teste não entram nos números"
              className={`inline-flex items-center gap-2 rounded-lg border px-3.5 py-2 text-sm font-medium shadow-sm transition ${
                incluirTeste
                  ? 'border-slate-400 bg-slate-100 text-slate-800'
                  : 'border-slate-200 bg-white text-slate-600 hover:bg-slate-50'
              }`}
            >
              <span
                className={`inline-block size-2 rounded-full ${incluirTeste ? 'bg-slate-500' : 'bg-slate-300'}`}
                aria-hidden
              />
              {incluirTeste ? 'Mostrando testes' : 'Incluir testes'}
            </button>
            <button
              type="button"
              className="inline-flex items-center gap-2 rounded-lg border border-slate-200 bg-white px-3.5 py-2 text-sm font-medium text-slate-700 shadow-sm"
            >
              <CalendarDays className="size-4 text-slate-500" aria-hidden />
              Últimos 30 Dias
            </button>
            <button
              type="button"
              className="inline-flex items-center gap-2 rounded-lg border border-slate-200 bg-white px-3.5 py-2 text-sm font-medium text-slate-700 shadow-sm"
              title="Exportar (em breve)"
            >
              <Download className="size-4 text-slate-500" aria-hidden />
              Exportar
            </button>
          </div>
        </header>

        {showNovaOrigem ? (
          <form
            onSubmit={handleCreateOrigem}
            className="mb-6 rounded-xl border border-emerald-200 bg-white p-5 shadow-sm"
          >
            <h2 className="text-base font-semibold text-slate-900">Cadastrar origem</h2>
            <p className="mt-1 text-xs text-slate-500">
              O slug vira o <code>sistema_origem</code> enviado pelos sensores S2S.
            </p>
            <div className="mt-4 grid gap-3 md:grid-cols-3">
              <label className="text-sm">
                <span className="mb-1 block text-xs font-semibold uppercase text-slate-500">
                  Slug
                </span>
                <input
                  required
                  value={novaSlug}
                  onChange={(e) => setNovaSlug(e.target.value)}
                  placeholder="ex: inove4us"
                  className="w-full rounded-lg border border-slate-200 px-3 py-2"
                />
              </label>
              <label className="text-sm">
                <span className="mb-1 block text-xs font-semibold uppercase text-slate-500">
                  Nome
                </span>
                <input
                  required
                  value={novaNome}
                  onChange={(e) => setNovaNome(e.target.value)}
                  placeholder="ex: inove4us"
                  className="w-full rounded-lg border border-slate-200 px-3 py-2"
                />
              </label>
              <label className="text-sm">
                <span className="mb-1 block text-xs font-semibold uppercase text-slate-500">
                  Descrição
                </span>
                <input
                  value={novaDesc}
                  onChange={(e) => setNovaDesc(e.target.value)}
                  placeholder="opcional"
                  className="w-full rounded-lg border border-slate-200 px-3 py-2"
                />
              </label>
            </div>
            <div className="mt-4 flex flex-wrap items-center gap-3">
              <button
                type="submit"
                disabled={savingOrigem}
                className="rounded-lg bg-emerald-500 px-4 py-2 text-sm font-semibold text-white hover:bg-emerald-600 disabled:opacity-60"
              >
                {savingOrigem ? 'Salvando…' : 'Salvar origem'}
              </button>
              <button
                type="button"
                onClick={() => setShowNovaOrigem(false)}
                className="text-sm font-medium text-slate-500 hover:text-slate-800"
              >
                Cancelar
              </button>
            </div>
          </form>
        ) : null}

        {origemMsg ? (
          <p className="mb-4 rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-sm text-emerald-800">
            {origemMsg}
          </p>
        ) : null}
        {loadError ? (
          <p className="mb-4 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-800">
            {loadError}
          </p>
        ) : null}

        <section className="mb-6 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          {loading ? (
            <>
              <SkeletonKpi />
              <SkeletonKpi />
              <SkeletonKpi />
              <SkeletonKpi />
            </>
          ) : (
            <>
              <KpiCard
                icon={Users}
                label="Total de Visitas"
                value={formatNumber(data!.kpis.totalVisitas)}
                trend={data!.kpis.tendencias.visitas}
              />
              <KpiCard
                icon={Percent}
                label="Taxa de Conversão"
                value={`${data!.kpis.taxaConversaoFreemium}%`}
                trend={data!.kpis.tendencias.conversao}
                accent
              />
              <KpiCard
                icon={Clock3}
                label="Tempo Médio de Uso"
                value={data!.kpis.tempoMedioUsoLabel}
                trend={data!.kpis.tendencias.tempo}
              />
              <KpiCard
                icon={RotateCcw}
                label="Taxa de Retenção"
                value={`${data!.kpis.taxaRetencao}%`}
                trend={data!.kpis.tendencias.retencao}
              />
            </>
          )}
        </section>

        {!loading && homo ? (
          <BlocoAParte
            tipo="homologacao"
            resumo={homo}
            aberto={homoAberto}
            onToggle={() => setHomoAberto((v) => !v)}
          />
        ) : null}
        {!loading && interno ? (
          <BlocoAParte
            tipo="interno"
            resumo={interno}
            aberto={internoAberto}
            onToggle={() => setInternoAberto((v) => !v)}
          />
        ) : null}

        <section className="mb-6 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="mb-3 flex flex-wrap items-end justify-between gap-2">
            <div>
              <h2 className="text-base font-semibold text-slate-900">Uso real</h2>
              <p className="text-xs text-slate-500">
                Tudo o que aconteceu nesta origem nos últimos 30 dias — não só o funil de conversão.
              </p>
            </div>
            {!loading && uso ? (
              <p className="text-xs text-slate-500">
                {formatNumber(uso.eventos)} eventos · {formatNumber(uso.sessoes)} sessões ·{' '}
                {formatNumber(uso.pessoas)} pessoas
              </p>
            ) : null}
          </div>
          {loading ? (
            <SkeletonChart height={88} />
          ) : !uso || uso.linhas.length === 0 ? (
            <p className="py-4 text-sm text-slate-500">Nenhum uso registrado nesta origem ainda.</p>
          ) : (
            <ul className="grid gap-2 sm:grid-cols-2 xl:grid-cols-3">
              {uso.linhas.map((linha) => (
                <li
                  key={linha.chave}
                  className="rounded-lg border border-slate-100 bg-slate-50/70 px-3 py-2.5"
                >
                  <div className="flex items-baseline justify-between gap-2">
                    <span className="text-sm font-semibold text-stone-900">{linha.rotulo}</span>
                    <span className="tabular-nums text-sm font-bold text-emerald-800">
                      {formatNumber(linha.eventos)}
                    </span>
                  </div>
                  <p className="mt-0.5 text-xs text-slate-500">
                    {linha.pct_eventos}% dos eventos · {formatNumber(linha.sessoes)} sessões
                    {linha.pessoas ? ` · ${formatNumber(linha.pessoas)} pessoas` : ''}
                  </p>
                </li>
              ))}
            </ul>
          )}
        </section>

        <section className="mb-6 grid gap-4 lg:grid-cols-3">
          <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm lg:col-span-2">
            <div className="mb-4">
              <h2 className="text-base font-semibold text-slate-900">Evolução de Acessos</h2>
              <p className="text-xs text-slate-500">Pageviews e eventos · origem selecionada</p>
            </div>
            {loading ? (
              <SkeletonChart height={280} />
            ) : (
              <div className="h-[280px] w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart
                    data={data!.evolucao}
                    margin={{ top: 8, right: 12, left: 0, bottom: 0 }}
                  >
                    <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#e2e8f0" />
                    <XAxis
                      dataKey="dia"
                      tick={{ fill: '#94a3b8', fontSize: 11 }}
                      axisLine={{ stroke: '#e2e8f0' }}
                      tickLine={false}
                    />
                    <YAxis
                      tick={{ fill: '#94a3b8', fontSize: 11 }}
                      axisLine={false}
                      tickLine={false}
                      width={40}
                    />
                    <Tooltip
                      contentStyle={{
                        borderRadius: 10,
                        border: '1px solid #e2e8f0',
                        boxShadow: '0 4px 12px rgba(15,23,42,0.06)',
                        fontSize: 12,
                      }}
                    />
                    <Line
                      type="monotone"
                      dataKey="pageviews"
                      name="Pageviews"
                      stroke={COLOR_PRIMARY}
                      strokeWidth={2.5}
                      dot={false}
                      activeDot={{ r: 5, fill: COLOR_SECONDARY }}
                    />
                    <Line
                      type="monotone"
                      dataKey="eventos"
                      name="Eventos"
                      stroke={COLOR_SECONDARY}
                      strokeWidth={1.75}
                      strokeOpacity={0.55}
                      dot={false}
                      activeDot={{ r: 4 }}
                    />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            )}
          </div>

          <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
            <div className="mb-4">
              <h2 className="text-base font-semibold text-slate-900">Origem de Dispositivos</h2>
              <p className="text-xs text-slate-500">Desktop vs Mobile</p>
            </div>
            {loading ? (
              <SkeletonChart height={280} />
            ) : (
              <>
                <div className="mx-auto h-[200px] w-full max-w-[220px]">
                  <ResponsiveContainer width="100%" height="100%">
                    <PieChart>
                      <Pie
                        data={data!.dispositivos}
                        dataKey="value"
                        nameKey="name"
                        cx="50%"
                        cy="50%"
                        innerRadius={58}
                        outerRadius={82}
                        paddingAngle={3}
                        strokeWidth={0}
                      >
                        {data!.dispositivos.map((entry) => (
                          <Cell key={entry.name} fill={entry.color} />
                        ))}
                      </Pie>
                      <Tooltip
                        formatter={(value) => {
                          const n = typeof value === 'number' ? value : Number(value) || 0;
                          return [
                            `${formatNumber(n)} (${Math.round((n / deviceTotal) * 100)}%)`,
                            'Sessões',
                          ];
                        }}
                        contentStyle={{
                          borderRadius: 10,
                          border: '1px solid #e2e8f0',
                          fontSize: 12,
                        }}
                      />
                    </PieChart>
                  </ResponsiveContainer>
                </div>
                <ul className="mt-3 space-y-2">
                  {data!.dispositivos.map((d) => (
                    <li
                      key={d.name}
                      className="flex items-center justify-between text-sm text-slate-600"
                    >
                      <span className="inline-flex items-center gap-2">
                        <span
                          className="size-2.5 rounded-full"
                          style={{ backgroundColor: d.color }}
                          aria-hidden
                        />
                        {d.name}
                      </span>
                      <span className="font-semibold tabular-nums text-slate-900">
                        {Math.round((d.value / deviceTotal) * 100)}%
                        <span className="ml-1.5 font-normal text-slate-400">
                          ({formatNumber(d.value)})
                        </span>
                      </span>
                    </li>
                  ))}
                </ul>
              </>
            )}
          </div>
        </section>

        <section className="grid gap-4 lg:grid-cols-2">
          <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
            <div className="mb-4 flex flex-wrap items-end justify-between gap-2">
              <div>
                <h2 className="text-base font-semibold text-slate-900">
                  {data?.isLoja
                    ? 'Funil da Loja de Pães'
                    : data?.isSchool
                      ? 'Funil de Conversão (B2B School)'
                      : data?.isInove
                        ? 'Funil de Conversão (PLG)'
                        : 'Funil de Conversão (PLG)'}
                </h2>
                <p className="text-xs text-slate-500">
                  {data?.isLoja
                    ? 'Visita → Escolha → Pedido enviado → Aceite da padaria → Pagamento'
                    : data?.isSchool
                      ? 'Acesso → Login → Checkout → Pagou'
                      : data?.isInove
                        ? 'Acesso → Criou desafio → Elaborou plano → Pagou'
                        : data?.funilRotulos && data.funilRotulos.length
                          ? data.funilRotulos.join(' → ')
                          : 'Visita → Acesso → Uso'}
                </p>
                {data?.isLoja && data.funilNota ? (
                  <p className="mt-1 max-w-md text-xs font-medium text-slate-700">
                    {data.funilNota}
                  </p>
                ) : null}
                {data?.funilFallbackDe ? (
                  <p className="mt-1.5 inline-flex max-w-md items-start gap-1.5 rounded-lg bg-amber-50 px-2.5 py-1.5 text-xs leading-relaxed text-amber-900 ring-1 ring-amber-200">
                    <span aria-hidden>⚠</span>
                    <span>
                      Funil genérico. Este sistema ainda não tem etapas próprias, então estas
                      contam visita, acesso e uso — não o caminho real dele.
                    </span>
                  </p>
                ) : null}
              </div>
              {!loading ? (
                <div className="flex flex-wrap gap-1.5">
                  {funilComDropoff.slice(1).map((step) => (
                    <span
                      key={step.etapa}
                      className="rounded-full border border-slate-200 bg-slate-50 px-2 py-0.5 text-[10px] font-semibold text-slate-600"
                    >
                      {step.etapa.split(' ')[0]}: {step.convPct}%
                      <span className="ml-1 font-medium text-slate-400">
                        (−{step.dropoffPct}%)
                      </span>
                    </span>
                  ))}
                </div>
              ) : null}
            </div>
            {loading ? (
              <SkeletonChart height={240} />
            ) : (
              <div className="h-[240px] w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart
                    layout="vertical"
                    data={funilComDropoff}
                    margin={{ top: 4, right: 48, left: 8, bottom: 4 }}
                  >
                    <CartesianGrid strokeDasharray="3 3" horizontal={false} stroke="#e2e8f0" />
                    <XAxis type="number" hide />
                    <YAxis
                      type="category"
                      dataKey="etapa"
                      width={120}
                      tick={{ fill: '#475569', fontSize: 12, fontWeight: 500 }}
                      axisLine={false}
                      tickLine={false}
                    />
                    <Tooltip
                      formatter={(value, _name, item) => {
                        const n = typeof value === 'number' ? value : Number(value) || 0;
                        const payload = item?.payload as {
                          convPct?: number;
                          dropoffPct?: number;
                        };
                        const extra =
                          payload?.convPct != null && payload.convPct < 100
                            ? ` · conv ${payload.convPct}% (−${payload.dropoffPct}%)`
                            : '';
                        return [`${formatNumber(n)}${extra}`, 'Sessões'];
                      }}
                      contentStyle={{
                        borderRadius: 10,
                        border: '1px solid #e2e8f0',
                        fontSize: 12,
                      }}
                    />
                    <Bar dataKey="valor" radius={[0, 8, 8, 0]} barSize={28}>
                      {funilComDropoff.map((entry) => (
                        <Cell key={entry.etapa} fill={entry.fill} />
                      ))}
                      <LabelList
                        dataKey="valor"
                        position="right"
                        formatter={(label) => {
                          const n =
                            typeof label === 'number' ? label : Number(label) || 0;
                          return formatNumber(n);
                        }}
                        style={{ fill: '#334155', fontSize: 12, fontWeight: 600 }}
                      />
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </div>
            )}
            {data?.isLoja && (data.funilRamos?.length || 0) > 0 ? (
              <ul className="mt-4 space-y-2 border-t border-slate-100 pt-3">
                {data.funilRamos!.map((ramo) => (
                  <li key={ramo.rotulo} className="text-sm text-slate-700">
                    <span className="font-semibold text-slate-900">{ramo.rotulo}</span>
                    <span className="ml-2 tabular-nums">
                      {formatNumber(ramo.sessoes)} ({ramo.pct}% sobre Escolha
                      {ramo.sobre_sessoes != null
                        ? `, ${formatNumber(ramo.sobre_sessoes)}`
                        : ''}
                      )
                    </span>
                    {ramo.nota ? (
                      <p className="mt-0.5 text-xs text-slate-500">{ramo.nota}</p>
                    ) : null}
                  </li>
                ))}
              </ul>
            ) : null}
          </div>

          <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
            <div className="mb-4 flex items-center justify-between gap-2">
              <div>
                <h2 className="text-base font-semibold text-slate-900">Live Feed de Sessões</h2>
                <p className="text-xs text-slate-500">Sessões recentes da origem selecionada</p>
              </div>
            </div>

            {loading ? (
              <div className="space-y-3">
                <SkeletonFeedRow />
                <SkeletonFeedRow />
                <SkeletonFeedRow />
              </div>
            ) : liveFeedGroups.length === 0 ? (
              <p className="py-8 text-center text-sm text-slate-500">
                Nenhuma sessão registrada para esta origem ainda.
              </p>
            ) : (
              <div className="space-y-3">
                {liveFeedGroups.map((group, index) => {
                  const selected =
                    Boolean(filtroInstituicao) &&
                    group.instituicaoId === filtroInstituicao;
                  const openByDefault = filtroInstituicao
                    ? selected
                    : index === 0;
                  return (
                    <details
                      key={group.key}
                      className="rounded-lg border border-slate-100 bg-slate-50/60"
                      ref={(el) => {
                        if (!el || el.dataset.init === '1') return;
                        el.dataset.init = '1';
                        if (openByDefault) el.open = true;
                      }}
                    >
                      <summary className="flex cursor-pointer list-none items-center justify-between gap-3 px-3 py-2.5">
                        <div className="flex min-w-0 items-center gap-2">
                          <ChevronDown className="size-4 shrink-0 text-slate-400" aria-hidden />
                          <span className="truncate font-semibold text-stone-900">
                            {group.instituicaoNome}
                          </span>
                          {group.instituicaoId ? (
                            <span
                              className="truncate font-mono text-[11px] text-slate-400"
                              title={group.instituicaoId}
                            >
                              {group.instituicaoId}
                            </span>
                          ) : null}
                        </div>
                        <span className="shrink-0 text-xs tabular-nums text-slate-500">
                          {group.sessoes} sessões · {group.eventos} eventos
                        </span>
                      </summary>
                      <div className="overflow-x-auto border-t border-slate-100 bg-white">
                        <table className="min-w-full text-left text-sm">
                          <thead>
                            <tr className="border-b border-slate-100 text-[10px] uppercase tracking-wide text-slate-400">
                              <th className="px-3 py-2 font-semibold">Status</th>
                              <th className="px-1 py-2 font-semibold">Sessão</th>
                              <th className="px-1 py-2 font-semibold">Usuário</th>
                              <th className="px-1 py-2 font-semibold">Ferramenta</th>
                              <th className="px-3 py-2 font-semibold text-right">Eventos</th>
                            </tr>
                          </thead>
                          <tbody>
                            {group.items.map((row) => (
                              <tr key={row.id} className="border-b border-slate-50 last:border-0">
                                <td className="px-3 py-3">
                                  <span className="relative flex size-2.5">
                                    <span className="absolute inline-flex size-full animate-ping rounded-full bg-emerald-400 opacity-50" />
                                    <span className="relative inline-flex size-2.5 rounded-full bg-emerald-500" />
                                  </span>
                                </td>
                                <td className="px-1 py-3 font-mono text-xs text-slate-500">
                                  {row.ipHash}
                                </td>
                                <td
                                  className="max-w-[12rem] truncate px-1 py-3 text-sm text-slate-700"
                                  title={row.usuarioOrigemRef || undefined}
                                >
                                  {row.usuarioNome || '—'}
                                </td>
                                <td className="px-1 py-3">
                                  <ToolBadge kind={row.ferramentaKey} label={row.ferramenta} />
                                </td>
                                <td className="px-3 py-3 text-right tabular-nums text-slate-700">
                                  {row.tempoSessao}
                                </td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    </details>
                  );
                })}
              </div>
            )}
          </div>
        </section>
      </div>
    </div>
  );
}

function KpiCard({
  icon: Icon,
  label,
  value,
  trend,
  accent = false,
}: {
  icon: LucideIcon;
  label: string;
  value: string;
  trend: number;
  accent?: boolean;
}) {
  return (
    <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
      <div className="mb-3 flex items-center justify-between">
        <span className="text-xs font-semibold uppercase tracking-wide text-slate-500">
          {label}
        </span>
        <span
          className="flex size-8 items-center justify-center rounded-lg"
          style={{
            backgroundColor: accent ? 'rgba(249,115,22,0.12)' : 'rgba(127,29,29,0.08)',
            color: accent ? COLOR_ACCENT : COLOR_PRIMARY,
          }}
        >
          <Icon className="size-4" aria-hidden />
        </span>
      </div>
      <p className="text-3xl font-bold tracking-tight tabular-nums text-slate-900">{value}</p>
      {trend !== 0 ? (
        <p className="mt-2 inline-flex items-center gap-1 text-xs font-semibold text-emerald-600">
          <ArrowUpRight className="size-3.5" aria-hidden />
          +{trend}% vs mês anterior
        </p>
      ) : (
        <p className="mt-2 text-xs text-slate-400">Dados da origem selecionada</p>
      )}
    </div>
  );
}

function ToolBadge({
  kind,
  label,
}: {
  kind: LiveFeedItem['ferramentaKey'];
  label: string;
}) {
  const styles =
    kind === 'mesa'
      ? { bg: 'bg-red-50', text: 'text-red-800', border: 'border-red-100' }
      : kind === 'solucionador'
        ? { bg: 'bg-emerald-50', text: 'text-emerald-800', border: 'border-emerald-100' }
        : { bg: 'bg-slate-100', text: 'text-slate-600', border: 'border-slate-200' };

  return (
    <span
      className={`inline-flex rounded-full border px-2 py-0.5 text-[11px] font-semibold ${styles.bg} ${styles.text} ${styles.border}`}
    >
      {label}
    </span>
  );
}

function SkeletonKpi() {
  return (
    <div className="animate-pulse rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
      <div className="mb-4 flex justify-between">
        <div className="h-3 w-24 rounded bg-slate-100" />
        <div className="size-8 rounded-lg bg-slate-100" />
      </div>
      <div className="mb-3 h-8 w-28 rounded bg-slate-100" />
      <div className="h-3 w-32 rounded bg-slate-100" />
    </div>
  );
}

function SkeletonChart({ height }: { height: number }) {
  return (
    <div
      className="animate-pulse rounded-lg bg-gradient-to-br from-slate-100 to-slate-50"
      style={{ height }}
    />
  );
}

function SkeletonFeedRow() {
  return (
    <div className="flex animate-pulse items-center gap-3 border-b border-slate-50 py-3">
      <div className="size-2.5 rounded-full bg-slate-200" />
      <div className="h-3 w-24 rounded bg-slate-100" />
      <div className="h-5 w-28 rounded-full bg-slate-100" />
      <div className="ml-auto h-3 w-14 rounded bg-slate-100" />
    </div>
  );
}
