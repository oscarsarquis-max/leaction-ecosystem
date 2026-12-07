import { useEffect, useRef, useState } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'
import { useAuth } from '../lib/auth'
import { ehGratuito, LIMITES_GRATUITO, useAbrirPlanos } from '../lib/plano'

const ESPERA_MS = 4000
const ESPERA_MAX = 15 // ~1 min

/**
 * Faixa abaixo do cabeçalho:
 * - escola gratuita: o que o plano inclui + "Ver planos";
 * - volta do Hub com ?paid=1: espera o aviso de pagamento chegar e libera a escola.
 */
export default function PlanoFaixa() {
  const { user, setUser } = useAuth()
  const location = useLocation()
  const navigate = useNavigate()
  const { abrir, abrindo, erro } = useAbrirPlanos()
  const gratuito = ehGratuito(user)
  const voltouDoPagamento = new URLSearchParams(location.search).get('paid') === '1'
  const [estado, setEstado] = useState(voltouDoPagamento ? 'aguardando' : 'normal')
  const tentativas = useRef(0)

  useEffect(() => {
    if (!voltouDoPagamento) return undefined
    if (!gratuito) {
      setEstado('liberado')
      return undefined
    }
    let cancel = false
    let timer = null
    const checar = async () => {
      tentativas.current += 1
      try {
        const res = await fetch('/api/auth/me', { credentials: 'include' })
        const body = await res.json().catch(() => ({}))
        if (cancel) return
        if (body.authenticated && body.user && !ehGratuito(body.user)) {
          setUser(body.user)
          setEstado('liberado')
          return
        }
      } catch {
        /* tenta de novo */
      }
      if (cancel) return
      if (tentativas.current >= ESPERA_MAX) {
        setEstado('demorando')
        return
      }
      timer = setTimeout(checar, ESPERA_MS)
    }
    void checar()
    return () => {
      cancel = true
      if (timer) clearTimeout(timer)
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [voltouDoPagamento])

  function limparParametro() {
    const params = new URLSearchParams(location.search)
    params.delete('paid')
    const qs = params.toString()
    navigate(`${location.pathname}${qs ? `?${qs}` : ''}`, { replace: true })
    setEstado('normal')
  }

  if (estado === 'liberado') {
    return (
      <div className="border-b border-school-100 bg-school-50" role="status">
        <div className="mx-auto flex max-w-[90rem] flex-wrap items-center gap-3 px-4 py-2.5 text-sm text-school-900 sm:px-6">
          <p>
            <strong>Pagamento confirmado.</strong> A escola já pode convidar professores e usar a IA.
          </p>
          <button
            type="button"
            onClick={limparParametro}
            className="ml-auto text-xs font-semibold text-school-700 underline-offset-2 hover:underline"
          >
            Fechar
          </button>
        </div>
      </div>
    )
  }

  if (estado === 'aguardando' || estado === 'demorando') {
    return (
      <div className="border-b border-amber-200 bg-amber-50" role="status" aria-live="polite">
        <div className="mx-auto max-w-[90rem] px-4 py-2.5 text-sm text-amber-900 sm:px-6">
          {estado === 'aguardando' ? (
            <p>
              <strong>Recebemos o seu retorno do pagamento.</strong> Assim que o Action Hub confirmar,
              a escola é liberada aqui mesmo. Pode levar alguns segundos.
            </p>
          ) : (
            <p>
              <strong>O pagamento ainda não foi confirmado.</strong> Pagamentos por boleto ou Pix podem
              levar mais tempo. Recarregue a página mais tarde; se continuar assim, fale com a equipe
              inove4us.
            </p>
          )}
        </div>
      </div>
    )
  }

  if (!gratuito) return null

  return (
    <div className="border-b border-amber-200 bg-amber-50">
      <div className="mx-auto flex max-w-[90rem] flex-wrap items-center gap-x-4 gap-y-2 px-4 py-2 text-sm text-amber-900 sm:px-6">
        <p>
          <strong>Escola gratuita.</strong> {LIMITES_GRATUITO}
        </p>
        <div className="ml-auto flex items-center gap-3">
          {erro ? (
            <span className="text-xs text-red-700" role="alert">
              {erro}
            </span>
          ) : null}
          <button
            type="button"
            onClick={() => void abrir()}
            disabled={abrindo}
            className="rounded-lg bg-school-600 px-3 py-1.5 text-xs font-semibold text-white transition hover:bg-school-700 disabled:opacity-60 sm:text-sm"
          >
            {abrindo ? 'Abrindo planos…' : 'Ver planos'}
          </button>
        </div>
      </div>
    </div>
  )
}
