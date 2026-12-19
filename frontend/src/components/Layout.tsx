import React, { useEffect, useRef, useState } from 'react';
import { NavLink, useLocation, useNavigate, Link } from 'react-router-dom';
import {
  LayoutDashboard,
  ArrowLeftRight,
  Users,
  Network,
  Briefcase,
  BarChart3,
  FlaskConical,
  FileDown,
  Database,
  Menu,
  X,
  Search,
  Bell,
  Info,
  ShieldAlert,
} from 'lucide-react';
import { Logo } from './Logo';
import { ExplainAlertModal } from './ExplainAlertModal';
import { api } from '../services/api';
import type { AlertItem } from '../types';

const PRIMARY_NAV = [
  { to: '/', label: 'Overview', icon: LayoutDashboard },
  { to: '/transactions', label: 'Transactions', icon: ArrowLeftRight },
  { to: '/accounts', label: 'Accounts', icon: Users },
  { to: '/network', label: 'Network Analysis', icon: Network },
  { to: '/investigations', label: 'Investigations', icon: Briefcase },
  { to: '/analytics', label: 'Analytics', icon: BarChart3 },
];

const UTILITY_NAV = [
  { to: '/scenarios', label: 'Scenario Lab', icon: FlaskConical },
  { to: '/reports', label: 'Reports', icon: FileDown },
  { to: '/data', label: 'Data Management', icon: Database },
];

const PAGE_TITLES: Record<string, string> = {
  '/': 'Overview',
  '/transactions': 'Transactions',
  '/accounts': 'Accounts & Behaviour Timeline',
  '/suspicious': 'Suspicious Accounts',
  '/network': 'Network Analysis & Money Flow Tracer',
  '/detection': 'Risk Engine & Alerts',
  '/investigations': 'Investigations',
  '/analytics': 'Analytics & Bank Comparison',
  '/scenarios': 'Scenario Lab',
  '/reports': 'Reports & Export',
  '/data': 'Data Management',
};

