'use client';

/*
 * Convite: definir a senha da conta do Hub.
 * Contrato (prompt 174):
 *   GET  /hub-api/conta/convite/:token            → { ok, email } | { ok:false, erro:'invalido'|'expirado'|'usado' }
 *   POST /hub-api/conta/definir-senha { token, senha } → { ok } | { ok:false, erro:'invalido'|'expirado'|'usado'|'senha_fraca' }
 */
import { useEffect, useState, type FormEvent } from 'react';
import { Loader2 } from 'lucide-react';
import { EntrarCartao, botao, campo, rotulo } from '@/components/identidade/EntrarCartao';

const MINIMO = 10;
const ERROS: Record<string, string> = {
  invalido: 'Este link de convite não é válido.',
  expirado: 'Este link expirou. Peça um novo convite a quem administra o seu acesso.',
  usado: 'Este link já foi usado. Se não lembra a senha, peça um novo convite.',
  senha_fraca: `A senha precisa ter pelo menos ${MINIMO} caracteres.`,
};

export default function DefinirSenhaPage() {
  const [token, setToken] = useState('');
  const [email, setEmail] = useState<string | null>(null);
  const [senha, setSenha] = useState('');
  const [repete, setRepete] = useState('');
  const [erro, setErro] = useState<string | null>(null);
  const [pronto, setPronto] = useState(false);
  const [carregando, setCarregando] = useState(true);
  const [enviando, setEnviando] = useState(false);

  useEffect(() => {
    const t = new URLSearchParams(window.location.search).get('token') || '';
    setToken(t);
    if (!t) {
      setErro(ERROS.invalido);
      setCarregando(false);
      return;
    }
    fetch(`/hub-api/conta/convite/${encodeURIComponent(t)}`, { cache: 'no-store' })
      .then((r) => r.json())
      .then((d) => {
        if (d.ok) setEmail(d.email);
        else setErro(ERROS[d.erro] || ERROS.invalido);
      })
      .catch(() => setErro('Não foi possível abrir o convite agora. Tente de novo.'))
      .finally(() => setCarregando(false));
  }, []);

  const curta = senha.length > 0 && senha.length < MINIMO;
  const diferente = repete.length > 0 && repete !== senha;
  const pode = senha.length >= MINIMO && senha === repete && !enviando;

  async function salvar(e: FormEvent) {
    e.preventDefault();
    if (!pode) return;
    setEnviando(true);
    setErro(null);
    try {
      const resp = await fetch('/hub-api/conta/definir-senha', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ token, senha }),
      });
      const d = await resp.json().catch(() => ({}));
      if (d.ok) setPronto(true);
      else setErro(ERROS[d.erro] || 'Não foi possível salvar agora. Tente de novo.');
    } finally {
      setEnviando(false);
    }
  }

  if (carregando) {
    return (
      <EntrarCartao titulo="Definir senha">
        <div className="flex justify-center py-6 text-stone-400">
          <Loader2 className="size-5 animate-spin" aria-hidden />
        </div>
      </EntrarCartao>
    );
  }

  if (pronto) {
    return (
      <EntrarCartao titulo="Senha definida">
        <p className="text-sm text-stone-600">
          Pronto. Volte ao sistema para o qual você foi convidado e clique em entrar, usando <strong>{email}</strong> e a senha nova.
        </p>
      </EntrarCartao>
    );
  }

  if (!email) {
    return (
      <EntrarCartao titulo="Definir senha">
        <p className="rounded-lg bg-rose-50 px-3 py-2.5 text-sm text-rose-900">{erro}</p>
      </EntrarCartao>
    );
  }

  return (
    <EntrarCartao titulo="Definir senha" subtitulo={<>Conta <strong className="text-stone-700">{email}</strong></>}>
      <form onSubmit={salvar} className="space-y-4">
        <input type="email" value={email} autoComplete="username" readOnly hidden />
        <label className="block">
          <span className={rotulo}>Senha nova</span>
          <input
            type="password"
            value={senha}
            onChange={(e) => setSenha(e.target.value)}
            autoComplete="new-password"
            autoFocus
            className={campo}
          />
          <span className={`mt-1 block text-[11px] ${curta ? 'text-rose-700' : 'text-stone-400'}`}>
            Pelo menos {MINIMO} caracteres.
          </span>
        </label>
        <label className="block">
          <span className={rotulo}>Repita a senha</span>
          <input
            type="password"
            value={repete}
            onChange={(e) => setRepete(e.target.value)}
            autoComplete="new-password"
            className={campo}
          />
          {diferente && <span className="mt-1 block text-[11px] text-rose-700">As duas senhas não são iguais.</span>}
        </label>
        {erro && <p className="text-sm text-rose-700">{erro}</p>}
        <button type="submit" disabled={!pode} className={botao}>
          {enviando && <Loader2 className="size-4 animate-spin" aria-hidden />}
          Salvar senha
        </button>
      </form>
    </EntrarCartao>
  );
}
