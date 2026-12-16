import { useEffect } from 'react';
import { Navigate, useLocation } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';

export default function RequireAuth({ children }) {
  const { isAuthenticated, loading } = useAuth();
  const location = useLocation();
  const publicHome = location.pathname === '/';

  useEffect(() => {
    if (loading || isAuthenticated || !publicHome) return;
    window.location.replace('/inicio/');
  }, [loading, isAuthenticated, publicHome]);

  if (loading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-slate-50 text-sm text-slate-500">
        Carregando sessão...
      </div>
    );
  }

  if (!isAuthenticated) {
    if (publicHome) {
      return (
        <div className="flex min-h-screen items-center justify-center bg-slate-50 text-sm text-slate-500">
          Abrindo a página inicial...
        </div>
      );
    }
    return <Navigate to="/acesso" replace state={{ from: location.pathname }} />;
  }

  return children;
}
