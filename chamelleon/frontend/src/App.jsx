import { Navigate, Route, Routes } from 'react-router-dom';
import Layout from './components/Layout';
import ProtectedRoute from './components/ProtectedRoute';
import RequireActiveCompany from './components/RequireActiveCompany';
import RequireAuth from './components/RequireAuth';
import { ROUTE_PERMISSIONS, ROLE_CONSULTOR, ROLE_LED, ROLE_SYSADMIN } from './config/rbac';
import { useAuth } from './context/AuthContext';
import { resolveJourneyFlags } from './utils/journeyState';
import Acesso from './pages/Acesso';
import Assessment from './pages/Assessment';
import AvaliacaoDetail from './pages/AvaliacaoDetail';
import Avaliacoes from './pages/Avaliacoes';
import Cadastro from './pages/Cadastro';
import Cockpit from './pages/Cockpit';
import Dashboard from './pages/Dashboard';
import DiagnosticReport from './pages/DiagnosticReport';
import MeusDados from './pages/MeusDados';
import KaizenBoard from './components/KaizenBoard';
import FrameworkBuilder from './pages/FrameworkBuilder';
import Questoes from './pages/Questoes';
import Usuarios from './pages/Usuarios';
import OrganizationSettings from './pages/OrganizationSettings';
import OrganizationPortfolio from './pages/OrganizationPortfolio';
import OperationalSitesManager from './pages/OperationalSitesManager';
import OperationalPlanning from './pages/OperationalPlanning';
import OperationalReports from './pages/OperationalReports';
import TdPlanManager from './pages/TdPlanManager';
import TdKanban from './pages/TdKanban';
import ProfessionalsManager from './pages/ProfessionalsManager';
import OkrDashboard from './pages/OkrDashboard';
import SysadminOverview from './pages/SysadminOverview';
import SelecionarEmpresa from './pages/SelecionarEmpresa';
import KaizenPortfolio from './pages/KaizenPortfolio';
import SysadminAgents from './pages/SysadminAgents';
import SectorBenchmark from './pages/SectorBenchmark';

function KaizenRoute() {
  const { systemRole, loading } = useAuth();
  if (loading) {
    return (
      <div className="flex min-h-[40vh] items-center justify-center text-sm text-slate-500">
        Carregando perfil...
      </div>
    );
  }
  if (systemRole === ROLE_SYSADMIN) return <KaizenPortfolio />;
  return <KaizenBoard />;
}

function KaizenQuadroRoute() {
  const { systemRole, loading } = useAuth();
  if (loading) {
    return (
      <div className="flex min-h-[40vh] items-center justify-center text-sm text-slate-500">
        Carregando perfil...
      </div>
    );
  }
  if (systemRole !== ROLE_SYSADMIN) return <Navigate to="/kaizen" replace />;
  return (
    <RequireActiveCompany>
      <KaizenBoard />
    </RequireActiveCompany>
  );
}

function OrganizationRoute() {
  const { systemRole, loading } = useAuth();
  if (loading) {
    return (
      <div className="flex min-h-[40vh] items-center justify-center text-sm text-slate-500">
        Carregando perfil...
      </div>
    );
  }
  if (systemRole === ROLE_SYSADMIN) return <OrganizationPortfolio />;
  return <OrganizationSettings />;
}

function OrganizationEmpresaRoute() {
  const { systemRole, loading } = useAuth();
  if (loading) {
    return (
      <div className="flex min-h-[40vh] items-center justify-center text-sm text-slate-500">
        Carregando perfil...
      </div>
    );
  }
  if (systemRole !== ROLE_SYSADMIN) return <Navigate to="/settings/organization" replace />;
  return (
    <RequireActiveCompany>
      <OrganizationSettings />
    </RequireActiveCompany>
  );
}

function HomeRoute() {
  const { systemRole, loading, journey } = useAuth();
  if (loading) {
    return (
      <div className="flex min-h-[40vh] items-center justify-center text-sm text-slate-500">
        Carregando perfil...
      </div>
    );
  }
  if (systemRole === ROLE_SYSADMIN) {
    return <Navigate to="/empresas" replace />;
  }
  const flags = resolveJourneyFlags(journey);
  const home =
    (systemRole === ROLE_LED || systemRole === ROLE_CONSULTOR) && flags.isAvaliacaoOk ? (
      <Cockpit />
    ) : (
      <Dashboard />
    );
  return <ProtectedRoute roles={ROUTE_PERMISSIONS['/']}>{home}</ProtectedRoute>;
}

