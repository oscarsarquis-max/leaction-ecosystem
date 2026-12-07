import { BrowserRouter, Navigate, Outlet, Route, Routes, useLocation } from 'react-router-dom'
import AdminLayout from './layouts/AdminLayout'
import CrmPageTracker from './components/CrmPageTracker'
import { AuthProvider, useAuth } from './lib/auth'
import { hasAnyZona, pathAllowed } from './lib/rbac'
import Acesso from './pages/Acesso'
import Dashboard from './pages/Dashboard'
import TeamManagement from './pages/TeamManagement'
import PedagogicalEditor from './pages/PedagogicalEditor'
import SecretariaOperacional from './pages/SecretariaOperacional'
import DesempenhoProfessores from './pages/DesempenhoProfessores'
import Market from './pages/Market'
import SemPermissao from './pages/SemPermissao'
import RoteiroGuiado from './pages/RoteiroGuiado'
import HomologacaoAdmin from './pages/HomologacaoAdmin'

/** Homologação é ferramenta interna: só quem homologa (user.homologacao) entra. */
function SoHomologacao({ children }) {
  const { user } = useAuth()
  if (!user?.homologacao) return <SemPermissao />
  return children
}

function ZoneGate({ zonasRequired, children }) {
  const { user } = useAuth()
  const zonas = user?.zonas || []

  if (!hasAnyZona(zonas, zonasRequired)) {
    return <SemPermissao zonasRequired={zonasRequired} />
  }
  return children
}

function ProtectedShell() {
  const { authenticated, booting, user, logout } = useAuth()
  const location = useLocation()

  if (booting) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-panel text-sm text-muted">
        Carregando…
      </div>
    )
  }

  if (!authenticated) {
    const next = `${location.pathname}${location.search}`
    const q = next && next !== '/acesso' ? `?next=${encodeURIComponent(next)}` : ''
    return <Navigate to={`/acesso${q}`} replace />
  }

  const zonas = user?.zonas || []

  // Autenticado sem nenhuma zona ativa
  if (!zonas.length && location.pathname !== '/sem-permissao') {
    return <Navigate to="/sem-permissao" replace />
  }

  if (
    zonas.length &&
    !pathAllowed(location.pathname, zonas) &&
    location.pathname !== '/' &&
    location.pathname !== '/sem-permissao'
  ) {
    return <SemPermissao />
  }

  const gestorNome = user?.cargo
    ? `${user.nome} · ${user.cargo}`
    : user?.nome || 'Gestor'
  const escolaNome =
    user?.instituicao_nome || user?.razao_social || 'Instituição'

  return (
    <AdminLayout
      escolaNome={escolaNome}
      gestorNome={gestorNome}
      zonas={zonas}
      onSair={logout}
    >
      <Outlet />
    </AdminLayout>
  )
}

function HomeEntry() {
  const { user } = useAuth()
  const zonas = user?.zonas || []
  if (!pathAllowed('/', zonas)) {
    return <SemPermissao zonasRequired={['pedagogico']} />
  }
  return <Dashboard />
}

export default function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <CrmPageTracker />
        <Routes>
          <Route path="/acesso" element={<Acesso />} />
          {/* Full-bleed: fora do AdminLayout; gate próprio (sessão + zona administrativo) */}
          <Route path="/market" element={<Market />} />
          <Route element={<ProtectedShell />}>
            <Route path="sem-permissao" element={<SemPermissao />} />
            <Route
              index
              element={
                <ZoneGate zonasRequired={['pedagogico']}>
                  <HomeEntry />
                </ZoneGate>
              }
            />
            <Route
              path="equipe"
              element={
                <ZoneGate zonasRequired={['administrativo']}>
                  <TeamManagement />
                </ZoneGate>
              }
            />
            <Route
              path="secretaria"
              element={
                <ZoneGate zonasRequired={['operacional']}>
                  <SecretariaOperacional />
                </ZoneGate>
              }
            />
            <Route
              path="desempenho"
              element={
                <ZoneGate zonasRequired={['pedagogico']}>
                  <DesempenhoProfessores />
                </ZoneGate>
              }
            />
            <Route
              path="editor-pedagogico"
              element={
                <ZoneGate zonasRequired={['pedagogico']}>
                  <PedagogicalEditor />
                </ZoneGate>
              }
            />
            <Route path="roteiro-guiado" element={<RoteiroGuiado />} />
            <Route
              path="homologacao"
              element={
                <ZoneGate zonasRequired={['administrativo']}>
                  <SoHomologacao>
                    <HomologacaoAdmin />
                  </SoHomologacao>
                </ZoneGate>
              }
            />
            <Route path="*" element={<SemPermissao />} />
          </Route>
        </Routes>
      </BrowserRouter>
    </AuthProvider>
  )
}
