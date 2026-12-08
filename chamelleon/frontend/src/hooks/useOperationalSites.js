import { useCallback, useEffect, useMemo, useState } from 'react';
import { useAuth } from '../context/AuthContext';
import { listOperationalSites } from '../services/operationalApi';
import { getLabelsFromSites, isConstructionIndustry } from '../utils/industryLabels';

let cachedSites = null;
let cachedTenant = null;
let requestGen = 0;
const listeners = new Set();

function emit(sites) {
  cachedSites = sites;
  listeners.forEach((listener) => listener(sites));
}

function fetchSites() {
  const gen = ++requestGen;
  const tenantAtStart = cachedTenant;
  return listOperationalSites().then((data) => {
    if (gen !== requestGen || cachedTenant !== tenantAtStart) return cachedSites || [];
    const sites = data.sites || [];
    emit(sites);
    return sites;
  });
}

/** Lista de unidades compartilhada pelas telas e pelo menu. Uma busca por sessão, até um reload. */
export function useOperationalSites() {
  const { effectiveTenantId: tenantId } = useAuth();
  const [sites, setSites] = useState(() => (cachedTenant === tenantId ? cachedSites || [] : []));
  const [loading, setLoading] = useState(cachedTenant !== tenantId || cachedSites == null);
  const [error, setError] = useState('');

  useEffect(() => {
    const listener = (next) => {
      setSites(next);
      setLoading(false);
    };
    listeners.add(listener);

    if (!tenantId) {
      cachedTenant = null;
      emit([]);
      return () => listeners.delete(listener);
    }

    if (cachedTenant !== tenantId || cachedSites == null) {
      cachedTenant = tenantId;
      cachedSites = null;
      setSites([]);
      setLoading(true);
      fetchSites().catch((err) => {
        setError(err.message || 'Erro ao carregar unidades operacionais.');
        if (cachedSites == null) emit([]);
      });
    } else {
      setSites(cachedSites);
      setLoading(false);
    }
    return () => listeners.delete(listener);
  }, [tenantId]);

  const reload = useCallback(async () => {
    setError('');
    setLoading(true);
    try {
      return await fetchSites();
    } catch (err) {
      setError(err.message || 'Erro ao carregar unidades operacionais.');
      setLoading(false);
      return cachedSites || [];
    }
  }, []);

  const patchSite = useCallback((site) => {
    if (!site?.id || !Array.isArray(cachedSites)) return;
    emit(cachedSites.map((item) => (item.id === site.id ? { ...item, ...site } : item)));
  }, []);

  const labels = useMemo(() => getLabelsFromSites(sites), [sites]);
  const allConstruction =
    sites.length > 0 && sites.every((site) => isConstructionIndustry(site.industry_type));

  return { sites, loading, error, reload, patchSite, labels, allConstruction };
}