export const Layout: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [searchQuery, setSearchQuery] = useState('');
  const [apiStatus, setApiStatus] = useState<'checking' | 'online' | 'offline'>('checking');
  const [counts, setCounts] = useState<Record<string, number> | null>(null);
  const [alerts, setAlerts] = useState<AlertItem[]>([]);
  const [bellOpen, setBellOpen] = useState(false);
  const [explainAlertId, setExplainAlertId] = useState<string | null>(null);
  const bellRef = useRef<HTMLDivElement | null>(null);
  const location = useLocation();
  const navigate = useNavigate();

  const basePath = location.pathname.startsWith('/accounts/') ? '/accounts' : location.pathname;
  const pageTitle = PAGE_TITLES[basePath] || 'Overview';

  useEffect(() => {
    let active = true;
    api
      .health()
      .then((res) => {
        if (active) {
          setApiStatus('online');
          setCounts(res.counts);
        }
      })
      .catch(() => {
        if (active) setApiStatus('offline');
      });
    api
      .getAlerts('open')
      .then((res) => {
        if (active) setAlerts(res.items.slice(0, 6));
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, [location.pathname]);

  useEffect(() => {
    const handler = (e: MouseEvent) => {
      if (bellRef.current && !bellRef.current.contains(e.target as Node)) {
        setBellOpen(false);
      }
    };
    document.addEventListener('mousedown', handler);
    return () => document.removeEventListener('mousedown', handler);
  }, []);

  const handleGlobalSearch = (e: React.FormEvent) => {
    e.preventDefault();
    const q = searchQuery.trim();
    if (!q) return;
    if (/^(ACC|MER|BUS|IBM)-/i.test(q)) {
      navigate(`/accounts/${q.toUpperCase()}`);
    } else if (/^TXN-/i.test(q)) {
      navigate(`/transactions`);
    } else {
      navigate(`/accounts`);
    }
    setSearchQuery('');
  };

  return (
    <div className="flex h-screen overflow-hidden bg-slate-50 text-slate-900">
      {sidebarOpen && (
        <div
          className="fixed inset-0 z-30 bg-slate-900/35 lg:hidden"
          onClick={() => setSidebarOpen(false)}
        />
      )}

      {/* Clean White Sidebar */}
      <aside
        className={`fixed inset-y-0 left-0 z-40 flex w-60 shrink-0 flex-col border-r border-slate-200 bg-white transition-transform duration-200 lg:static lg:translate-x-0 ${
          sidebarOpen ? 'translate-x-0' : '-translate-x-full'
        }`}
      >
        <div className="flex h-14 items-center justify-between border-b border-slate-200 px-4">
          <Link to="/" onClick={() => setSidebarOpen(false)}>
            <Logo />
          </Link>
          <button
            className="rounded p-1 text-slate-500 hover:bg-slate-100 lg:hidden"
            onClick={() => setSidebarOpen(false)}
            aria-label="Close sidebar"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <nav className="flex-1 overflow-y-auto px-3 py-4 space-y-5">
          <div className="space-y-0.5">
            {PRIMARY_NAV.map(({ to, label, icon: Icon }) => (
              <NavLink
                key={to}
                to={to}
                end={to === '/'}
                onClick={() => setSidebarOpen(false)}
                className={({ isActive }) =>
                  `flex items-center gap-2.5 rounded-md px-3 py-2 text-[13px] font-medium transition ${
                    isActive
                      ? 'bg-blue-50 text-blue-700'
                      : 'text-slate-600 hover:bg-slate-50 hover:text-slate-900'
                  }`
                }
              >
                {({ isActive }) => (
                  <>
                    <Icon className={`h-4 w-4 ${isActive ? 'text-blue-600' : 'text-slate-400'}`} />
                    {label}
                  </>
                )}
              </NavLink>
            ))}
          </div>

          <div className="border-t border-slate-100 pt-3">
            <p className="mb-1.5 px-3 text-[10px] font-semibold uppercase tracking-wider text-slate-400">
              Tools
            </p>
            <div className="space-y-0.5">
              {UTILITY_NAV.map(({ to, label, icon: Icon }) => (
                <NavLink
                  key={to}
                  to={to}
                  onClick={() => setSidebarOpen(false)}
                  className={({ isActive }) =>
                    `flex items-center gap-2.5 rounded-md px-3 py-1.5 text-[12px] font-medium transition ${
                      isActive
                        ? 'bg-blue-50 text-blue-700'
                        : 'text-slate-500 hover:bg-slate-50 hover:text-slate-900'
                    }`
                  }
                >
                  <Icon className="h-3.5 w-3.5" />
                  {label}
                </NavLink>
              ))}
            </div>
          </div>
        </nav>

        <div className="border-t border-slate-200 p-3 space-y-2">
          <div className="rounded-md border border-slate-200 bg-slate-50 p-2.5 text-[11px] leading-snug text-slate-600">
            <div className="mb-0.5 flex items-center gap-1 font-semibold text-slate-800">
              <Info className="h-3 w-3 text-blue-600" />
              DEMO / SYNTHETIC
            </div>
            Cross-bank AML &amp; fraud monitoring prototype. Risk indicators are not proof of criminal activity.
          </div>
          <div className="flex items-center justify-between px-1 text-[10px] text-slate-500">
            <span>FIN06 · IST · INR</span>
            <span className={apiStatus === 'online' ? 'text-emerald-700 font-medium' : 'text-red-600 font-medium'}>
              {apiStatus === 'online' ? '● Connected' : '● Offline'}
            </span>
          </div>
        </div>
      </aside>

      {/* Main Content */}
      <div className="flex flex-1 flex-col overflow-hidden">
        {/* Top Bar */}
        <header className="flex h-14 shrink-0 items-center justify-between gap-3 border-b border-slate-200 bg-white px-4 sm:px-6">
          <div className="flex items-center gap-3 min-w-0">
            <button
              className="rounded-md border border-slate-200 p-1.5 text-slate-600 hover:bg-slate-50 lg:hidden"
              onClick={() => setSidebarOpen(true)}
              aria-label="Open menu"
            >
              <Menu className="h-4 w-4" />
            </button>
            <h1 className="truncate text-sm font-semibold text-slate-900 sm:text-base">
              {pageTitle}
            </h1>
          </div>

          <div className="flex items-center gap-2.5">
            <form onSubmit={handleGlobalSearch} className="relative hidden md:block">
              <Search className="pointer-events-none absolute left-2.5 top-2 h-3.5 w-3.5 text-slate-400" />
              <input
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Jump to ACC-10001, MER-20001..."
                className="w-56 rounded-md border border-slate-200 bg-slate-50 py-1.5 pl-8 pr-3 text-xs text-slate-800 placeholder-slate-400 outline-none transition focus:border-blue-500 focus:bg-white focus:ring-2 focus:ring-blue-100 lg:w-64"
              />
            </form>

            {counts && (
              <Link
                to="/data"
                className="hidden items-center gap-1.5 rounded-full border border-blue-200 bg-blue-50 px-2.5 py-1 text-[11px] font-medium text-blue-700 hover:bg-blue-100 sm:inline-flex"
                title="View dataset sources & imports"
              >
                <span className="h-1.5 w-1.5 rounded-full bg-blue-600" />
                {counts.accounts} Accts · {counts.transactions?.toLocaleString()} Txns
              </Link>
            )}

            {/* Real Alert Notifications Dropdown */}
            <div className="relative" ref={bellRef}>
              <button
                onClick={() => setBellOpen((o) => !o)}
                className="relative rounded-md border border-slate-200 p-1.5 text-slate-600 hover:bg-slate-50 hover:text-slate-900"
                aria-label="Alert notifications"
              >
                <Bell className="h-4 w-4" />
                {alerts.length > 0 && (
                  <span className="absolute -right-1 -top-1 flex h-4 min-w-[16px] items-center justify-center rounded-full bg-red-600 px-1 font-mono text-[9px] font-bold text-white">
                    {alerts.length}
                  </span>
                )}
              </button>
              {bellOpen && (
                <div className="absolute right-0 top-10 z-50 w-80 overflow-hidden rounded-lg border border-slate-200 bg-white shadow-xl">
                  <div className="flex items-center justify-between border-b border-slate-100 bg-slate-50 px-3.5 py-2.5">
                    <span className="text-xs font-semibold text-slate-900">Recent Open Alerts</span>
                    <Link
                      to="/suspicious"
                      onClick={() => setBellOpen(false)}
                      className="text-[11px] font-medium text-blue-600 hover:underline"
                    >
                      View all
                    </Link>
                  </div>
                  <div className="max-h-72 divide-y divide-slate-100 overflow-y-auto">
                    {alerts.length === 0 ? (
                      <p className="p-4 text-center text-xs text-slate-500">No open alerts.</p>
                    ) : (
                      alerts.map((al) => (
                        <div key={al.alert_id} className="p-3 hover:bg-slate-50">
                          <div className="flex items-center justify-between gap-2">
                            <span className="inline-flex items-center gap-1 font-mono text-xs font-semibold text-slate-900">
                              <ShieldAlert className="h-3.5 w-3.5 text-red-600" />
                              {al.account_id}
                            </span>
                            <span className="font-mono text-[10px] font-semibold text-red-700">
                              {al.risk_score.toFixed(0)}/100
                            </span>
                          </div>
                          <p className="mt-0.5 truncate text-[11px] text-slate-600">
                            {al.primary_reason}
                          </p>
                          <div className="mt-2 flex items-center gap-2">
                            <button
                              onClick={() => {
                                setBellOpen(false);
                                setExplainAlertId(al.alert_id);
                              }}
                              className="rounded border border-blue-200 bg-blue-50 px-2 py-0.5 text-[10px] font-semibold text-blue-700 hover:bg-blue-100"
                            >
                              Explain Alert
                            </button>
                            <Link
                              to={`/accounts/${al.account_id}`}
                              onClick={() => setBellOpen(false)}
                              className="text-[10px] font-medium text-slate-600 hover:text-slate-900 hover:underline"
                            >
                              Account Details
                            </Link>
                          </div>
                        </div>
                      ))
                    )}
                  </div>
                </div>
              )}
            </div>
          </div>
        </header>

        <main className="fg-light-scope flex-1 overflow-y-auto px-4 py-5 sm:px-6">
          <div className="mx-auto max-w-[1400px] animate-fade-in">{children}</div>
        </main>
      </div>

      <ExplainAlertModal alertId={explainAlertId} onClose={() => setExplainAlertId(null)} />
    </div>
  );
};
