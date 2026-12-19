import React, { useEffect, useState } from 'react';
import {
  Users,
  ArrowLeftRight,
  IndianRupee,
  ShieldAlert,
  Briefcase,
  FlaskConical,
  RefreshCw,
  Play,
} from 'lucide-react';
import { Link, useNavigate } from 'react-router-dom';
import {
  ResponsiveContainer,
  AreaChart,
  Area,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  BarChart,
  Bar,
  Legend,
} from 'recharts';
import { api, datasetSourceLabel, formatCurrency, formatShortDate } from '../services/api';
import type { DashboardData } from '../types';
import { MetricCard } from '../components/MetricCard';
import { RiskBadge, StatusBadge } from '../components/RiskBadge';
import { EmptyState, LoadingSpinner } from '../components/EmptyState';
import { ExplainAlertModal } from '../components/ExplainAlertModal';
import { GuidedDemoModal } from '../components/GuidedDemoModal';

const LIGHT_TOOLTIP = {
  backgroundColor: '#ffffff',
  borderColor: '#e2e8f0',
  borderRadius: '8px',
  fontSize: '12px',
  color: '#0f172a',
  boxShadow: '0 4px 12px rgba(15,23,42,0.08)',
};

export const OverviewPage: React.FC = () => {
  const navigate = useNavigate();
  const [data, setData] = useState<DashboardData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [dateFilter, setDateFilter] = useState('all');
  const [sourceFilter, setSourceFilter] = useState('all');
  const [explainAlertId, setExplainAlertId] = useState<string | null>(null);
  const [showGlossary, setShowGlossary] = useState(false);
  const [showGuidedDemo, setShowGuidedDemo] = useState(false);

  const load = () => {
    setLoading(true);
    setError(null);
    api
      .getDashboard({
        date_filter: dateFilter,
        dataset_source: sourceFilter !== 'all' ? sourceFilter : undefined,
      })
      .then(setData)
      .catch((err) => setError(err.message))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    load();
  }, [dateFilter, sourceFilter]);

  if (loading && !data) return <LoadingSpinner label="Loading monitoring overview..." />;
  if (error) return <EmptyState error={error} onRetry={load} />;
  if (!data || (data.kpis.total_transactions === 0 && dateFilter === 'all' && sourceFilter === 'all')) {
    return (
      <EmptyState
        title="No transactions loaded"
        description="Generate synthetic demo data or import IBM AMLSim from Data Management."
      />
    );
  }

  const { kpis } = data;
  const trendData = data.activity_trend.map((d) => ({ ...d, label: formatShortDate(d.date) }));

  return (
    <div className="space-y-5">
      {/* Compact How FlowGuard Works Intro */}
      <div className="fg-panel p-4">
        <div className="flex flex-col justify-between gap-3 md:flex-row md:items-center">
          <div>
            <p className="text-xs font-semibold text-blue-700">
              Detect the network. Trace the money. Explain the risk.
            </p>
            <p className="mt-0.5 text-xs text-slate-600">
              FlowGuard AI links accounts across multiple fictional banks, flags unusual money movement patterns without punishing busy merchants, and gives investigators transaction-level evidence. Alerts are risk indicators — not proof of criminal activity.
            </p>
          </div>
          <div className="flex shrink-0 flex-wrap items-center gap-2">
            <button
              onClick={() => setShowGuidedDemo(true)}
              className="fg-btn-primary py-1.5 text-xs"
            >
              <Play className="h-3.5 w-3.5" /> Start Investigation Demo
            </button>
            <button
              onClick={() => setShowGlossary((g) => !g)}
              className="fg-btn-secondary py-1.5 text-xs"
            >
              {showGlossary ? 'Hide Glossary' : 'How it Works & Glossary'}
            </button>
          </div>
        </div>
        {showGlossary && (
          <div className="mt-3 grid grid-cols-1 gap-2 border-t border-slate-100 pt-3 sm:grid-cols-2 lg:grid-cols-4 text-[11px]">
            {[
              ['Mule account', 'Receives and rapidly forwards funds to obscure the money trail.'],
              ['Transaction graph', 'Directed network where accounts are nodes and transfers are arrows.'],
              ['Fan-in', 'Multiple unrelated accounts sending money into one collector account.'],
              ['Fan-out', 'One hub account dispersing funds rapidly to many receivers.'],
              ['Rapid onward transfer', 'Incoming money sent outward again within minutes.'],
              ['False positive', 'A legitimate account (like a busy merchant) flagged incorrectly.'],
              ['Precision', 'Share of flagged accounts that are truly labelled suspicious.'],
              ['Recall', 'Share of all truly suspicious accounts that were caught.'],
            ].map(([term, def]) => (
              <div key={term} className="rounded border border-slate-200 bg-slate-50 px-2.5 py-2">
                <span className="font-semibold text-slate-900">{term}:</span>{' '}
                <span className="text-slate-600">{def}</span>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Compact Header Controls */}
      <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-center">
        <div className="flex flex-wrap items-center gap-2">
          {data.data_sources.map((ds) => {
            const b = datasetSourceLabel(ds.source);
            return (
              <button
                key={ds.source}
                onClick={() => setSourceFilter((p) => (p === ds.source ? 'all' : ds.source))}
                className={`rounded-full border px-2.5 py-1 text-[11px] font-medium transition ${b.cls} ${
                  sourceFilter === ds.source ? 'ring-2 ring-blue-300' : 'hover:opacity-90'
                }`}
              >
                {ds.label}: {ds.tx_count.toLocaleString()}
              </button>
            );
          })}
          {sourceFilter !== 'all' && (
            <button
              onClick={() => setSourceFilter('all')}
              className="text-xs font-medium text-blue-600 hover:underline"
            >
              Show all
            </button>
          )}
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <select
            value={dateFilter}
            onChange={(e) => setDateFilter(e.target.value)}
            className="fg-select py-1.5 text-xs"
          >
            <option value="all">All Time</option>
            <option value="today">Today (IST)</option>
            <option value="this_week">This Week (IST)</option>
            <option value="last_7_days">Last 7 Days</option>
            <option value="last_30_days">Last 30 Days</option>
            <option value="this_month">This Month</option>
          </select>
          <button onClick={load} className="fg-btn-secondary py-1.5 text-xs">
            <RefreshCw className="h-3.5 w-3.5" /> Refresh
          </button>
          <Link to="/scenarios" className="fg-btn-primary py-1.5 text-xs">
            <FlaskConical className="h-3.5 w-3.5" /> Open Scenario Lab
          </Link>
        </div>
      </div>

      {/* 6 Core Monitoring KPIs */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6">
        <MetricCard
          title="Accounts Monitored"
          value={kpis.total_accounts.toLocaleString()}
          subtitle={`${kpis.merchants_monitored} merchants`}
          icon={Users}
          accent="blue"
        />
        <MetricCard
          title="Transactions Analysed"
          value={kpis.total_transactions.toLocaleString()}
          subtitle={`${(kpis.cross_bank_ratio * 100).toFixed(0)}% inter-bank`}
          icon={ArrowLeftRight}
          accent="cyan"
        />
        <MetricCard
          title="Total Value (INR)"
          value={formatCurrency(kpis.total_volume, true)}
          subtitle="Gross flow"
          icon={IndianRupee}
          accent="emerald"
        />
        <MetricCard
          title="High-Risk Accounts"
          value={kpis.high_risk_accounts}
          subtitle={`${kpis.medium_risk_accounts} medium risk`}
          icon={ShieldAlert}
          accent="rose"
        />
        <MetricCard
          title="Open Investigations"
          value={kpis.open_investigations}
          subtitle={`${kpis.resolved_investigations} resolved`}
          icon={Briefcase}
          accent="amber"
        />
        <MetricCard
          title="Under Investigation"
          value={formatCurrency(kpis.amount_under_investigation, true)}
          subtitle={`Sim rec: ${formatCurrency(kpis.simulated_amount_recovered, true)}`}
          icon={IndianRupee}
          accent="indigo"
        />
      </div>

      {/* Weekly Trend + Money-In vs Money-Out by Bank */}
      <div className="grid grid-cols-1 gap-5 xl:grid-cols-2">
        <div className="fg-panel p-5">
          <div className="mb-3 flex items-center justify-between">
            <div>
              <h2 className="text-sm font-semibold text-slate-900">Transaction Activity Trend</h2>
              <p className="text-xs text-slate-500">Daily INR volume vs flagged transfers (IST)</p>
            </div>
            <span className="font-mono text-[11px] text-slate-400">{trendData.length} days</span>
          </div>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={trendData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="label" tick={{ fill: '#64748b', fontSize: 11 }} stroke="#cbd5e1" />
                <YAxis yAxisId="left" tick={{ fill: '#64748b', fontSize: 11 }} stroke="#cbd5e1" tickFormatter={(v) => formatCurrency(v, true)} />
                <YAxis yAxisId="right" orientation="right" tick={{ fill: '#b91c1c', fontSize: 11 }} stroke="#cbd5e1" />
                <Tooltip
                  contentStyle={LIGHT_TOOLTIP}
                  formatter={(v: number, name: string) => (name.includes('INR') ? [formatCurrency(v), name] : [v, name])}
                />
                <Legend wrapperStyle={{ fontSize: '12px' }} />
                <Area yAxisId="left" type="monotone" dataKey="volume" name="Volume (INR)" stroke="#2563eb" fill="#dbeafe" fillOpacity={0.65} strokeWidth={2} />
                <Area yAxisId="right" type="monotone" dataKey="flagged_count" name="Flagged Txns" stroke="#dc2626" fill="#fee2e2" fillOpacity={0.55} strokeWidth={2} />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="fg-panel p-5">
          <div className="mb-3 flex items-center justify-between">
            <div>
              <h2 className="text-sm font-semibold text-slate-900">Money In vs Money Out by Bank</h2>
              <p className="text-xs text-slate-500">10 fictional INR banks — activity volume ≠ suspicion</p>
            </div>
            <Link to="/analytics" className="text-xs font-medium text-blue-600 hover:underline">
              Bank Comparison →
            </Link>
          </div>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data.bank_stats}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="bank_code" tick={{ fill: '#334155', fontSize: 11 }} stroke="#cbd5e1" />
                <YAxis tick={{ fill: '#64748b', fontSize: 11 }} stroke="#cbd5e1" tickFormatter={(v) => formatCurrency(v, true)} />
                <Tooltip contentStyle={LIGHT_TOOLTIP} formatter={(v: number) => formatCurrency(v)} />
                <Legend wrapperStyle={{ fontSize: '12px' }} />
                <Bar dataKey="inbound_volume" name="Money In (INR)" fill="#2563eb" radius={[4, 4, 0, 0]} />
                <Bar dataKey="outbound_volume" name="Money Out (INR)" fill="#64748b" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* Recent Alerts (with Explain Alert) + Highest-Priority Accounts & Investigations */}
      <div className="grid grid-cols-1 gap-5 xl:grid-cols-3">
        <div className="fg-panel p-5 xl:col-span-2">
          <div className="mb-3 flex items-center justify-between">
            <div>
              <h2 className="text-sm font-semibold text-slate-900">Recent Alerts</h2>
              <p className="text-xs text-slate-500">Click Explain Alert to inspect real contributing transactions</p>
            </div>
            <Link to="/suspicious" className="text-xs font-medium text-blue-600 hover:underline">
              All Suspicious →
            </Link>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-200 bg-slate-50 text-[10px] font-semibold uppercase tracking-wider text-slate-500">
                <tr>
                  <th className="px-3 py-2">Account</th>
                  <th className="px-3 py-2">Primary Reason</th>
                  <th className="px-3 py-2">Risk</th>
                  <th className="px-3 py-2 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {data.recent_alerts.slice(0, 6).map((al) => (
                  <tr key={al.alert_id} className="hover:bg-slate-50">
                    <td className="px-3 py-2.5 whitespace-nowrap">
                      <button
                        onClick={() => navigate(`/accounts/${al.account_id}`)}
                        className="font-mono font-semibold text-blue-700 hover:underline"
                      >
                        {al.account_id}
                      </button>
                      <span className="ml-1.5 text-[10px] text-slate-400">{al.bank_code}</span>
                    </td>
                    <td className="px-3 py-2.5 text-slate-700">{al.primary_reason}</td>
                    <td className="px-3 py-2.5">
                      <RiskBadge category={al.risk_category} score={al.risk_score} />
                    </td>
                    <td className="px-3 py-2.5 text-right whitespace-nowrap">
                      <button
                        onClick={() => setExplainAlertId(al.alert_id)}
                        className="rounded border border-blue-200 bg-blue-50 px-2 py-1 text-[11px] font-medium text-blue-700 hover:bg-blue-100"
                      >
                        Explain Alert
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        <div className="fg-panel p-5 space-y-5">
          <div>
            <div className="mb-2 flex items-center justify-between">
              <h2 className="text-sm font-semibold text-slate-900">Highest-Priority Accounts</h2>
              <Link to="/accounts" className="text-[11px] font-medium text-blue-600 hover:underline">
                View all
              </Link>
            </div>
            <div className="divide-y divide-slate-100">
              {data.highest_value_accounts.slice(0, 4).map((a) => (
                <button
                  key={a.account_id}
                  onClick={() => navigate(`/accounts/${a.account_id}`)}
                  className="flex w-full items-center justify-between py-2 text-left hover:bg-slate-50 rounded px-1"
                >
                  <div className="min-w-0">
                    <span className="font-mono text-xs font-semibold text-blue-700">{a.account_id}</span>
                    <p className="truncate text-[11px] text-slate-500">
                      {a.bank_code} · {a.account_type} · {formatCurrency(a.total_value, true)}
                    </p>
                  </div>
                  <RiskBadge category={a.risk_category} />
                </button>
              ))}
            </div>
          </div>

          <div className="border-t border-slate-100 pt-4">
            <div className="mb-2 flex items-center justify-between">
              <h2 className="text-sm font-semibold text-slate-900">Recent Investigations</h2>
              <Link to="/investigations" className="text-[11px] font-medium text-blue-600 hover:underline">
                Open workspace
              </Link>
            </div>
            {data.recent_investigations.length === 0 ? (
              <p className="text-xs text-slate-500">No investigation cases opened yet.</p>
            ) : (
              <div className="divide-y divide-slate-100">
                {data.recent_investigations.slice(0, 4).map((c) => (
                  <div key={c.case_id} className="flex items-center justify-between py-1.5 text-xs">
                    <Link to={`/investigations`} className="font-mono font-medium text-slate-800 hover:text-blue-700">
                      {c.case_id} · {c.account_id}
                    </Link>
                    <StatusBadge status={c.status.replace('_', ' ')} />
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      </div>

      <ExplainAlertModal alertId={explainAlertId} onClose={() => setExplainAlertId(null)} />
      <GuidedDemoModal open={showGuidedDemo} onClose={() => setShowGuidedDemo(false)} />
    </div>
  );
};
