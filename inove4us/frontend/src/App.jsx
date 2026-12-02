import { Navigate, Route, Routes, useLocation } from 'react-router-dom'
import { useEffect, useState } from 'react'
import { AuthBalanceSync, AuthProvider, useAuth } from './lib/auth'
import { api } from './lib/api'
import BrandLogo from './components/BrandLogo'
import AssistenteChat from './components/AssistenteChat'
import CrmPageTracker from './components/CrmPageTracker'
import { CrmEvents, trackEvent } from './lib/tracking'
import NinaOnboarding from './components/NinaOnboarding'
import { requestNinaOnboardingReplay } from './lib/ninaOnboarding'
import Acesso from './pages/Acesso'
import PaymentFailurePage from './pages/billing/PaymentFailurePage'
import PaymentPendingPage from './pages/billing/PaymentPendingPage'
import PaymentSuccessPage from './pages/billing/PaymentSuccessPage'
import DailyDashboard from './pages/DailyDashboard'
import DailyPlanner from './pages/DailyPlanner'
import DesafioPage from './pages/DesafioPage'
import ExecucaoPage from './pages/ExecucaoPage'
import ConvitePage from './pages/ConvitePage'
import AulaApresentacaoPage from './pages/AulaApresentacaoPage'
import DiaADiaApresentacaoPage from './pages/DiaADiaApresentacaoPage'
import TreinamentoPage from './pages/TreinamentoPage'
import EscolaManualPage from './pages/EscolaManualPage'
import ImportacoesPage from './pages/ImportacoesPage'
import InstituicoesPage from './pages/InstituicoesPage'
import MesaDoInovador from './pages/MesaDoInovador'
import MesaDoDesafioPage from './pages/MesaDoDesafioPage'
import PlanosPage from './pages/PlanosPage'

function LoadingScreen({ label = 'Carregando…' }) {
  return (
    <div className="flex min-h-screen flex-col items-center justify-center gap-4 px-6">
      <BrandLogo
        variant="internal"
        className="h-28 w-auto max-w-[400px] object-contain"
      />
      <p className="text-sm text-bordo-soft">{label}</p>
    </div>
  )
}

function safeNextPath(raw) {
  if (!raw || typeof raw !== 'string') return null
  const t = raw.trim()
  if (!t.startsWith('/') || t.startsWith('//')) return null
  if (t.startsWith('/acesso')) return null
  return t
}

function ProtectedRoute({ children }) {
  const { user, loading } = useAuth()
  const location = useLocation()
  if (loading) return <LoadingScreen label="Carregando sessão…" />
  if (!user) {
    const next = encodeURIComponent(`${location.pathname}${location.search || ''}`)
    return <Navigate to={`/acesso?next=${next}`} replace />
  }
  return (
    <>
      {children}
      <NinaOnboarding />
      <AssistenteChat />
    </>
  )
}

function inviteErrorMessage(err) {
  const code = err?.data?.code || err?.data?.reason || ''
  if (code === 'convite_nao_encontrado' || code === 'instituicao_id_missing') {
    return 'Não encontramos convite da escola para este e-mail. Confira se está logado com o mesmo e-mail que a coordenação cadastrou ou peça um novo convite.'
  }
  if (err?.status === 502 || err?.status === 503) {
    return 'A escola não respondeu agora. Tente abrir o link do convite de novo em alguns minutos.'
  }
  return 'Algo falhou ao confirmar o convite. Avise a coordenação da escola.'
}

/** Rota autenticada sem a Nina/assistente por cima (ex.: slides em tela cheia). */
function RequireAuthBare({ children }) {
  const { user, loading } = useAuth()
  const location = useLocation()
  if (loading) return <LoadingScreen label="Carregando sessão…" />
  if (!user) {
    const next = encodeURIComponent(`${location.pathname}${location.search || ''}`)
    return <Navigate to={`/acesso?next=${next}`} replace />
  }
  return children
}

