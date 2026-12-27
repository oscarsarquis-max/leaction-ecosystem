'use client';

/*
 * Acessos ao Chamelleon — o Hub decide quem entra, com que papel e em quais empresas.
 * Contrato (prompt 174), via /api/identidade/chamelleon/* (Bearer do administrador):
 *   GET    empresas                      → { ok, empresas: Empresa[], atualizado_em }
 *   GET    acessos                       → { ok, acessos: Acesso[] }
 *   PUT    acessos  { email, nome, papel, escopos:[{tipo,id}] } → { ok, acesso, convite_enviado }
 *   DELETE acessos/:usuario_id           → { ok }   (retira o acesso; o Chamelleon encerra a sessão na hora)
 *   POST   acessos/:usuario_id/convite   → { ok }   (reenvia o link para definir senha)
 *   Erro: { ok:false, erro }
 */
import { useCallback, useEffect, useMemo, useState, type FormEvent } from 'react';
import { Loader2, Plus, X } from 'lucide-react';
import { crmFetch as hubAdminFetch } from '@/lib/crm-fetch';

type TipoEscopo = 'empresa' | 'rede' | 'escritorio' | 'iniciativa';
type Papel = 'administrador' | 'gestor' | 'executor' | 'consultor';

type Empresa = {
  id: string;
  nome: string;
  tipo: 'empresa' | 'rede' | 'escritorio';
  rede_id: string | null;
  demo: boolean;
  iniciativas: { id: string; nome: string }[];
};

type Escopo = { tipo: TipoEscopo; id: string; nome?: string };

type Acesso = {
  usuario_id: string;
  email: string;
  nome: string | null;
  papel: Papel;
  escopos: Escopo[];
  status: 'ativo' | 'convidado' | 'revogado';
  atualizado_em: string | null;
  /** Resultado do último aviso ao Chamelleon (contrato v1.1). */
  ultimo_evento?: { status: 'entregue' | 'pendente' | 'recusado'; erro?: string | null } | null;
};

const PAPEIS: { v: Papel; r: string; d: string }[] = [
  { v: 'administrador', r: 'Administrador', d: 'Vê e configura tudo. Entra com código por e-mail.' },
  { v: 'gestor', r: 'Gestor', d: 'Uma empresa ou uma rede.' },
  { v: 'executor', r: 'Executor', d: 'Uma empresa e, se houver, iniciativas.' },
  { v: 'consultor', r: 'Consultor', d: 'Um escritório e a carteira de empresas.' },
];

const PAPEL_TOM: Record<Papel, string> = {
  administrador: 'bg-stone-900 text-white',
  gestor: 'bg-emerald-50 text-emerald-800',
  executor: 'bg-blue-50 text-blue-800',
  consultor: 'bg-violet-50 text-violet-800',
};

const ERROS: Record<string, string> = {
  papel_invalido: 'Escolha um papel.',
  escopo_invalido: 'Os escopos não combinam com o papel escolhido.',
  demo_obrigatorio: 'As contas de demonstração só podem ter empresas de demonstração.',
  email_invalido: 'E-mail inválido.',
  nao_autorizado: 'Sua sessão de administrador expirou. Entre de novo.',
};

/** gestor@, consultor@ e executor@ só existem em empresas de demonstração. */
function contaDemo(email: string): boolean {
  return ['gestor', 'consultor', 'executor'].includes(email.trim().toLowerCase().split('@')[0] || '');
}

const entrada =
  'mt-1 w-full rounded-lg border border-stone-300 bg-white px-3 py-2 text-sm text-stone-900 placeholder:text-stone-400';
const rotulo = 'text-xs font-semibold uppercase tracking-wide text-stone-500';

function resumoEscopos(a: Acesso): string {
  if (a.papel === 'administrador') return 'Todas as empresas';
  const nomes = (tipo: TipoEscopo) => a.escopos.filter((e) => e.tipo === tipo).map((e) => e.nome || e.id);
  if (a.papel === 'consultor') {
    const esc = nomes('escritorio')[0];
    const n = nomes('empresa').length;
    return `${esc ? `${esc} · ` : ''}${n} ${n === 1 ? 'empresa' : 'empresas'} na carteira`;
  }
  const alvo = [...nomes('rede'), ...nomes('empresa')][0] || '—';
  const ini = nomes('iniciativa').length;
  return ini ? `${alvo} · ${ini} ${ini === 1 ? 'iniciativa' : 'iniciativas'}` : alvo;
}

