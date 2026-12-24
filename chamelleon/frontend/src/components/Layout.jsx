import { useEffect, useState } from 'react';
import { NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom';
import {
  filterNavItems,
  NAV_ITEMS,
  ROLE_LED,
  ROLE_CONSULTOR,
  ROLE_SYSADMIN,
  SYSADMIN_NAV_GROUPS,
} from '../config/rbac';
import DexterLauncher from './DexterLauncher';
import { GearIcon } from './icons/GearIcon';
import { useAuth } from '../context/AuthContext';
import { apiRequest } from '../services/api';
import { useOperationalSites } from '../hooks/useOperationalSites';
import { operationalSectionTitles } from '../utils/industryLabels';
import { buildLeadNavGroups, leadHeaderPath, resolveJourneyFlags, usesEducationNav } from '../utils/journeyState';

const NAV_ICON = {
  painel: 'M4 10.5 12 4l8 6.5V20a1 1 0 0 1-1 1h-5v-6H10v6H5a1 1 0 0 1-1-1z',
  desafios: 'M5 6h14M5 12h14M5 18h8',
  diagnostico: 'M9 4h6M8 8h8M7 12h10M9 16h6M12 4v16',
  estrategia: 'M12 3.5 14 9h5.5L15 12.8l1.6 5.7L12 15.6 7.4 18.5 9 12.8 4.5 9H10z',
  roadmap: 'M5 7h9M5 12h14M5 17h7',
  gemba: 'M12 3 4 7v10l8 4 8-4V7z',
  organizacao: 'M8 21V9h8v12M4 21h16M12 9V4',
};

function NavGlyph({ name }) {
  return (
    <svg viewBox="0 0 24 24" className="h-4 w-4 shrink-0" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d={NAV_ICON[name] || NAV_ICON.painel} />
    </svg>
  );
}

function applyOperationalLabels(items, { ready, labels, allConstruction }) {
  if (!ready) return items;
  const titles = operationalSectionTitles(labels, { construction: allConstruction });
  return items.map((item) => {
    if (!item.children?.length) return item;
    return {
      ...item,
      children: item.children.map((child) =>
        titles[child.to] ? { ...child, label: titles[child.to] } : child,
      ),
    };
  });
}

function NavItemLink({ item, classNameBuilder }) {
  return (
    <NavLink to={item.to} end={item.end} className={classNameBuilder}>
      <span className="flex items-center gap-2">
        {item.icon === 'gear' && <GearIcon className="h-4 w-4 shrink-0" />}
        {item.label}
      </span>
    </NavLink>
  );
}

function applyLabelsToGroups(groups, options) {
  return (groups || []).map((group) => ({
    ...group,
    items: applyOperationalLabels(group.items, options),
  }));
}

function flattenNav(items) {
  return (items || []).flatMap((item) => {
    if (item.children?.length) {
      return item.children.map((child) => ({ ...child, group: item.label }));
    }
    return [{ ...item, group: item.group || '' }];
  });
}

function resolveHeader(pathname, entries, activeTenant) {
  if (pathname.startsWith('/selecionar-empresa')) {
    return { kicker: 'Sysadmin', title: 'Escolha a empresa' };
  }
  if (pathname.startsWith('/kaizen/quadro')) {
    const name = activeTenant?.name;
    return { kicker: 'Portfólio', title: name ? `Kaizen · ${name}` : 'Kaizen' };
  }
  if (pathname.startsWith('/settings/organization/empresa')) {
    const name = activeTenant?.name;
    return {
      kicker: 'Portfólio',
      title: name ? `Cadastro Organizacional · ${name}` : 'Cadastro Organizacional',
    };
  }
  const ranked = [...entries].sort((a, b) => (b.to || '').length - (a.to || '').length);
  const match = ranked.find((item) => {
    if (!item.to) return false;
    if (item.end) return pathname === item.to;
    return pathname === item.to || pathname.startsWith(`${item.to}/`);
  });
  if (!match) return { kicker: 'Chamelleon', title: 'Painel' };
  return { kicker: match.group || 'Chamelleon', title: match.label };
}

function SidebarNav({ items, groups, accordion = false }) {
  const location = useLocation();
  const activeParent = (items || []).find((item) =>
    (item.children || []).some(
      (child) => location.pathname === child.to || location.pathname.startsWith(`${child.to}/`),
    ),
  );
  const [openGroups, setOpenGroups] = useState({});
  const [openLabel, setOpenLabel] = useState(null);

  useEffect(() => {
    if (accordion) setOpenLabel(activeParent?.label || null);
  }, [accordion, location.pathname, activeParent?.label]);

  function toggleGroup(label) {
    setOpenGroups((prev) => ({ ...prev, [label]: !prev[label] }));
  }

  const topItemClass = ({ isActive }) =>
    [
      'block rounded-lg px-3 py-2.5 text-sm font-bold transition-colors text-chameleon-dark',
      isActive ? 'bg-chameleon/10' : 'hover:bg-chameleon/5',
    ].join(' ');

  const childItemClass = ({ isActive }) =>
    [
      'block rounded-lg px-3 py-2 text-sm font-medium transition-colors text-slate-900',
      isActive ? 'bg-slate-100' : 'hover:bg-slate-50',
    ].join(' ');

  const sections = groups
    ? groups
    : [{ label: null, items }];

  return (
    <nav className="flex-1 space-y-1 overflow-y-auto px-3 py-4">
      {sections.map((section) => (
        <div key={section.label || 'menu'} className="space-y-1">
          {section.label && (
            <p className="px-3 pb-1 pt-4 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
              {section.label}
            </p>
          )}
          {section.items.map((item) => {
        if (item.children?.length) {
          const childActive = item.children.some((child) =>
            location.pathname.startsWith(child.to),
          );
          const isOpen = accordion ? openLabel === item.label : Boolean(openGroups[item.label]);
          return (
            <div key={item.label} className="space-y-0.5">
              <button
                type="button"
                onClick={() =>
                  accordion
                    ? setOpenLabel((current) => (current === item.label ? null : item.label))
                    : toggleGroup(item.label)
                }
                className={[
                  'flex w-full items-center justify-between rounded-lg px-3 py-2.5 text-left text-sm font-bold text-chameleon-dark transition-colors',
                  childActive ? 'bg-chameleon/10' : 'hover:bg-chameleon/5',
                ].join(' ')}
              >
                <span className="flex items-center gap-2">
                  {item.icon && <NavGlyph name={item.icon} />}
                  {item.label}
                </span>
                <span className="text-xs font-bold text-chameleon-dark/60">
                  {isOpen ? '▾' : '▸'}
                </span>
              </button>
              {isOpen && (
                <div className="ml-4 space-y-0.5 border-l border-chameleon/20 pl-3">
                  {item.children.map((child) => (
                    <NavItemLink
                      key={child.to}
                      item={child}
                      classNameBuilder={childItemClass}
                    />
                  ))}
                </div>
              )}
            </div>
          );
        }

        return (
          <NavLink
            key={`${item.to}::${item.label}`}
            to={item.to}
            end={item.end}
            className={topItemClass}
          >
            <span className="flex items-center gap-2">
              {item.icon && <NavGlyph name={item.icon} />}
              {item.icon === 'gear' && <GearIcon className="h-4 w-4 shrink-0" />}
              {item.label}
              {item.badge ? (
                <span className="ml-auto rounded-full bg-[#15803d] px-1.5 text-[10px] font-bold text-white">{item.badge}</span>
              ) : null}
            </span>
          </NavLink>
        );
          })}
        </div>
      ))}
    </nav>
  );
}

function MobileNav({ items }) {
  const flat = items.flatMap((item) =>
    item.children?.length
      ? item.children.map((child) => ({
          ...child,
          label: `${item.label}: ${child.label}`,
        }))
      : [item],
  );

  return (
    <nav
      className="sticky top-[52px] z-10 flex gap-1 overflow-x-auto border-b border-slate-200 bg-white px-2 py-2 lg:hidden"
      aria-label="Navegação principal"
    >
      {flat.map((item) => (
        <NavLink
          key={`${item.to}::${item.label}`}
          to={item.to}
          end={item.end}
          className={({ isActive }) =>
            [
              'shrink-0 rounded-lg px-3 py-2 text-xs font-semibold touch-manipulation',
              isActive
                ? 'bg-chameleon/15 text-chameleon-dark'
                : 'text-slate-600 active:bg-slate-100',
            ].join(' ')
          }
        >
          <span className="flex items-center gap-1.5">
            {item.icon === 'gear' && <GearIcon className="h-3.5 w-3.5 shrink-0" />}
            {item.label}
          </span>
        </NavLink>
      ))}
    </nav>
  );
}

export default function Layout() {
  const navigate = useNavigate();
  const location = useLocation();
  const {
    userName,
    roleLabel,
    tenantName,
    sector,
    frameworkId,
    gemba,
    systemRole,
    journey,
    logout,
    activeTenant,
    clearCompany,
  } = useAuth();
  const journeyFlags = resolveJourneyFlags(journey);
  const { sites, loading: sitesLoading, labels: siteLabels, allConstruction } = useOperationalSites();
  const labelOptions = {
    ready: !sitesLoading && sites.length > 0,
    labels: siteLabels,
    allConstruction,
  };

  const isSysadmin = systemRole === ROLE_SYSADMIN;
  const isClientUser = systemRole === ROLE_LED || systemRole === ROLE_CONSULTOR;
  const gembaProfile = gemba
    || (sitesLoading ? null : sites.find((site) => site.gemba)?.gemba)
    || null;
  const gembaView = gembaProfile?.planning_view;
  const educationNav = gembaView
    ? gembaView === 'semana_escola'
    : usesEducationNav(frameworkId, isSysadmin ? activeTenant?.industry : sector);
  const navGroups = isSysadmin ? applyLabelsToGroups(SYSADMIN_NAV_GROUPS, labelOptions) : null;
  const [pendingSuggestions, setPendingSuggestions] = useState(0);
  useEffect(() => {
    if (!isClientUser) return undefined;
    let alive = true;
    apiRequest('/td/desafios/badge')
      .then((data) => {
        if (alive) setPendingSuggestions(Number(data.count) || 0);
      })
      .catch(() => {
        if (alive) setPendingSuggestions(0);
      });
    return () => {
      alive = false;
    };
  }, [isClientUser, location.pathname]);
  const rawLead = isClientUser || !systemRole
    ? buildLeadNavGroups(journey, systemRole || ROLE_LED, {
        education: educationNav,
        gemba: sitesLoading ? null : gembaProfile,
      })
    : null;
  const leadItems = rawLead?.map((item) => (
    (item.to === '/trajetoria' || item.children?.some((child) => child.to === '/trajetoria')) && pendingSuggestions > 0
      ? { ...item, badge: pendingSuggestions }
      : item
  )) || null;
  const visibleNav = isSysadmin
    ? navGroups.flatMap((group) => group.items)
    : leadItems
      ? leadItems
      : filterNavItems(NAV_ITEMS, systemRole);
  const navItems = isSysadmin
    ? visibleNav
    : leadItems
      ? visibleNav
      : applyOperationalLabels(visibleNav, labelOptions);
  const showCockpit =
    isClientUser && location.pathname === '/' && journeyFlags.isAvaliacaoOk;
  const headerEntries = isSysadmin
    ? navGroups.flatMap((section) =>
        flattenNav(section.items).map((item) => ({
          ...item,
          group: item.group || section.label,
        })),
      )
    : [];
  const resolvedHeader = isSysadmin
    ? resolveHeader(location.pathname, headerEntries, activeTenant)
    : null;

  const onCompanies = location.pathname.startsWith('/empresas');
  const headerTitle = resolvedHeader
    ? resolvedHeader.title
    : onCompanies
      ? 'Empresas'
      : isClientUser
        ? leadHeaderPath(location.pathname, leadItems, tenantName || activeTenant?.name)
        : 'Painel de Maturidade';
  const headerKicker = resolvedHeader
    ? resolvedHeader.kicker
    : onCompanies
      ? 'Visão consolidada'
      : isClientUser
        ? ''
        : 'Visão executiva';
  const sectorSeal = isSysadmin ? activeTenant?.industry : sector;

  function handleLogout() {
    logout();
    navigate('/acesso', { replace: true });
  }

  function handleSwitchCompany() {
    clearCompany();
    const next = `${location.pathname}${location.search || ''}`;
    navigate(`/selecionar-empresa?next=${encodeURIComponent(next)}`);
  }

  return (
    <div className="flex min-h-screen bg-slate-50">
      <aside className="fixed inset-y-0 left-0 z-20 hidden h-screen w-64 flex-col overflow-hidden border-r border-slate-200 bg-white lg:flex">
        <div className="border-b border-slate-100 px-4 py-4">
          <div className="flex flex-col items-center">
            <img
              src="/images/camelleonlogo.png"
              alt="Chamelleon"
              className="block h-auto w-[150px]"
            />
            {sectorSeal && (
              <span className="mt-[6px] rounded-full bg-emerald-100 px-2.5 py-0.5 font-display text-[10px] font-semibold uppercase tracking-[0.18em] text-emerald-800">
                {sectorSeal}
              </span>
            )}
          </div>
        </div>

        <SidebarNav items={isSysadmin ? navItems : leadItems || navItems} groups={navGroups} accordion={!isSysadmin} />
        {systemRole === ROLE_LED && (
          <div className="mx-3 mb-4 mt-auto rounded-2xl border border-emerald-200 bg-emerald-50 px-3 py-3">
            <p className="text-xs leading-relaxed text-slate-600">
              Estratégico e Tático atuando na sua escola. DeXter disponível no canto da tela.
            </p>
          </div>
        )}
      </aside>

      <div className="flex min-h-screen w-full flex-1 flex-col lg:ml-64">
        <header className="sticky top-0 z-10 border-b border-slate-200 bg-white/95 backdrop-blur">
          <div className="flex items-center justify-between gap-3 px-4 py-3 sm:px-8 sm:py-4">
            <div className="min-w-0">
              {headerKicker ? (
                <p className="text-xs font-medium uppercase tracking-wider text-chameleon">
                  {headerKicker}
                </p>
              ) : null}
              <h1 className="truncate font-display text-base font-semibold tracking-tight text-slate-800 sm:text-lg">
                {headerTitle}
              </h1>
            </div>

            <div className="flex shrink-0 items-center gap-2 sm:gap-3">
              {isSysadmin && activeTenant && (
                <div className="flex items-center gap-2 rounded-full bg-emerald-50 px-3 py-1.5 text-sm text-emerald-900">
                  <span aria-hidden="true" className="text-emerald-600">●</span>
                  <span>
                    Visualizando <strong>{activeTenant.name}</strong>
                  </span>
                  <button
                    type="button"
                    onClick={handleSwitchCompany}
                    className="font-semibold text-emerald-800 underline"
                  >
                    Trocar empresa
                  </button>
                </div>
              )}
              <div className="hidden text-right sm:block">
                <p className="text-xs font-medium uppercase tracking-wider text-slate-400">
                  Sessão ativa
                </p>
                {isSysadmin ? (
                  <>
                    <p className="text-sm font-medium text-slate-800">{userName}</p>
                    <p className="text-xs text-slate-500">Administrador do sistema</p>
                  </>
                ) : (
                  <>
                    <p className="text-sm font-medium text-slate-800">
                      {tenantName || userName}
                    </p>
                    <p className="text-xs text-slate-500">
                      {tenantName ? `${userName} · ${roleLabel}` : roleLabel}
                    </p>
                  </>
                )}
              </div>
              <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-chameleon text-sm font-bold text-white">
                {userName
                  .split(' ')
                  .map((n) => n[0])
                  .join('')
                  .slice(0, 2)}
              </div>
              <button
                type="button"
                onClick={handleLogout}
                title="Sair"
                aria-label="Sair da sessão"
                className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg border border-slate-200 text-slate-600 transition hover:border-red-200 hover:bg-red-50 hover:text-red-600"
              >
                <svg
                  className="h-5 w-5"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="2"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  aria-hidden="true"
                >
                  <path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4" />
                  <polyline points="16 17 21 12 16 7" />
                  <line x1="21" y1="12" x2="9" y2="12" />
                </svg>
              </button>
            </div>
          </div>
        </header>

        <MobileNav items={navItems} />

        <main className={showCockpit ? 'flex-1 bg-[#f6f7f5]' : 'flex-1 bg-slate-50 p-4 sm:p-6 lg:p-8'}>
          <Outlet />
        </main>
      </div>
      <DexterLauncher />
    </div>
  );
}
