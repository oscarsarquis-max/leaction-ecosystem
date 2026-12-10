import { useEffect, useState } from 'react';
import {
  getSectorBenchmark,
  recalculateSectorBenchmark,
  restoreSectorBenchmark,
  saveSectorBenchmarkPrior,
} from '../services/api';

function numero(value) {
  if (value == null || Number.isNaN(Number(value))) return '—';
  return Number(value).toLocaleString('pt-BR', { maximumFractionDigits: 2, minimumFractionDigits: 2 });
}

function quando(iso) {
  if (!iso) return 'ainda sem cálculo';
  const data = new Date(iso);
  if (Number.isNaN(data.getTime())) return 'ainda sem cálculo';
  return data.toLocaleString('pt-BR');
}

function gatilho(valor) {
  if (valor === 'rodada_concluida') return 'rodada concluída';
  if (valor === 'manual') return 'recálculo manual';
  return '—';
}

export default function SectorBenchmark() {
  const [frameworkId, setFrameworkId] = useState('educacao-v1');
  const [view, setView] = useState(null);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [form, setForm] = useState({
    dimension_key: 'SV',
    domain_key: 'ds',
    low: '',
    high: '',
    weight_k: '5',
    note: '',
  });

  function carregar(id) {
    setBusy(true);
    setError('');
    getSectorBenchmark(id)
      .then((data) => setView(data))
      .catch((err) => setError(err.message || 'Não foi possível carregar a referência.'))
      .finally(() => setBusy(false));
  }

  useEffect(() => {
    carregar(frameworkId);
  }, [frameworkId]);

  async function recalcular() {
    setBusy(true);
    setError('');
    try {
      const data = await recalculateSectorBenchmark(frameworkId);
      setView(data);
    } catch (err) {
      setError(err.message || 'Não foi possível recalcular.');
    } finally {
      setBusy(false);
    }
  }

  async function registrar(event) {
    event.preventDefault();
    setBusy(true);
    setError('');
    try {
      await saveSectorBenchmarkPrior({
        framework_id: frameworkId,
        dimension_key: form.dimension_key,
        domain_key: form.domain_key === 'dimensao' ? null : form.domain_key,
        low: Number(String(form.low).replace(',', '.')),
        high: Number(String(form.high).replace(',', '.')),
        weight_k: Number(form.weight_k),
        note: form.note,
      });
      const data = await recalculateSectorBenchmark(frameworkId);
      setView(data);
    } catch (err) {
      setError(err.message || 'Não foi possível registrar o ajuste.');
    } finally {
      setBusy(false);
    }
  }

  async function voltar(dimensionKey, domainKey) {
    setBusy(true);
    setError('');
    try {
      await restoreSectorBenchmark({
        framework_id: frameworkId,
        dimension_key: dimensionKey,
        domain_key: domainKey,
      });
      const data = await recalculateSectorBenchmark(frameworkId);
      setView(data);
    } catch (err) {
      setError(err.message || 'Não foi possível voltar ao original.');
    } finally {
      setBusy(false);
    }
  }

  const dimensoes = view?.dimensions || [];
  const dominios = dimensoes[0]?.cells || [];

  return (
    <div className="space-y-6">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="text-xs font-semibold uppercase tracking-wider text-chameleon">Global</p>
          <h1 className="text-2xl font-bold text-slate-900">Referência do setor</h1>
          <p className="mt-1 max-w-2xl text-sm text-slate-500">
            O ponto de partida é a referência original do PanelDX. Os casos reais vão ganhando peso.
            A original não se altera.
          </p>
        </div>
        <button
          type="button"
          onClick={recalcular}
          disabled={busy}
          className="rounded-lg bg-emerald-700 px-4 py-2 text-sm font-semibold text-white disabled:opacity-60"
        >
          Recalcular referência
        </button>
      </header>

      {error && (
        <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">{error}</div>
      )}

      <div className="flex flex-wrap items-center gap-4">
        <label className="text-sm text-slate-700">
          Framework
          <select
            className="ml-2 rounded-lg border border-slate-300 bg-white px-3 py-2"
            value={frameworkId}
            onChange={(event) => setFrameworkId(event.target.value)}
          >
            {(view?.frameworks || [{ id: frameworkId, name: frameworkId }]).map((item) => (
              <option key={item.id} value={item.id}>
                {item.name}
              </option>
            ))}
          </select>
        </label>
        <p className="text-sm text-slate-600">
          Último cálculo: {quando(view?.snapshot?.computed_at)}. Empresas que entraram:{' '}
          {view?.snapshot?.n_companies ?? 0}. Origem: {gatilho(view?.snapshot?.trigger)}.
        </p>
      </div>

      <p className="text-sm text-slate-600">
        Baseline original: {view?.baseline_rows ?? 0} linhas de {view?.baseline_sector || 'Educação'}.
        {view?.fallback_education
          ? ' Este framework não tem linhas próprias e usa esse mesmo ponto de partida.'
          : ''}
      </p>

      {(view?.movements || []).length > 0 && (
        <ul className="flex flex-wrap gap-2 text-xs text-slate-600">
          {view.movements.map((item) => (
            <li key={item.id_movi} className="rounded-full bg-slate-100 px-3 py-1">
              {item.id_movi}. {item.name} {item.interval}
            </li>
          ))}
        </ul>
      )}

      <form onSubmit={registrar} className="grid gap-3 rounded-2xl border border-slate-200 bg-white p-4 md:grid-cols-6">
        <label className="text-xs font-semibold text-slate-500">
          Dimensão
          <select
            className="mt-1 w-full rounded-lg border border-slate-300 px-2 py-2 text-sm"
            value={form.dimension_key}
            onChange={(event) => setForm({ ...form, dimension_key: event.target.value })}
          >
            {dimensoes.map((item) => (
              <option key={item.dimension_key} value={item.dimension_key}>
                {item.name}
              </option>
            ))}
          </select>
        </label>
        <label className="text-xs font-semibold text-slate-500">
          Célula
          <select
            className="mt-1 w-full rounded-lg border border-slate-300 px-2 py-2 text-sm"
            value={form.domain_key}
            onChange={(event) => setForm({ ...form, domain_key: event.target.value })}
          >
            <option value="dimensao">Dimensão inteira</option>
            {dominios.map((item) => (
              <option key={item.domain_key} value={item.domain_key}>
                {item.domain_name}
              </option>
            ))}
          </select>
        </label>
        <label className="text-xs font-semibold text-slate-500">
          Piso
          <input
            required
            className="mt-1 w-full rounded-lg border border-slate-300 px-2 py-2 text-sm"
            value={form.low}
            onChange={(event) => setForm({ ...form, low: event.target.value })}
          />
        </label>
        <label className="text-xs font-semibold text-slate-500">
          Teto
          <input
            required
            className="mt-1 w-full rounded-lg border border-slate-300 px-2 py-2 text-sm"
            value={form.high}
            onChange={(event) => setForm({ ...form, high: event.target.value })}
          />
        </label>
        <label className="text-xs font-semibold text-slate-500">
          Peso inicial
          <input
            required
            className="mt-1 w-full rounded-lg border border-slate-300 px-2 py-2 text-sm"
            value={form.weight_k}
            onChange={(event) => setForm({ ...form, weight_k: event.target.value })}
          />
        </label>
        <label className="text-xs font-semibold text-slate-500 md:col-span-6">
          Nota
          <input
            className="mt-1 w-full rounded-lg border border-slate-300 px-2 py-2 text-sm"
            value={form.note}
            onChange={(event) => setForm({ ...form, note: event.target.value })}
          />
        </label>
        <button
          type="submit"
          disabled={busy}
          className="rounded-lg border border-slate-300 px-3 py-2 text-sm font-semibold text-slate-800 md:col-span-2"
        >
          Registrar ajuste
        </button>
      </form>

      {dimensoes.map((dimensao) => (
        <section key={dimensao.dimension_key} className="rounded-2xl border border-slate-200 bg-white p-4">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <h2 className="font-display text-lg font-semibold">{dimensao.name}</h2>
              <p className="text-sm text-slate-600">
                Original {numero(dimensao.baseline_midpoint)}. Publicado{' '}
                {numero(dimensao.stats?.published_median)}. Escolas {dimensao.stats?.n ?? 0}.
                {dimensao.stats?.prior_used ? ' Ajuste do sysadmin em uso.' : ''}
              </p>
              <p className="text-xs text-slate-500">
                p25 {numero(dimensao.stats?.p25)} · p50 {numero(dimensao.stats?.p50)} · p75{' '}
                {numero(dimensao.stats?.p75)}
              </p>
            </div>
            <button
              type="button"
              className="text-sm font-semibold text-emerald-800"
              onClick={() => voltar(dimensao.dimension_key, null)}
            >
              Voltar ao original
            </button>
          </div>
          <div className="mt-3 overflow-x-auto">
            <table className="min-w-full text-left text-sm">
              <thead className="text-xs uppercase tracking-wide text-slate-400">
                <tr>
                  <th className="py-2 pr-3">Célula</th>
                  <th className="py-2 pr-3">Original</th>
                  <th className="py-2 pr-3">Movimento</th>
                  <th className="py-2 pr-3">n</th>
                  <th className="py-2 pr-3">p25</th>
                  <th className="py-2 pr-3">p50</th>
                  <th className="py-2 pr-3">p75</th>
                  <th className="py-2 pr-3">Publicado</th>
                  <th className="py-2">Ajuste</th>
                </tr>
              </thead>
              <tbody>
                {dimensao.cells.map((celula) => (
                  <tr key={celula.domain_key} className="border-t border-slate-100">
                    <td className="py-2 pr-3">{celula.domain_name}</td>
                    <td className="py-2 pr-3">
                      {celula.baseline?.grad_refb || numero(celula.baseline_midpoint)}
                    </td>
                    <td className="py-2 pr-3">
                      {celula.baseline?.movement_name
                        ? `${celula.baseline.movement_name} (${celula.baseline.id_movi})`
                        : celula.baseline?.id_movi ?? '—'}
                    </td>
                    <td className="py-2 pr-3">{celula.stats?.n ?? 0}</td>
                    <td className="py-2 pr-3">{numero(celula.stats?.p25)}</td>
                    <td className="py-2 pr-3">{numero(celula.stats?.p50)}</td>
                    <td className="py-2 pr-3">{numero(celula.stats?.p75)}</td>
                    <td className="py-2 pr-3">
                      {numero(celula.stats?.published_median)}
                      {celula.stats?.prior_used ? ' · ajuste' : ''}
                    </td>
                    <td className="py-2">
                      <button
                        type="button"
                        className="font-semibold text-emerald-800"
                        onClick={() => voltar(dimensao.dimension_key, celula.domain_key)}
                      >
                        Voltar ao original
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      ))}
    </div>
  );
}