/** Já logado em /acesso — preserva ?reset_onboarding=1 para a Nina e aceita ?school_invite=1. */
function AlreadyAuthedRedirect({ user, nextPath }) {
  const location = useLocation()
  const { setUser } = useAuth()
  const [ready, setReady] = useState(false)
  const [inviteIssue, setInviteIssue] = useState(null)
  const target = nextPath || '/mesa-do-inovador'

  useEffect(() => {
    let cancelled = false
    ;(async () => {
      try {
        const sp = new URLSearchParams(location.search)
        if (sp.get('reset_onboarding') === '1' && user?.id_clie) {
          requestNinaOnboardingReplay(user.id_clie)
          try {
            const data = await api.resetNinaOnboarding()
            if (!cancelled) {
              setUser((prev) =>
                prev
                  ? {
                      ...prev,
                      ...(data?.user || {}),
                      nina_onboarding_done: false,
                    }
                  : prev,
              )
            }
          } catch {
            if (!cancelled) {
              setUser((prev) =>
                prev ? { ...prev, nina_onboarding_done: false } : prev,
              )
            }
          }
        }
        // Convite School com sessão já aberta: aceita aqui (o backend usa o e-mail da sessão).
        if (sp.get('school_invite') === '1' && user?.id_clie) {
          try {
            const bind = await api.aceitarConviteEscola({})
            if (!cancelled && bind?.user) {
              setUser((prev) => (prev ? { ...prev, ...bind.user } : prev))
            }
            void trackEvent(CrmEvents.CONVITE_ESCOLA_ACEITAR, {
              url: '/acesso',
              idUsuario: user.id_clie,
              dados: {
                instituicao_id:
                  bind?.user?.instituicao_b2b_id || bind?.result?.instituicao_b2b_id || null,
                convite_id: bind?.result?.vinculo_id || null,
              },
            })
          } catch (err) {
            if (!cancelled) setInviteIssue(inviteErrorMessage(err))
          }
        }
      } finally {
        if (!cancelled) setReady(true)
      }
    })()
    return () => {
      cancelled = true
    }
  }, [location.search, user?.id_clie, setUser])

  if (!ready) return <LoadingScreen label="Preparando…" />
  if (inviteIssue) {
    return (
      <div className="flex min-h-screen items-center justify-center px-4">
        <div
          role="alert"
          className="w-full max-w-md rounded-2xl border border-amber-200 bg-amber-50 px-6 py-5 text-sm text-amber-900 shadow-soft"
        >
          <p className="font-semibold">Não conseguimos vincular sua conta à escola</p>
          <p className="mt-1 leading-relaxed">{inviteIssue}</p>
          <p className="mt-2 text-xs text-amber-800/80">
            Você está logado como {user?.mail_clie || 'este usuário'}.
          </p>
          <button
            type="button"
            className="btn-primary mt-4 w-full"
            onClick={() => setInviteIssue(null)}
          >
            Ir para a Mesa
          </button>
        </div>
      </div>
    )
  }
  return <Navigate to={target} replace />
}

function AppRoutes() {
  const { user, loading } = useAuth()
  const location = useLocation()
  const nextParam = safeNextPath(new URLSearchParams(location.search).get('next'))

  if (loading) return <LoadingScreen />

  return (
    <Routes>
      <Route
        path="/acesso"
        element={
          user ? (
            <AlreadyAuthedRedirect user={user} nextPath={nextParam} />
          ) : (
            <Acesso />
          )
        }
      />
      <Route path="/convite/:token" element={<ConvitePage />} />
      <Route path="/treinamento" element={<TreinamentoPage />} />
      <Route path="/escola" element={<EscolaManualPage />} />
      <Route
        path="/desafios/:desafioId/aulas/:aulaId/apresentacao"
        element={
          <RequireAuthBare>
            <AulaApresentacaoPage />
          </RequireAuthBare>
        }
      />
      <Route
        path="/dia-a-dia/:id/apresentacao"
        element={
          <RequireAuthBare>
            <DiaADiaApresentacaoPage />
          </RequireAuthBare>
        }
      />
      <Route
        path="/mesa-do-inovador"
        element={
          <ProtectedRoute>
            <MesaDoInovador />
          </ProtectedRoute>
        }
      />
      <Route
        path="/planos"
        element={
          <ProtectedRoute>
            <PlanosPage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/plans"
        element={
          <ProtectedRoute>
            <PlanosPage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/desafios/:desafioId"
        element={
          <ProtectedRoute>
            <MesaDoDesafioPage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/desafio"
        element={
          <ProtectedRoute>
            <DesafioPage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/instituicoes"
        element={
          <ProtectedRoute>
            <InstituicoesPage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/importacoes"
        element={
          <ProtectedRoute>
            <ImportacoesPage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/dia-a-dia"
        element={
          <ProtectedRoute>
            <DailyDashboard />
          </ProtectedRoute>
        }
      />
      <Route
        path="/dia-a-dia/nova"
        element={
          <ProtectedRoute>
            <DailyPlanner />
          </ProtectedRoute>
        }
      />
      <Route
        path="/dia-a-dia/:id"
        element={
          <ProtectedRoute>
            <DailyPlanner />
          </ProtectedRoute>
        }
      />
      <Route
        path="/execucao/:idEvento"
        element={
          <ProtectedRoute>
            <ExecucaoPage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/pagamento/sucesso"
        element={
          <ProtectedRoute>
            <PaymentSuccessPage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/pagamento/pendente"
        element={
          <ProtectedRoute>
            <PaymentPendingPage />
          </ProtectedRoute>
        }
      />
      <Route
        path="/pagamento/erro"
        element={
          <ProtectedRoute>
            <PaymentFailurePage />
          </ProtectedRoute>
        }
      />
      <Route
        path="*"
        element={<Navigate to={user ? '/mesa-do-inovador' : '/acesso'} replace />}
      />
    </Routes>
  )
}

export default function App() {
  return (
    <AuthProvider>
      <AuthBalanceSync />
      <CrmPageTracker />
      <AppRoutes />
    </AuthProvider>
  )
}
