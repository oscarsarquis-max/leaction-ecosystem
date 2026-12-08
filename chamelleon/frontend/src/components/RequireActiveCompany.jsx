import { Navigate, useLocation } from 'react-router-dom';
import { ROLE_SYSADMIN } from '../config/rbac';
import { useAuth } from '../context/AuthContext';

/** Telas de uma empresa só. Outros papéis já têm tenant na sessão. */
export default function RequireActiveCompany({ children }) {
  const { systemRole, activeTenant, loading } = useAuth();
  const location = useLocation();

  if (loading) {
    return (
      <div className="flex min-h-[40vh] items-center justify-center text-sm text-slate-500">
        Carregando perfil...
      </div>
    );
  }

  if (systemRole === ROLE_SYSADMIN && !activeTenant) {
    const next = `${location.pathname}${location.search || ''}`;
    return (
      <Navigate
        to={`/selecionar-empresa?next=${encodeURIComponent(next)}`}
        replace
      />
    );
  }

  return children;
}