export default function App() {
  return (
    <Routes>
      <Route path="/acesso" element={<Acesso />} />
      <Route path="/acesso/:accessCode" element={<Acesso />} />
      <Route path="/cadastro" element={<Cadastro />} />

      <Route path="/portal" element={<Navigate to="/" replace />} />
      <Route path="/plano-geral" element={<Navigate to="/" replace />} />
      <Route path="/kanban" element={<Navigate to="/" replace />} />

      <Route
        element={
          <RequireAuth>
            <Layout />
          </RequireAuth>
        }
      >
        <Route index element={<HomeRoute />} />
        <Route
          path="my-assessment"
          element={
            <ProtectedRoute roles={ROUTE_PERMISSIONS['/my-assessment']}>
              <Assessment />
            </ProtectedRoute>
          }
        />
        <Route path="diagnostico" element={<Navigate to="/my-assessment" replace />} />
        <Route
          path="meus-dados"
          element={
            <ProtectedRoute roles={ROUTE_PERMISSIONS['/meus-dados']}>
              <MeusDados />
            </ProtectedRoute>
          }
        />
        <Route
          path="kaizen"
          element={
            <ProtectedRoute roles={ROUTE_PERMISSIONS['/kaizen']}>
              <KaizenRoute />
            </ProtectedRoute>
          }
        />
        <Route
          path="kaizen/quadro"
          element={
            <ProtectedRoute roles={ROUTE_PERMISSIONS['/kaizen']}>
              <KaizenQuadroRoute />
            </ProtectedRoute>
          }
        />
        <Route
          path="relatorio/:submissionId"
          element={
            <ProtectedRoute roles={ROUTE_PERMISSIONS['/']}>
              <DiagnosticReport />
            </ProtectedRoute>
          }
        />
        <Route
          path="avaliacoes"
          element={
            <ProtectedRoute roles={ROUTE_PERMISSIONS['/avaliacoes']}>
              {/* TEMPORÁRIO: remover no Prompt 43 */}
              <RequireActiveCompany>
                <Avaliacoes />
              </RequireActiveCompany>
            </ProtectedRoute>
          }
        />
        <Route
          path="avaliacoes/:id"
          element={
            <ProtectedRoute roles={ROUTE_PERMISSIONS['/avaliacoes']}>
              {/* TEMPORÁRIO: remover no Prompt 43 */}
              <RequireActiveCompany>
                <AvaliacaoDetail />
              </RequireActiveCompany>
            </ProtectedRoute>
          }
        />
        <Route
          path="settings/organization"
          element={
            <ProtectedRoute roles={ROUTE_PERMISSIONS['/settings/organization']}>
              <OrganizationRoute />
            </ProtectedRoute>
          }
        />
        <Route
          path="settings/organization/empresa"
          element={
            <ProtectedRoute roles={ROUTE_PERMISSIONS['/settings/organization']}>
              <OrganizationEmpresaRoute />
            </ProtectedRoute>
          }
        />
        <Route
          path="operational/sites"
          element={
            <ProtectedRoute roles={ROUTE_PERMISSIONS['/operational/sites']}>
              <RequireActiveCompany>
                <OperationalSitesManager />
              </RequireActiveCompany>
            </ProtectedRoute>
          }
        />
        <Route
          path="operational/planning"
          element={
            <ProtectedRoute roles={ROUTE_PERMISSIONS['/operational/planning']}>
              <RequireActiveCompany>
                <OperationalPlanning />
              </RequireActiveCompany>
            </ProtectedRoute>
          }
        />
        <Route
          path="operational/reports"
          element={
            <ProtectedRoute roles={ROUTE_PERMISSIONS['/operational/reports']}>
              <RequireActiveCompany>
                <OperationalReports />
              </RequireActiveCompany>
            </ProtectedRoute>
          }
        />
        <Route
          path="professionals-manager"
          element={
            <ProtectedRoute roles={ROUTE_PERMISSIONS['/professionals-manager']}>
              <RequireActiveCompany>
                <ProfessionalsManager />
              </RequireActiveCompany>
            </ProtectedRoute>
          }
        />
        <Route
          path="strategic-planning"
          element={
            <ProtectedRoute roles={ROUTE_PERMISSIONS['/strategic-planning']}>
              <RequireActiveCompany>
                <OkrDashboard />
              </RequireActiveCompany>
            </ProtectedRoute>
          }
        />
        <Route
          path="td/plan"
          element={
            <ProtectedRoute roles={ROUTE_PERMISSIONS['/td/plan']}>
              <RequireActiveCompany>
                <TdPlanManager />
              </RequireActiveCompany>
            </ProtectedRoute>
          }
        />
        <Route
          path="td/kanban"
          element={
            <ProtectedRoute roles={ROUTE_PERMISSIONS['/td/kanban']}>
              <RequireActiveCompany>
                <TdKanban />
              </RequireActiveCompany>
            </ProtectedRoute>
          }
        />
        {/* Compatibilidade: rotas antigas redirecionam para a Área Operacional */}
        <Route path="operational-planning" element={<Navigate to="/operational/planning" replace />} />
        <Route path="operational-reports" element={<Navigate to="/operational/reports" replace />} />
        <Route
          path="selecionar-empresa"
          element={
            <ProtectedRoute roles={ROUTE_PERMISSIONS['/selecionar-empresa']}>
              <SelecionarEmpresa />
            </ProtectedRoute>
          }
        />
        <Route
          path="empresas"
          element={
            <ProtectedRoute roles={ROUTE_PERMISSIONS['/empresas']}>
              <SysadminOverview />
            </ProtectedRoute>
          }
        />
        <Route
          path="usuarios"
          element={
            <ProtectedRoute roles={ROUTE_PERMISSIONS['/usuarios']}>
              <Usuarios />
            </ProtectedRoute>
          }
        />
        <Route
          path="questoes"
          element={
            <ProtectedRoute roles={ROUTE_PERMISSIONS['/questoes']}>
              <Questoes />
            </ProtectedRoute>
          }
        />
        <Route
          path="builder"
          element={
            <ProtectedRoute roles={ROUTE_PERMISSIONS['/builder']}>
              <FrameworkBuilder />
            </ProtectedRoute>
          }
        />
        <Route
          path="referencia"
          element={
            <ProtectedRoute roles={ROUTE_PERMISSIONS['/referencia']}>
              <SectorBenchmark />
            </ProtectedRoute>
          }
        />
        <Route
          path="agentes"
          element={
            <ProtectedRoute roles={ROUTE_PERMISSIONS['/agentes']}>
              <SysadminAgents />
            </ProtectedRoute>
          }
        />
        <Route path="assessment" element={<Navigate to="/my-assessment" replace />} />
        <Route path="frameworks" element={<Navigate to="/builder" replace />} />
      </Route>

      <Route path="*" element={<Navigate to="/acesso" replace />} />
    </Routes>
  );
}
