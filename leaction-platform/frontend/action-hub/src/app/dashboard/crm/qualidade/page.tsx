'use client';

import { useCallback, useEffect, useMemo, useState } from 'react';
import { Loader2, Lock } from 'lucide-react';
import { useAuthGate } from '@/lib/require-hub-login';
import { crmFetch } from '@/lib/crm-fetch';

/*
 * Formato de GET /api/crm/qualidade, conferido no main (crm-tracking.js e
 * lib/crm-coleta-watcher.js). COUNT(*)::int chega como número; as colunas
 * BIGINT (qtd da fila) chegam como string do driver pg — por isso Number().
 */
type NaoMapeado = {
  sistema_origem: string;
  tipo_evento: string;
  rota: string | null;
  qtd: number | string;
  primeira_em: string | null;
  ultima_em: string | null;
  responsavel: string | null;
  resolvido: boolean;
};

type SchemaInvalido = {
  tipo_evento: string;
  ingestion_error: string | null;
  qtd: number | string;
};

type Qualidade = {
  traffic_quality: string;
  sessoes: number | string;
};

type EstadoColeta = 'ok' | 'parada' | 'aguardando_primeira_coleta' | 'inativo' | 'sem_catalogo';

type Coleta = {
  sistema: string;
  ativo: boolean;
  ultimo_evento_em: string | null;
  horas: number | null;
  alerta_horas?: number | null;
  estado: EstadoColeta;
  dispararia: boolean;
};

type PaginaSemClasse = {
  sistema: string;
  pagina: string;
  eventos: number | string;
  ultima_em: string | null;
};

type Resposta = {
  ok: boolean;
  error?: string;
  periodo?: { desde: string; ate: string };
  nao_mapeados?: NaoMapeado[];
  duplicados_24h?: number;
  schema_invalidos?: SchemaInvalido[];
  traffic_quality?: Qualidade[];
  coleta?: Coleta[];
  paginas_sem_classificacao?: PaginaSemClasse[];
};

const LOGIN_NEXT = '/dashboard/crm/qualidade';
const LOGIN_REASON = 'Faça login para ver a qualidade do dado do Sponge.';

const PERIODOS = [
  { dias: 7, rotulo: 'Últimos 7 dias' },
  { dias: 30, rotulo: 'Últimos 30 dias' },
  { dias: 90, rotulo: 'Últimos 90 dias' },
];

const ESTADO_COLETA: Record<EstadoColeta, { rotulo: string; tom: string; ordem: number }> = {
  parada: { rotulo: 'parada', tom: 'bg-rose-50 text-rose-800 ring-rose-200', ordem: 0 },
  sem_catalogo: { rotulo: 'fora do catálogo', tom: 'bg-amber-50 text-amber-800 ring-amber-200', ordem: 1 },
  aguardando_primeira_coleta: {
    rotulo: 'aguardando 1ª coleta',
    tom: 'bg-blue-50 text-blue-800 ring-blue-200',
    ordem: 2,
  },
  ok: { rotulo: 'coletando', tom: 'bg-emerald-50 text-emerald-800 ring-emerald-200', ordem: 3 },
  inativo: { rotulo: 'inativo', tom: 'bg-stone-100 text-stone-600 ring-stone-200', ordem: 4 },
};

const QUALIDADE_ROTULO: Record<string, { rotulo: string; cor: string }> = {
  real: { rotulo: 'Real', cor: 'bg-emerald-500' },
  interno: { rotulo: 'Interno', cor: 'bg-amber-500' },
  teste: { rotulo: 'Teste', cor: 'bg-stone-400' },
  robo_provavel: { rotulo: 'Robô provável', cor: 'bg-violet-500' },
  monitoramento: { rotulo: 'Monitoramento', cor: 'bg-sky-500' },
  muse: { rotulo: 'Muse', cor: 'bg-fuchsia-500' },
  desconhecido: { rotulo: 'Desconhecido', cor: 'bg-stone-300' },
};

function num(v: unknown): number {
  const n = Number(v);
  return Number.isFinite(n) ? n : 0;
}

