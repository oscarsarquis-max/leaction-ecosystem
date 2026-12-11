import { useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { redeemPasswordInvite } from '../services/api';

export default function DefinirSenha() {
  const token = useMemo(() => window.location.hash.replace(/^#/, '').trim(), []);
  const [password, setPassword] = useState('');
  const [confirm, setConfirm] = useState('');
  const [error, setError] = useState('');
  const [done, setDone] = useState(false);
  const [busy, setBusy] = useState(false);

  async function submit(event) {
    event.preventDefault();
    setError('');
    if (!token) {
      setError('Este convite não vale mais. Peça outro ao time.');
      return;
    }
    if (password.length < 8) {
      setError('A senha precisa ter pelo menos 8 caracteres.');
      return;
    }
    if (password !== confirm) {
      setError('As duas senhas precisam ser iguais.');
      return;
    }
    setBusy(true);
    try {
      await redeemPasswordInvite(token, password);
      window.history.replaceState({}, '', '/definir-senha');
      setDone(true);
    } catch (err) {
      setError(err.message || 'Não foi possível definir a senha.');
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="mx-auto flex min-h-screen max-w-md flex-col justify-center px-4 py-10">
      <h1 className="font-display text-2xl font-semibold text-slate-900">Definir sua senha</h1>
      <p className="mt-2 text-sm text-slate-600">
        Escolha a senha que você vai usar para entrar no Chamelleon. O link vale uma vez e por 72 horas.
      </p>
      {done ? (
        <div className="mt-6 rounded-2xl border border-green-200 bg-green-50 p-4 text-sm text-green-900">
          <p>Senha definida. Entre com seu e-mail e a senha que você escolheu.</p>
          <Link to="/acesso" className="mt-3 inline-flex min-h-11 items-center font-semibold text-[#15803d]">
            Ir para o acesso
          </Link>
        </div>
      ) : (
        <form onSubmit={submit} className="mt-6 space-y-3">
          {error ? <p className="rounded-xl bg-red-50 px-3 py-2 text-sm text-red-800">{error}</p> : null}
          <label className="block text-sm">
            <span className="font-medium text-slate-700">Senha</span>
            <input
              type="password"
              autoComplete="new-password"
              value={password}
              onChange={(event) => setPassword(event.target.value)}
              className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2"
              required
            />
          </label>
          <label className="block text-sm">
            <span className="font-medium text-slate-700">Confirmar senha</span>
            <input
              type="password"
              autoComplete="new-password"
              value={confirm}
              onChange={(event) => setConfirm(event.target.value)}
              className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2"
              required
            />
          </label>
          <button
            type="submit"
            disabled={busy}
            className="min-h-11 w-full rounded-xl bg-[#15803d] px-4 text-sm font-semibold text-white disabled:opacity-60"
          >
            {busy ? 'Salvando…' : 'Definir senha'}
          </button>
        </form>
      )}
    </main>
  );
}