export default function AcessosChamelleonPage() {
  const [empresas, setEmpresas] = useState<Empresa[]>([]);
  const [acessos, setAcessos] = useState<Acesso[]>([]);
  const [carregando, setCarregando] = useState(true);
  const [erro, setErro] = useState<string | null>(null);
  const [aviso, setAviso] = useState<string | null>(null);
  const [aberto, setAberto] = useState(false);
  const [confirmando, setConfirmando] = useState<string | null>(null);

  // formulário
  const [email, setEmail] = useState('');
  const [nome, setNome] = useState('');
  const [papel, setPapel] = useState<Papel>('gestor');
  const [alvo, setAlvo] = useState(''); // empresa ou rede (gestor/executor)
  const [iniciativas, setIniciativas] = useState<string[]>([]);
  const [escritorio, setEscritorio] = useState('');
  const [carteira, setCarteira] = useState<string[]>([]);
  const [salvando, setSalvando] = useState(false);
  const [erroForm, setErroForm] = useState<string | null>(null);

  const carregar = useCallback(async () => {
    setCarregando(true);
    setErro(null);
    try {
      const [re, ra] = await Promise.all([
        hubAdminFetch('/api/identidade/chamelleon/empresas', { cache: 'no-store' }),
        hubAdminFetch('/api/identidade/chamelleon/acessos', { cache: 'no-store' }),
      ]);
      const de = await re.json().catch(() => ({}));
      const da = await ra.json().catch(() => ({}));
      if (!re.ok || !de.ok) throw new Error(de.erro === 'chamelleon_indisponivel' ? 'O Chamelleon não respondeu a lista de empresas.' : 'Não foi possível carregar as empresas.');
      if (!ra.ok || !da.ok) throw new Error('Não foi possível carregar os acessos.');
      setEmpresas(de.empresas || []);
      setAcessos(da.acessos || []);
    } catch (e) {
      setErro(e instanceof Error ? e.message : 'Falha ao carregar.');
    } finally {
      setCarregando(false);
    }
  }, []);

  useEffect(() => {
    void carregar();
  }, [carregar]);

  const demo = contaDemo(email);
  const disponiveis = useMemo(() => empresas.filter((e) => !demo || e.demo), [empresas, demo]);
  const opcoesAlvo = disponiveis.filter((e) => (papel === 'gestor' ? e.tipo === 'empresa' || e.tipo === 'rede' : e.tipo === 'empresa'));
  const escritorios = disponiveis.filter((e) => e.tipo === 'escritorio');
  const empresasSo = disponiveis.filter((e) => e.tipo === 'empresa');
  const empresaAlvo = empresas.find((e) => e.id === alvo);

  function limparForm() {
    setEmail('');
    setNome('');
    setPapel('gestor');
    setAlvo('');
    setIniciativas([]);
    setEscritorio('');
    setCarteira([]);
    setErroForm(null);
  }

  function editar(a: Acesso) {
    limparForm();
    setEmail(a.email);
    setNome(a.nome || '');
    setPapel(a.papel);
    const de = (t: TipoEscopo) => a.escopos.filter((e) => e.tipo === t).map((e) => e.id);
    setAlvo([...de('rede'), ...de('empresa')][0] || '');
    setIniciativas(de('iniciativa'));
    setEscritorio(de('escritorio')[0] || '');
    setCarteira(a.papel === 'consultor' ? de('empresa') : []);
    setAberto(true);
  }

  function escoposDoForm(): Escopo[] | null {
    if (papel === 'administrador') return [];
    if (papel === 'consultor') {
      if (!escritorio || carteira.length === 0) return null;
      return [{ tipo: 'escritorio', id: escritorio }, ...carteira.map((id) => ({ tipo: 'empresa' as const, id }))];
    }
    const e = empresas.find((x) => x.id === alvo);
    if (!e) return null;
    const base: Escopo[] = [{ tipo: e.tipo === 'rede' ? 'rede' : 'empresa', id: e.id }];
    if (papel === 'executor') return [...base, ...iniciativas.map((id) => ({ tipo: 'iniciativa' as const, id }))];
    return base;
  }

  const escopos = escoposDoForm();
  const podeSalvar = Boolean(email.includes('@') && escopos && !salvando);

  async function salvar(ev: FormEvent) {
    ev.preventDefault();
    if (!podeSalvar || !escopos) return;
    setSalvando(true);
    setErroForm(null);
    try {
      const resp = await hubAdminFetch('/api/identidade/chamelleon/acessos', {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ email: email.trim().toLowerCase(), nome: nome.trim() || null, papel, escopos }),
      });
      const d = await resp.json().catch(() => ({}));
      if (!resp.ok || !d.ok) {
        setErroForm(ERROS[d.erro] || 'Não foi possível salvar o acesso.');
        return;
      }
      setAviso(d.convite_enviado ? `Acesso salvo. Enviamos a ${email.trim()} o link para definir a senha.` : 'Acesso salvo. O Chamelleon já recebeu a mudança.');
      setAberto(false);
      limparForm();
      void carregar();
    } finally {
      setSalvando(false);
    }
  }

  async function retirar(a: Acesso) {
    setAviso(null);
    const resp = await hubAdminFetch(`/api/identidade/chamelleon/acessos/${a.usuario_id}`, { method: 'DELETE' });
    const d = await resp.json().catch(() => ({}));
    if (resp.ok && d.ok) {
      setAviso(`Acesso de ${a.email} retirado. Se estava no Chamelleon, a sessão foi encerrada.`);
      void carregar();
    } else setErro('Não foi possível retirar o acesso.');
  }

  async function reenviar(a: Acesso) {
    setAviso(null);
    const resp = await hubAdminFetch(`/api/identidade/chamelleon/acessos/${a.usuario_id}/convite`, { method: 'POST' });
    const d = await resp.json().catch(() => ({}));
    if (resp.ok && d.ok) setAviso(`Convite reenviado para ${a.email}.`);
    else setErro('Não foi possível reenviar o convite.');
  }

  const ativos = acessos.filter((a) => a.status !== 'revogado');

  return (
    <div className="mx-auto max-w-6xl px-4 py-6 md:px-6">
      <div className="mb-5 flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold tracking-tight text-stone-900 md:text-2xl">Acessos ao Chamelleon</h1>
          <p className="mt-1 max-w-2xl text-sm text-stone-500">
            Quem entra no Chamelleon, com que papel e em quais empresas. O login é o do Hub; o que cada papel pode fazer lá dentro
            é decidido pelo Chamelleon. A lista de empresas vem do próprio Chamelleon.
          </p>
        </div>
        <button
          type="button"
          onClick={() => {
            limparForm();
            setAberto(true);
          }}
          className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-600 px-4 py-2 text-sm font-semibold text-white hover:bg-emerald-700"
        >
          <Plus className="size-4" aria-hidden /> Dar acesso
        </button>
      </div>

      {aviso && <div className="mb-4 rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-sm text-emerald-900">{aviso}</div>}
      {erro && <div className="mb-4 rounded-lg border border-rose-200 bg-rose-50 px-4 py-2.5 text-sm text-rose-900">{erro}</div>}

      {aberto && (
        <form onSubmit={salvar} className="mb-6 space-y-5 rounded-2xl border border-emerald-200 bg-white px-6 py-5">
          <div className="flex items-center justify-between">
            <h2 className="text-base font-bold text-stone-900">Acesso</h2>
            <button type="button" onClick={() => setAberto(false)} aria-label="Fechar" className="text-stone-400 hover:text-stone-700">
              <X className="size-4" aria-hidden />
            </button>
          </div>

          {/* O papel vem primeiro: ele define o resto do formulário. */}
          <fieldset>
            <legend className={rotulo}>Papel</legend>
            <div className="mt-2 grid gap-2 sm:grid-cols-4">
              {PAPEIS.map((p) => (
                <label
                  key={p.v}
                  className={`cursor-pointer rounded-xl border px-3 py-2.5 text-sm transition ${
                    papel === p.v ? 'border-emerald-500 bg-emerald-50' : 'border-stone-200 hover:border-stone-300'
                  }`}
                >
                  <input
                    type="radio"
                    name="papel"
                    value={p.v}
                    checked={papel === p.v}
                    onChange={() => {
                      setPapel(p.v);
                      setAlvo('');
                      setIniciativas([]);
                    }}
                    className="sr-only"
                  />
                  <span className="block font-semibold text-stone-900">{p.r}</span>
                  <span className="mt-0.5 block text-[11px] leading-snug text-stone-500">{p.d}</span>
                </label>
              ))}
            </div>
          </fieldset>

          <div className="grid gap-4 sm:grid-cols-2">
            <label className="block">
              <span className={rotulo}>E-mail</span>
              <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} required className={entrada} />
              {demo && <span className="mt-1 block text-[11px] text-amber-700">Conta de demonstração: só empresas de demonstração.</span>}
            </label>
            <label className="block">
              <span className={rotulo}>Nome</span>
              <input value={nome} onChange={(e) => setNome(e.target.value)} className={entrada} />
            </label>
          </div>

          {(papel === 'gestor' || papel === 'executor') && (
            <div className="grid gap-4 sm:grid-cols-2">
              <label className="block">
                <span className={rotulo}>{papel === 'gestor' ? 'Empresa ou rede' : 'Empresa'}</span>
                <select
                  value={alvo}
                  onChange={(e) => {
                    setAlvo(e.target.value);
                    setIniciativas([]);
                  }}
                  className={entrada}
                >
                  <option value="">Escolha…</option>
                  {opcoesAlvo.map((e) => (
                    <option key={e.id} value={e.id}>
                      {e.nome}
                      {e.tipo === 'rede' ? ' (rede)' : ''}
                      {e.demo ? ' · demonstração' : ''}
                    </option>
                  ))}
                </select>
              </label>
              {papel === 'executor' && empresaAlvo && empresaAlvo.iniciativas.length > 0 && (
                <fieldset>
                  <legend className={rotulo}>Iniciativas (opcional)</legend>
                  <div className="mt-2 max-h-40 space-y-1.5 overflow-y-auto">
                    {empresaAlvo.iniciativas.map((i) => (
                      <label key={i.id} className="flex items-center gap-2 text-sm text-stone-700">
                        <input
                          type="checkbox"
                          checked={iniciativas.includes(i.id)}
                          onChange={(ev) =>
                            setIniciativas(ev.target.checked ? [...iniciativas, i.id] : iniciativas.filter((x) => x !== i.id))
                          }
                          className="size-4 rounded border-stone-300"
                        />
                        {i.nome}
                      </label>
                    ))}
                  </div>
                </fieldset>
              )}
            </div>
          )}

          {papel === 'consultor' && (
            <div className="grid gap-4 sm:grid-cols-2">
              <label className="block">
                <span className={rotulo}>Escritório</span>
                <select value={escritorio} onChange={(e) => setEscritorio(e.target.value)} className={entrada}>
                  <option value="">Escolha…</option>
                  {escritorios.map((e) => (
                    <option key={e.id} value={e.id}>
                      {e.nome}
                    </option>
                  ))}
                </select>
                <span className="mt-1 block text-[11px] text-stone-400">Consultor autônomo é um escritório de uma pessoa.</span>
              </label>
              <fieldset>
                <legend className={rotulo}>Carteira ({carteira.length})</legend>
                <div className="mt-2 max-h-48 space-y-1.5 overflow-y-auto rounded-lg border border-stone-200 p-2.5">
                  {empresasSo.map((e) => (
                    <label key={e.id} className="flex items-center gap-2 text-sm text-stone-700">
                      <input
                        type="checkbox"
                        checked={carteira.includes(e.id)}
                        onChange={(ev) => setCarteira(ev.target.checked ? [...carteira, e.id] : carteira.filter((x) => x !== e.id))}
                        className="size-4 rounded border-stone-300"
                      />
                      {e.nome}
                      {e.demo ? <span className="text-[11px] text-stone-400">· demonstração</span> : null}
                    </label>
                  ))}
                  {empresasSo.length === 0 && <p className="text-sm text-stone-400">Nenhuma empresa disponível.</p>}
                </div>
              </fieldset>
            </div>
          )}

          {papel === 'administrador' && (
            <p className="rounded-lg bg-stone-50 px-3 py-2.5 text-sm text-stone-600">
              O administrador vê todas as empresas e entra sempre com código enviado ao e-mail.
            </p>
          )}

          {erroForm && <p className="text-sm text-rose-700">{erroForm}</p>}
          <div className="flex items-center gap-3">
            <button
              type="submit"
              disabled={!podeSalvar}
              className="inline-flex items-center gap-2 rounded-xl bg-emerald-600 px-5 py-2.5 text-sm font-semibold text-white hover:bg-emerald-700 disabled:cursor-not-allowed disabled:bg-stone-300"
            >
              {salvando && <Loader2 className="size-4 animate-spin" aria-hidden />}
              Salvar acesso
            </button>
            <span className="text-[11px] text-stone-400">Se a pessoa não tiver conta no Hub, ela recebe um convite para definir a senha.</span>
          </div>
        </form>
      )}

      <div className="overflow-hidden rounded-2xl border border-stone-200 bg-white">
        {carregando ? (
          <div className="flex justify-center py-10 text-stone-400">
            <Loader2 className="size-5 animate-spin" aria-hidden />
          </div>
        ) : ativos.length === 0 ? (
          <p className="px-5 py-10 text-center text-sm text-stone-400">Ninguém tem acesso ao Chamelleon pelo Hub ainda.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[720px] border-collapse text-sm">
              <thead>
                <tr className="border-b border-stone-200 bg-stone-50 text-left text-[11px] font-semibold uppercase tracking-wide text-stone-500">
                  <th className="px-5 py-2.5">Pessoa</th>
                  <th className="px-3 py-2.5">Papel</th>
                  <th className="px-3 py-2.5">Onde</th>
                  <th className="px-3 py-2.5">Situação</th>
                  <th className="px-5 py-2.5 text-right">Ações</th>
                </tr>
              </thead>
              <tbody>
                {ativos.map((a) => (
                  <tr key={a.usuario_id} className="border-b border-stone-100 last:border-0">
                    <td className="px-5 py-3">
                      <span className="block font-semibold text-stone-900">{a.nome || a.email}</span>
                      {a.nome && <span className="block text-xs text-stone-500">{a.email}</span>}
                    </td>
                    <td className="px-3 py-3">
                      <span className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${PAPEL_TOM[a.papel]}`}>
                        {PAPEIS.find((p) => p.v === a.papel)?.r || a.papel}
                      </span>
                    </td>
                    <td className="px-3 py-3 text-stone-700">{resumoEscopos(a)}</td>
                    <td className="px-3 py-3">
                      {a.status === 'convidado' ? (
                        <span className="text-xs font-semibold text-amber-700">Convite pendente</span>
                      ) : (
                        <span className="text-xs font-semibold text-emerald-700">Ativo</span>
                      )}
                      {a.ultimo_evento?.status === 'recusado' && (
                        <span className="mt-0.5 block text-[11px] text-rose-700">
                          Não aplicado no Chamelleon{a.ultimo_evento.erro ? ` (${a.ultimo_evento.erro})` : ''}
                        </span>
                      )}
                      {a.ultimo_evento?.status === 'pendente' && (
                        <span className="mt-0.5 block text-[11px] text-stone-400">Enviando ao Chamelleon…</span>
                      )}
                    </td>
                    <td className="px-5 py-3 text-right">
                      <div className="inline-flex gap-3 text-xs font-semibold">
                        <button type="button" onClick={() => editar(a)} className="text-stone-600 hover:text-stone-900">
                          Editar
                        </button>
                        {a.status === 'convidado' && (
                          <button type="button" onClick={() => reenviar(a)} className="text-emerald-700 hover:text-emerald-900">
                            Reenviar convite
                          </button>
                        )}
                        {confirmando === a.usuario_id ? (
                          <>
                            <button
                              type="button"
                              onClick={() => {
                                setConfirmando(null);
                                void retirar(a);
                              }}
                              className="text-rose-700 hover:text-rose-900"
                            >
                              Confirmar retirada
                            </button>
                            <button type="button" onClick={() => setConfirmando(null)} className="text-stone-500 hover:text-stone-800">
                              Cancelar
                            </button>
                          </>
                        ) : (
                          <button type="button" onClick={() => setConfirmando(a.usuario_id)} className="text-rose-700 hover:text-rose-900">
                            Retirar
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