function pct(parte: number, total: number): string {
  if (total <= 0) return '—';
  return `${Math.round((parte / total) * 1000) / 10}%`;
}

function dataFortaleza(iso: string | null | undefined): string {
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

function idadeLegivel(horas: number | null): string {
  if (horas === null || !Number.isFinite(horas)) return '—';
  if (horas < 1) return 'menos de 1 h';
  if (horas < 48) return `${Math.round(horas)} h`;
  return `${Math.round(horas / 24)} dias`;
}

export default function QualidadePage() {
  const { hydrated, isAuthenticated, requireLogin } = useAuthGate();
  const [dias, setDias] = useState(30);
  const [carregando, setCarregando] = useState(true);
  const [erro, setErro] = useState<string | null>(null);
  const [dados, setDados] = useState<Resposta | null>(null);
  const [atualizadoEm, setAtualizadoEm] = useState<string | null>(null);

  const carregar = useCallback(async () => {
    setCarregando(true);
    setErro(null);
    try {
      const ate = new Date();
      const desde = new Date(ate.getTime() - dias * 24 * 60 * 60 * 1000);
      const qs = new URLSearchParams({ desde: desde.toISOString(), ate: ate.toISOString() });
      const resp = await crmFetch(`/api/crm/qualidade?${qs.toString()}`, { cache: 'no-store' });
      const data: Resposta = await resp.json();
      if (!resp.ok || !data.ok) {
        setErro(data.error || `falha ao carregar (${resp.status})`);
        setDados(null);
        return;
      }
      setDados(data);
      setAtualizadoEm(new Date().toISOString());
    } catch (err) {
      setErro(err instanceof Error ? err.message : 'falha de rede');
      setDados(null);
    } finally {
      setCarregando(false);
    }
  }, [dias]);

  useEffect(() => {
    if (!hydrated) return;
    if (!isAuthenticated) requireLogin(LOGIN_NEXT, LOGIN_REASON);
  }, [hydrated, isAuthenticated, requireLogin]);

  useEffect(() => {
    if (!hydrated || !isAuthenticated) return;
    void carregar();
  }, [hydrated, isAuthenticated, carregar]);

  const resumo = useMemo(() => {
    const coleta = [...(dados?.coleta || [])].sort(
      (a, b) =>
        (ESTADO_COLETA[a.estado]?.ordem ?? 9) - (ESTADO_COLETA[b.estado]?.ordem ?? 9) ||
        a.sistema.localeCompare(b.sistema)
    );
    const naoMapeados = dados?.nao_mapeados || [];
    const invalidos = dados?.schema_invalidos || [];
    const qualidades = [...(dados?.traffic_quality || [])].sort(
      (a, b) => num(b.sessoes) - num(a.sessoes)
    );
    const totalSessoes = qualidades.reduce((acc, q) => acc + num(q.sessoes), 0);
    const semClassificacao = qualidades
      .filter((q) => q.traffic_quality === 'desconhecido')
      .reduce((acc, q) => acc + num(q.sessoes), 0);
    return {
      coleta,
      naoMapeados,
      invalidos,
      qualidades,
      totalSessoes,
      semClassificacao,
      paradas: coleta.filter((c) => c.estado === 'parada'),
      aguardando: coleta.filter((c) => c.estado === 'aguardando_primeira_coleta'),
      ativos: coleta.filter((c) => c.ativo),
      qtdNaoMapeados: naoMapeados.filter((n) => !n.resolvido).reduce((acc, n) => acc + num(n.qtd), 0),
      tiposNaoMapeados: naoMapeados.filter((n) => !n.resolvido).length,
      qtdInvalidos: invalidos.reduce((acc, i) => acc + num(i.qtd), 0),
      duplicados: num(dados?.duplicados_24h),
    };
  }, [dados]);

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
        <h1 className="text-xl font-bold text-stone-900">Qualidade protegida</h1>
        <p className="max-w-md text-sm text-stone-500">
          A qualidade do dado do Action-Sponge só pode ser acessada com login no Action Hub.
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

  const temProblema = resumo.paradas.length > 0 || resumo.tiposNaoMapeados > 0 || resumo.qtdInvalidos > 0;

  return (
    <div className="bg-stone-50 px-4 py-8 md:px-8">
      <div className="mx-auto max-w-6xl">

        <div className="mb-6 flex flex-wrap items-end justify-between gap-3">
          <div>
            <h1 className="text-2xl font-bold tracking-tight text-stone-900 md:text-3xl">
              Qualidade do dado
            </h1>
            <p className="mt-1 max-w-2xl text-sm text-stone-500">
              A tela que decide se as outras podem ser lidas. Painel que lê tabela vazia não avisa:
              mostra zero, e zero parece resultado.
            </p>
          </div>
          <label className="flex items-center gap-2 text-xs font-medium text-stone-500">
            Período
            <select
              value={dias}
              onChange={(e) => setDias(Number(e.target.value))}
              className="rounded-lg border border-stone-300 bg-white px-2.5 py-1.5 text-sm text-stone-900"
            >
              {PERIODOS.map((p) => (
                <option key={p.dias} value={p.dias}>
                  {p.rotulo}
                </option>
              ))}
            </select>
          </label>
        </div>

        {erro && (
          <div className="mb-5 rounded-xl border border-rose-300 bg-rose-50 px-4 py-3 text-sm text-rose-900">
            Não foi possível carregar: {erro}
          </div>
        )}

        {carregando && !dados ? (
          <div className="flex min-h-[40vh] items-center justify-center text-stone-400">
            <Loader2 className="size-5 animate-spin" aria-hidden />
          </div>
        ) : dados ? (
          <>
            {/* Veredito */}
            <div
              className={`mb-5 rounded-xl border px-5 py-4 ${
                temProblema ? 'border-amber-300 bg-amber-50' : 'border-emerald-300 bg-emerald-50'
              }`}
            >
              <p className={`text-sm font-bold ${temProblema ? 'text-amber-900' : 'text-emerald-900'}`}>
                {temProblema ? 'Há o que conferir antes de ler os painéis' : 'A coleta está íntegra no período'}
              </p>
              <p className={`mt-1 text-sm leading-relaxed ${temProblema ? 'text-amber-900' : 'text-emerald-900'}`}>
                <span className="tabular-nums">
                  {resumo.ativos.length - resumo.paradas.length - resumo.aguardando.length}
                </span>{' '}
                de <span className="tabular-nums">{resumo.ativos.length}</span> sistemas ativos coletando
                {resumo.paradas.length > 0 && (
                  <>
                    ; <strong className="tabular-nums">{resumo.paradas.length}</strong> parado
                    {resumo.paradas.length === 1 ? '' : 's'} ({resumo.paradas.map((p) => p.sistema).join(', ')})
                  </>
                )}
                {resumo.aguardando.length > 0 && (
                  <>
                    ; <span className="tabular-nums">{resumo.aguardando.length}</span> aguardando a primeira
                    coleta
                  </>
                )}
                .{' '}
                {resumo.semClassificacao > 0 && (
                  <>
                    <span className="tabular-nums">{resumo.semClassificacao}</span> de{' '}
                    <span className="tabular-nums">{resumo.totalSessoes}</span> sessões sem classificação de
                    tráfego.
                  </>
                )}
              </p>
            </div>

            {/* Indicadores */}
            <div className="mb-5 grid grid-cols-2 gap-3 md:grid-cols-4">
              {[
                {
                  rotulo: 'Não mapeados',
                  valor: resumo.tiposNaoMapeados,
                  nota: `${resumo.qtdNaoMapeados} eventos na fila`,
                  alerta: resumo.tiposNaoMapeados > 0,
                },
                {
                  rotulo: 'Duplicados barrados',
                  valor: resumo.duplicados,
                  nota: 'últimas 24 h · idempotência',
                  alerta: false,
                },
                {
                  rotulo: 'Schema inválido',
                  valor: resumo.qtdInvalidos,
                  nota: 'gravados, com o motivo',
                  alerta: resumo.qtdInvalidos > 0,
                },
                {
                  rotulo: 'Coleta parada',
                  valor: resumo.paradas.length,
                  nota: 'ativos há mais de 48 h sem evento',
                  alerta: resumo.paradas.length > 0,
                },
              ].map((k) => (
                <div
                  key={k.rotulo}
                  className={`rounded-xl border bg-white px-4 py-3.5 ${
                    k.alerta ? 'border-rose-200 border-t-[3px] border-t-rose-500' : 'border-stone-200 border-t-[3px] border-t-emerald-500'
                  }`}
                >
                  <p className="text-[10px] font-semibold uppercase tracking-wider text-stone-500">{k.rotulo}</p>
                  <p
                    className={`mt-1.5 text-2xl font-extrabold tabular-nums ${
                      k.alerta ? 'text-rose-700' : 'text-stone-900'
                    }`}
                  >
                    {k.valor}
                  </p>
                  <p className="mt-0.5 text-[11px] text-stone-400">{k.nota}</p>
                </div>
              ))}
            </div>

            <div className="mb-5 grid gap-5 lg:grid-cols-[1.6fr_1fr]">
              {/* Coleta por sistema */}
              <div className="overflow-hidden rounded-xl border border-stone-200 bg-white">
                <div className="px-5 pb-3 pt-4">
                  <h2 className="text-base font-bold text-stone-900">Coleta por sistema</h2>
                  <p className="mt-0.5 text-xs text-stone-500">
                    nunca coletou não é o mesmo que parou — os dois têm estados próprios
                  </p>
                </div>
                <div className="overflow-x-auto">
                  <table className="w-full min-w-[520px] border-collapse text-sm">
                    <thead>
                      <tr className="border-y border-stone-200 bg-stone-50">
                        <th scope="col" className="px-5 py-2 text-left text-[11px] font-semibold uppercase tracking-wide text-stone-500">
                          Sistema
                        </th>
                        <th scope="col" className="px-3 py-2 text-left text-[11px] font-semibold uppercase tracking-wide text-stone-500">
                          Estado
                        </th>
                        <th scope="col" className="px-3 py-2 text-left text-[11px] font-semibold uppercase tracking-wide text-stone-500">
                          Último evento
                        </th>
                        <th scope="col" className="px-3 py-2 text-right text-[11px] font-semibold uppercase tracking-wide text-stone-500">
                          Limite
                        </th>
                        <th scope="col" className="px-5 py-2 text-right text-[11px] font-semibold uppercase tracking-wide text-stone-500">
                          Há
                        </th>
                      </tr>
                    </thead>
                    <tbody>
                      {resumo.coleta.map((c) => {
                        const e = ESTADO_COLETA[c.estado] || ESTADO_COLETA.ok;
                        return (
                          <tr key={c.sistema} className="border-b border-stone-100 last:border-0">
                            <td className="px-5 py-2.5 font-medium tabular-nums text-stone-800">{c.sistema}</td>
                            <td className="px-3 py-2.5">
                              <span className={`rounded-full px-2 py-0.5 text-[11px] font-semibold ring-1 ${e.tom}`}>
                                {e.rotulo}
                              </span>
                            </td>
                            <td className="px-3 py-2.5 tabular-nums text-stone-600">
                              {dataFortaleza(c.ultimo_evento_em)}
                            </td>
                            <td className="px-3 py-2.5 text-right tabular-nums text-stone-600">
                              {c.alerta_horas == null ? '48 h' : `${c.alerta_horas} h`}
                            </td>
                            <td
                              className={`px-5 py-2.5 text-right tabular-nums ${
                                c.estado === 'parada' ? 'font-bold text-rose-700' : 'text-stone-500'
                              }`}
                            >
                              {idadeLegivel(c.horas)}
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              </div>

              {/* Qualidade do tráfego */}
              <div className="rounded-xl border border-stone-200 bg-white px-5 py-4">
                <h2 className="text-base font-bold text-stone-900">Tráfego por qualidade</h2>
                <p className="mt-0.5 text-xs text-stone-500">
                  sessões no período · <span className="tabular-nums">{resumo.totalSessoes}</span> no total
                </p>
                <div className="mt-4 space-y-3">
                  {resumo.qualidades.length === 0 ? (
                    <p className="text-sm text-stone-400">sem sessões no período</p>
                  ) : (
                    resumo.qualidades.map((q) => {
                      const info = QUALIDADE_ROTULO[q.traffic_quality] || {
                        rotulo: q.traffic_quality,
                        cor: 'bg-stone-400',
                      };
                      const n = num(q.sessoes);
                      const largura = resumo.totalSessoes > 0 ? Math.max(2, (n / resumo.totalSessoes) * 100) : 0;
                      return (
                        <div key={q.traffic_quality}>
                          <div className="mb-1 flex items-baseline justify-between gap-2 text-sm">
                            <span className="text-stone-700">{info.rotulo}</span>
                            <span className="tabular-nums">
                              <strong className="text-stone-900">{n}</strong>{' '}
                              <span className="text-xs text-stone-400">{pct(n, resumo.totalSessoes)}</span>
                            </span>
                          </div>
                          <div className="h-2 overflow-hidden rounded-full bg-stone-100">
                            <div className={`h-full rounded-full ${info.cor}`} style={{ width: `${largura}%` }} />
                          </div>
                        </div>
                      );
                    })
                  )}
                </div>
                <p className="mt-4 border-t border-stone-100 pt-3 text-xs leading-relaxed text-stone-500">
                  Desconhecido inclui sessões anteriores à marcação de origem. Não é tráfego direto: é
                  sessão que ninguém classificou.
                </p>
              </div>
            </div>

            {/* Fila de não mapeados */}
            <div className="mb-5 overflow-hidden rounded-xl border border-stone-200 bg-white">
              <div className="px-5 pb-3 pt-4">
                <h2 className="text-base font-bold text-stone-900">Eventos sem definição</h2>
                <p className="mt-0.5 text-xs text-stone-500">
                  gravados normalmente, mas fora da taxonomia — não aparecem em nenhum painel até ganharem nome
                </p>
              </div>
              {resumo.naoMapeados.length === 0 ? (
                <p className="border-t border-stone-100 px-5 py-6 text-center text-sm text-stone-400">
                  Nenhum evento sem definição no período.
                </p>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full min-w-[640px] border-collapse text-sm">
                    <thead>
                      <tr className="border-y border-stone-200 bg-stone-50">
                        <th scope="col" className="px-5 py-2 text-left text-[11px] font-semibold uppercase tracking-wide text-stone-500">
                          Sistema
                        </th>
                        <th scope="col" className="px-3 py-2 text-left text-[11px] font-semibold uppercase tracking-wide text-stone-500">
                          Evento
                        </th>
                        <th scope="col" className="px-3 py-2 text-right text-[11px] font-semibold uppercase tracking-wide text-stone-500">
                          Qtd
                        </th>
                        <th scope="col" className="px-3 py-2 text-left text-[11px] font-semibold uppercase tracking-wide text-stone-500">
                          Última
                        </th>
                        <th scope="col" className="px-5 py-2 text-left text-[11px] font-semibold uppercase tracking-wide text-stone-500">
                          Situação
                        </th>
                      </tr>
                    </thead>
                    <tbody>
                      {resumo.naoMapeados.map((n) => (
                        <tr key={`${n.sistema_origem}:${n.tipo_evento}`} className="border-b border-stone-100 last:border-0">
                          <td className="px-5 py-2.5 tabular-nums text-stone-700">{n.sistema_origem}</td>
                          <td className="px-3 py-2.5 font-semibold tabular-nums text-stone-900">{n.tipo_evento}</td>
                          <td className="px-3 py-2.5 text-right font-semibold tabular-nums">{num(n.qtd)}</td>
                          <td className="px-3 py-2.5 tabular-nums text-stone-500">{dataFortaleza(n.ultima_em)}</td>
                          <td className="px-5 py-2.5">
                            {n.resolvido ? (
                              <span className="rounded-full bg-emerald-50 px-2 py-0.5 text-[11px] font-semibold text-emerald-800">
                                resolvido
                              </span>
                            ) : (
                              <span className="rounded-full bg-amber-50 px-2 py-0.5 text-[11px] font-semibold text-amber-800">
                                {n.responsavel ? `com ${n.responsavel}` : 'sem responsável'}
                              </span>
                            )}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>

            {/* Páginas sem classificação (antes no rodapé do Uso) */}
            {(dados.paginas_sem_classificacao || []).length > 0 && (
              <div className="mb-5 overflow-hidden rounded-xl border border-stone-200 bg-white">
                <div className="px-5 pb-3 pt-4">
                  <h2 className="text-base font-bold text-stone-900">Páginas sem classificação</h2>
                  <p className="mt-0.5 text-xs text-stone-500">
                    ações gravadas em páginas que ainda não pertencem a nenhuma funcionalidade — entram no Uso como &quot;outros&quot;
                  </p>
                </div>
                <div className="overflow-x-auto">
                  <table className="w-full min-w-[560px] border-collapse text-sm">
                    <tbody>
                      {(dados.paginas_sem_classificacao || []).map((pg) => (
                        <tr key={`${pg.sistema}:${pg.pagina}`} className="border-t border-stone-100">
                          <td className="px-5 py-2.5 text-stone-700">{pg.sistema}</td>
                          <td className="max-w-[320px] truncate px-3 py-2.5 font-mono text-xs text-stone-900">{pg.pagina}</td>
                          <td className="px-3 py-2.5 text-right font-semibold tabular-nums">{num(pg.eventos)}</td>
                          <td className="px-5 py-2.5 tabular-nums text-stone-500">{dataFortaleza(pg.ultima_em)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}

            {/* Schema inválido */}
            {resumo.invalidos.length > 0 && (
              <div className="mb-5 overflow-hidden rounded-xl border border-stone-200 bg-white">
                <div className="px-5 pb-3 pt-4">
                  <h2 className="text-base font-bold text-stone-900">Eventos gravados com campo faltando</h2>
                  <p className="mt-0.5 text-xs text-stone-500">
                    o evento não é recusado — fica registrado com o motivo
                  </p>
                </div>
                <div className="overflow-x-auto">
                  <table className="w-full min-w-[520px] border-collapse text-sm">
                    <tbody>
                      {resumo.invalidos.map((i) => (
                        <tr key={`${i.tipo_evento}:${i.ingestion_error}`} className="border-t border-stone-100">
                          <td className="px-5 py-2.5 font-semibold tabular-nums text-stone-900">{i.tipo_evento}</td>
                          <td className="px-3 py-2.5 text-stone-600">{i.ingestion_error || '—'}</td>
                          <td className="px-5 py-2.5 text-right font-semibold tabular-nums">{num(i.qtd)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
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
                  <p className="text-stone-400">Período</p>
                  <p className="tabular-nums text-stone-700">
                    {dataFortaleza(dados.periodo?.desde)} a {dataFortaleza(dados.periodo?.ate)}
                  </p>
                </div>
                <div>
                  <p className="text-stone-400">Fuso</p>
                  <p className="text-stone-700">America/Fortaleza · base em UTC</p>
                </div>
                <div>
                  <p className="text-stone-400">Atualizado</p>
                  <p className="tabular-nums text-stone-700">{dataFortaleza(atualizadoEm)}</p>
                </div>
                <div>
                  <p className="text-stone-400">Coleta parada</p>
                  <p className="text-stone-700">sistema ativo, já coletou, 48 h sem evento</p>
                </div>
                <div>
                  <p className="text-stone-400">Duplicado</p>
                  <p className="text-stone-700">mesma chave de idempotência ou UUID</p>
                </div>
                <div>
                  <p className="text-stone-400">Fora da fila</p>
                  <p className="tabular-nums text-stone-700">conta_snapshot (diagnóstico)</p>
                </div>
              </div>
            </div>
          </>
        ) : null}
      </div>
    </div>
  );
}
