import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from 'react';
import { ROLE_LABELS, ROLE_SYSADMIN } from '../config/rbac';
import { getAuthMe } from '../services/api';
import { clearSession, getSession, isAuthenticated, saveSession } from '../services/session';

const AuthContext = createContext(null);

function sessionToProfile(session) {
  if (!session) return null;
  return {
    user_id: session.userId,
    user_name: session.userName,
    user_email: session.email,
    system_role: session.systemRole,
    tenant_id: session.tenantId,
    tenant_name: session.tenantName,
    framework_id: session.frameworkId,
    sector: session.sector,
  };
}

function normalizeSessionPatch(current, me) {
  const isSysadmin = (me.system_role || current.systemRole) === ROLE_SYSADMIN;
  if (isSysadmin) {
    const cleaned = {
      ...current,
      systemRole: ROLE_SYSADMIN,
      tenantId: null,
      tenantName: null,
      frameworkId: null,
      sector: null,
    };
    const changed =
      current.systemRole !== ROLE_SYSADMIN ||
      current.tenantId ||
      current.tenantName ||
      current.frameworkId ||
      current.sector;
    return changed ? cleaned : null;
  }

  const nextFrameworkId = me.framework_id ?? null;
  const nextSector = me.sector ?? null;
  const currentFrameworkId = current.frameworkId ?? null;
  const currentSector = current.sector ?? null;
  const nextTenantName = me.tenant_name ?? current.tenantName;

  const changed =
    currentFrameworkId !== nextFrameworkId ||
    currentSector !== nextSector ||
    (nextTenantName && current.tenantName !== nextTenantName);

  if (!changed) return null;

  return {
    ...current,
    frameworkId: nextFrameworkId,
    tenantName: nextTenantName,
    sector: nextSector,
  };
}

function withoutFixedCompany(session) {
  if (!session || session.systemRole !== ROLE_SYSADMIN) return session;
  if (!session.tenantId && !session.tenantName && !session.frameworkId && !session.sector) {
    return session;
  }
  const next = {
    ...session,
    tenantId: null,
    tenantName: null,
    frameworkId: null,
    sector: null,
  };
  saveSession(next);
  return next;
}

export function AuthProvider({ children }) {
  const [session, setSession] = useState(() => withoutFixedCompany(getSession()));
  const [profile, setProfile] = useState(() => sessionToProfile(withoutFixedCompany(getSession())));
  const [loading, setLoading] = useState(true);
  const hasHydratedRef = useRef(false);

  const refreshProfile = useCallback(async (options = {}) => {
    const background = Boolean(options.background);
    const current = getSession();
    if (!current?.userId) {
      setProfile(null);
      setLoading(false);
      hasHydratedRef.current = true;
      return;
    }

    if (!background && !hasHydratedRef.current) {
      setLoading(true);
    }

    try {
      const me = await getAuthMe();
      setProfile(me);

      const updated = normalizeSessionPatch(current, me);
      if (updated) {
        saveSession(updated);
        setSession(updated);
      }
    } catch {
      setProfile(sessionToProfile(current));
    } finally {
      setLoading(false);
      hasHydratedRef.current = true;
    }
  }, []);

  useEffect(() => {
    refreshProfile();
  }, [refreshProfile]);

  const loginWithResponse = useCallback(
    (data) => {
      const isSysadmin = data.system_role === ROLE_SYSADMIN;
      const next = {
        userId: data.user_id,
        tenantId: isSysadmin ? null : data.tenant_id,
        systemRole: data.system_role,
        userName: data.user_name,
        email: data.email,
        tenantName: isSysadmin ? null : data.tenant_name,
        frameworkId: isSysadmin ? null : data.framework_id,
        sector: isSysadmin ? null : (data.sector ?? null),
        activeTenantId: isSysadmin ? null : undefined,
        activeTenantName: isSysadmin ? null : undefined,
        activeTenantIndustry: isSysadmin ? null : undefined,
        authType: data.auth_type,
        token: data.token || null,
      };
      saveSession(next);
      setSession(next);
      setProfile(sessionToProfile(next));
      hasHydratedRef.current = false;
      void refreshProfile({ background: true });
      return next;
    },
    [refreshProfile],
  );

  const logout = useCallback(() => {
    clearSession();
    setSession(null);
    setProfile(null);
    hasHydratedRef.current = false;
    setLoading(false);
  }, []);

  const selectCompany = useCallback(({ id, name, industry }) => {
    const current = getSession();
    if (!current) return null;
    const next = {
      ...current,
      activeTenantId: id,
      activeTenantName: name,
      activeTenantIndustry: industry || null,
    };
    saveSession(next);
    setSession(next);
    return next;
  }, []);

  const clearCompany = useCallback(() => {
    const current = getSession();
    if (!current) return null;
    const next = {
      ...current,
      activeTenantId: null,
      activeTenantName: null,
      activeTenantIndustry: null,
    };
    saveSession(next);
    setSession(next);
    return next;
  }, []);

  const value = useMemo(() => {
    const role = profile?.system_role || session?.systemRole;
    const isSysadmin = role === ROLE_SYSADMIN;
    const tenantId = isSysadmin ? null : (profile?.tenant_id || session?.tenantId || null);
    const tenantName = isSysadmin ? null : (profile?.tenant_name || session?.tenantName || null);
    const activeTenant = session?.activeTenantId
      ? {
          id: session.activeTenantId,
          name: session.activeTenantName,
          industry: session.activeTenantIndustry || null,
        }
      : null;
    return {
      session,
      isAuthenticated: isAuthenticated(),
      userId: profile?.user_id || session?.userId,
      userName: profile?.user_name || session?.userName,
      userEmail: profile?.user_email || session?.email,
      systemRole: role,
      roleLabel: ROLE_LABELS[role] || role,
      tenantId,
      tenantName,
      effectiveTenantId: activeTenant?.id || tenantId || null,
      activeTenant,
      frameworkId: isSysadmin ? null : (profile?.framework_id || session?.frameworkId),
      sector: isSysadmin ? null : (profile?.sector || session?.sector),
      gemba: isSysadmin ? null : (profile?.gemba || null),
      journey: isSysadmin ? null : (profile?.journey || null),
      loading,
      loginWithResponse,
      logout,
      selectCompany,
      clearCompany,
      refreshProfile,
      isAdmin: isSysadmin,
      isLead: role === 'led',
      isConsultor: role === 'consultor',
      isExecutor: role === 'executor',
    };
  }, [session, profile, loading, loginWithResponse, logout, selectCompany, clearCompany, refreshProfile]);

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth deve ser usado dentro de AuthProvider');
  return ctx;
}
