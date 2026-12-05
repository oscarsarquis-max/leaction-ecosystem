import { useAbrirPlanos } from '../lib/plano'

/**
 * Aviso no lugar de um recurso que não está no plano gratuito.
 * `recurso`: o que a pessoa tentou usar, em linguagem de tela.
 */
export default function PlanoAviso({ recurso, detalhe, className = '' }) {
  const { abrir, abrindo, erro } = useAbrirPlanos()
  return (
    <div
      className={`rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900 ${className}`}
      role="note"
    >
      <p className="font-semibold">{recurso} faz parte dos planos pagos.</p>
      {detalhe ? <p className="mt-1 leading-relaxed">{detalhe}</p> : null}
      <div className="mt-2 flex flex-wrap items-center gap-3">
        <button
          type="button"
          onClick={() => void abrir()}
          disabled={abrindo}
          className="rounded-lg bg-school-600 px-3 py-1.5 text-sm font-semibold text-white transition hover:bg-school-700 disabled:opacity-60"
        >
          {abrindo ? 'Abrindo planos…' : 'Ver planos'}
        </button>
        {erro ? (
          <span className="text-xs text-red-700" role="alert">
            {erro}
          </span>
        ) : null}
      </div>
    </div>
  )
}
