import { useCallback } from 'react'
import { useNavigate } from 'react-router-dom'
import { useAuth } from './auth'

/**
 * Plano da escola (vem em /api/auth/me → user.plano).
 * 'gratuito' = um usuário (o gestor), sem IA e sem convidar professores.
 * Sem o campo (contas antigas) a escola é tratada como paga.
 */
export const PLANO_GRATUITO = 'gratuito'

export const LIMITES_GRATUITO = 'Um usuário, sem IA e sem convidar professores.'

export function ehGratuito(user) {
  return String(user?.plano || '').toLowerCase() === PLANO_GRATUITO
}

export function usePlano() {
  const { user } = useAuth()
  const gratuito = ehGratuito(user)
  return {
    plano: gratuito ? PLANO_GRATUITO : 'pago',
    gratuito,
    podeUsarIa: !gratuito,
    podeConvidar: !gratuito,
  }
}

/**
 * Abre os planos: a compra de licenças da escola (Equipe › Comprar licenças),
 * que já cria a sessão de pagamento no Action Hub para esta instituição.
 */
export function useAbrirPlanos() {
  const navigate = useNavigate()
  const abrir = useCallback(() => {
    navigate('/equipe?planos=1')
  }, [navigate])
  return { abrir, abrindo: false, erro: '' }
}

/** Erro 403 do backend quando o recurso não está no plano gratuito. */
export function ehBloqueioDePlano(body) {
  return String(body?.code || '').startsWith('plano_')
}
