'use client';

/*
 * Login único do Hub (OpenID Connect) — tela de interação.
 * Contrato (prompt 174), tudo sob o mesmo domínio:
 *   GET  /hub-api/oidc/interacao/:uid            → { ok, cliente, etapa: 'login'|'codigo', destino? }
 *   POST /hub-api/oidc/interacao/:uid/login      { email, senha } → { ok, etapa:'codigo', destino } | { ok, redirect }
 *   POST /hub-api/oidc/interacao/:uid/codigo     { codigo }       → { ok, redirect }
 *   POST /hub-api/oidc/interacao/:uid/reenviar                    → { ok }
 *   Erro: { ok:false, erro: 'credenciais'|'sem_acesso'|'codigo_invalido'|'expirado'|'bloqueado'|'interacao_expirada' }
 */
import { use, useEffect, useState, type FormEvent } from 'react';
import { Loader2 } from 'lucide-react';
import { EntrarCartao, botao, campo, rotulo } from '@/components/identidade/EntrarCartao';

type Etapa = 'carregando' | 'login' | 'codigo' | 'erro';

const MENSAGENS: Record<string, string> = {
  credenciais: 'E-mail ou senha incorretos.',
  sem_acesso: 'Esta conta não tem acesso a este sistema. Fale com quem administra o seu acesso.',
  codigo_invalido: 'Código incorreto. Confira o e-mail e tente de novo.',
  expirado: 'O código expirou. Peça um novo.',
  bloqueado: 'Muitas tentativas. Aguarde alguns minutos e tente de novo.',
  interacao_expirada: 'Esta tela de entrada expirou. Volte ao sistema e clique em entrar de novo.',
};

function mensagem(erro: unknown): string {
  return (typeof erro === 'string' && MENSAGENS[erro]) || 'Não foi possível entrar agora. Tente de novo.';
}

async function enviar(url: string, corpo?: unknown) {
  const resp = await fetch(url, {
    method: corpo === undefined ? 'GET' : 'POST',
    headers: corpo === undefined ? undefined : { 'Content-Type': 'application/json' },
    body: corpo === undefined ? undefined : JSON.stringify(corpo),
    credentials: 'include',
    cache: 'no-store',
  });
  const data = await resp.json().catch(() => ({}));
  return data as { ok?: boolean; erro?: string; etapa?: string; destino?: string; redirect?: string; cliente?: string };
}

export default function EntrarPage({ params }: { params: Promise<{ uid: string }> }) {
  const { uid } = use(params);
  const base = `/hub-api/oidc/interacao/${encodeURIComponent(uid)}`;
  const [etapa, setEtapa] = useState<Etapa>('carregando');
  const [cliente, setCliente] = useState('o sistema');
  const [destino, setDestino] = useState('');
  const [email, setEmail] = useState('');
  const [senha, setSenha] = useState('');
  const [codigo, setCodigo] = useState('');
  const [erro, setErro] = useState<string | null>(null);
  const [aviso, setAviso] = useState<string | null>(null);
  const [enviando, setEnviando] = useState(false);

  useEffect(() => {
    let cancelado = false;
    enviar(base).then((d) => {
      if (cancelado) return;
      if (!d.ok) {
        setErro(mensagem(d.erro || 'interacao_expirada'));
        setEtapa('erro');
        return;
      }
      if (d.cliente) setCliente(d.cliente);
      if (d.destino) setDestino(d.destino);
      setEtapa(d.etapa === 'codigo' ? 'codigo' : 'login');
    });
    return () => {
      cancelado = true;
    };
  }, [base]);

  function seguir(d: Awaited<ReturnType<typeof enviar>>) {
    if (d.ok && d.redirect) {
      window.location.assign(d.redirect);
      return true;
    }
    if (d.ok && d.etapa === 'codigo') {
      setDestino(d.destino || '');
      setEtapa('codigo');
      return true;
    }
    return false;
  }

  async function entrar(e: FormEvent) {
    e.preventDefault();
    setEnviando(true);
    setErro(null);
    const d = await enviar(`${base}/login`, { email: email.trim().toLowerCase(), senha });
    setEnviando(false);
    if (!seguir(d)) setErro(mensagem(d.erro));
  }

  async function confirmar(e: FormEvent) {
    e.preventDefault();
    setEnviando(true);
    setErro(null);
    const d = await enviar(`${base}/codigo`, { codigo: codigo.trim() });
    setEnviando(false);
    if (!seguir(d)) setErro(mensagem(d.erro));
  }

  async function reenviar() {
    setErro(null);
    setAviso(null);
    const d = await enviar(`${base}/reenviar`, {});
    if (d.ok) setAviso('Enviamos um novo código.');
    else setErro(mensagem(d.erro));
  }

  if (etapa === 'carregando') {
    return (
      <EntrarCartao titulo="Entrar">
        <div className="flex justify-center py-6 text-stone-400">
          <Loader2 className="size-5 animate-spin" aria-hidden />
        </div>
      </EntrarCartao>
    );
  }

  if (etapa === 'erro') {
    return (
      <EntrarCartao titulo="Entrar">
        <p className="rounded-lg bg-rose-50 px-3 py-2.5 text-sm text-rose-900">{erro}</p>
      </EntrarCartao>
    );
  }

  if (etapa === 'codigo') {
    return (
      <EntrarCartao
        titulo="Confirme que é você"
        subtitulo={
          <>
            Enviamos um código de 6 dígitos para <strong className="text-stone-700">{destino || 'o seu e-mail'}</strong>. Ele vale
            por 10 minutos.
          </>
        }
      >
        <form onSubmit={confirmar} className="space-y-4">
          <label className="block">
            <span className={rotulo}>Código</span>
            <input
              value={codigo}
              onChange={(e) => setCodigo(e.target.value.replace(/\D/g, '').slice(0, 6))}
              inputMode="numeric"
              autoComplete="one-time-code"
              autoFocus
              placeholder="000000"
              className={`${campo} text-center text-xl tracking-[0.5em] tabular-nums`}
            />
          </label>
          {erro && <p className="text-sm text-rose-700">{erro}</p>}
          {aviso && <p className="text-sm text-emerald-700">{aviso}</p>}
          <button type="submit" disabled={codigo.length !== 6 || enviando} className={botao}>
            {enviando && <Loader2 className="size-4 animate-spin" aria-hidden />}
            Confirmar
          </button>
          <button type="button" onClick={reenviar} className="w-full text-center text-sm font-medium text-stone-500 hover:text-stone-800">
            Não chegou? Enviar outro código
          </button>
        </form>
      </EntrarCartao>
    );
  }

  return (
    <EntrarCartao titulo={`Entrar no ${cliente}`} subtitulo="Use a sua conta do Action Hub.">
      <form onSubmit={entrar} className="space-y-4">
        <label className="block">
          <span className={rotulo}>E-mail</span>
          <input
            type="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            autoComplete="username"
            autoFocus
            required
            className={campo}
          />
        </label>
        <label className="block">
          <span className={rotulo}>Senha</span>
          <input
            type="password"
            value={senha}
            onChange={(e) => setSenha(e.target.value)}
            autoComplete="current-password"
            required
            className={campo}
          />
        </label>
        {erro && <p className="text-sm text-rose-700">{erro}</p>}
        <button type="submit" disabled={!email.trim() || !senha || enviando} className={botao}>
          {enviando && <Loader2 className="size-4 animate-spin" aria-hidden />}
          Entrar
        </button>
      </form>
    </EntrarCartao>
  );
}
