import React, { useEffect, useState } from 'react';
import {
  ShieldAlert,
  Play,
  Sliders,
  Info,
  Store,
  Search,
  Network,
  CheckCircle2,
} from 'lucide-react';
import { Link } from 'react-router-dom';
import { api, formatCurrency } from '../services/api';
import type { AccountSummary, AlertItem, ClusterItem } from '../types';
import { RiskBadge, StatusBadge } from '../components/RiskBadge';
import { EmptyState, LoadingSpinner } from '../components/EmptyState';
import { AccountDrawer } from '../components/AccountDrawer';

export const DetectionPage: React.FC = () => {
  const [accounts, setAccounts] = useState<AccountSummary[]>([]);
  const [clusters, setClusters] = useState<ClusterItem[]>([]);
  const [alerts, setAlerts] = useState<AlertItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [useIsoForest, setUseIsoForest] = useState(true);
  const [mediumThreshold, setMediumThreshold] = useState(38);
  const [highThreshold, setHighThreshold] = useState(68);
  const [running, setRunning] = useState(false);
  const [runMessage, setRunMessage] = useState<string | null>(null);

  const [search, setSearch] = useState('');
  const [riskFilter, setRiskFilter] = useState('flagged');
  const [selectedAccount, setSelectedAccount] = useState<string | null>(null);

  const loadAll = () => {
    setLoading(true);
    setError(null);
    Promise.all([
      api.getAccounts({ limit: 300 }),
      api.getClusters(),
      api.getAlerts(),
    ])
      .then(([accRes, cluRes, alRes]) => {
        setAccounts(accRes.items);
        setClusters(cluRes.items);
        setAlerts(alRes.items);
      })
      .catch((err) => setError(err.message))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    loadAll();
  }, []);

  const handleRunDetection = () => {
    setRunning(true);
    setRunMessage(null);
    api
      .runDetection({
        use_isolation_forest: useIsoForest,
        medium_threshold: mediumThreshold,
        high_threshold: highThreshold,
      })
      .then((res) => {
        setRunMessage(
          `Completed in ${res.duration_ms} ms: ${res.flagged_accounts} flagged accounts (${res.high_risk_count} high, ${res.medium_risk_count} medium) across ${res.clusters_detected} clusters.` +
            (res.evaluation?.has_ground_truth
              ? ` Precision ${(res.evaluation.precision * 100).toFixed(1)}% · Recall ${(res.evaluation.recall * 100).toFixed(1)}% · F1 ${(res.evaluation.f1_score * 100).toFixed(1)}%.`
              : '')
        );
        loadAll();
      })
      .catch((err) => setError(err.message))
      .finally(() => setRunning(false));
  };

  const handleAlertStatus = (alertId: string, status: AlertItem['status']) => {
    api
      .updateAlertStatus(alertId, status)
      .then(() => {
        setAlerts((prev) => prev.map((a) => (a.alert_id === alertId ? { ...a, status } : a)));
      })
      .catch((err) => setError(err.message));
  };

  const alertByAccount = new Map(alerts.map((a) => [a.account_id, a]));

  const filtered = accounts.filter((a) => {
    if (riskFilter === 'flagged' && !a.is_flagged) return false;
    if (riskFilter === 'High Risk' && a.risk_category !== 'High Risk') return false;
    if (riskFilter === 'Medium Risk' && a.risk_category !== 'Medium Risk') return false;
    if (riskFilter === 'merchant' && a.account_type !== 'merchant') return false;
    if (search.trim()) {
      const q = search.toLowerCase();
      return (
        a.account_id.toLowerCase().includes(q) ||
        a.account_name.toLowerCase().includes(q) ||
        a.bank_code.toLowerCase().includes(q) ||
        (a.cluster_id || '').toLowerCase().includes(q) ||
        a.reason_codes.some((r) => r.label.toLowerCase().includes(q))
      );
    }
    return true;
  });

  if (loading && accounts.length === 0) {
    return <LoadingSpinner label="Loading explainable risk engine..." />;
  }
  if (error) return <EmptyState error={error} onRetry={loadAll} />;

  return (
    <div className="space-y-6">
      {/* Disclaimer Banner */}
      <div className="flex items-start gap-3 rounded-xl border border-sky-500/25 bg-sky-500/10 px-4 py-3 text-xs text-sky-200">
        <Info className="mt-0.5 h-4 w-4 shrink-0 text-sky-400" />
        <p>
          <strong>Educational Risk Simulation:</strong> All scores, flags, and reason codes below are
          simulated risk indicators generated from synthetic graph topology —{' '}
          <strong>not proof of criminal activity</strong>. Accounts are never flagged solely for
          high transaction volume.
        </p>
      </div>

      {/* Detection Engine Control Panel */}
      <div className="fg-panel p-5">
        <div className="flex flex-col justify-between gap-4 lg:flex-row lg:items-center">
          <div>
            <h2 className="flex items-center gap-2 text-base font-bold text-white">
              <Sliders className="h-4 w-4 text-cyan-400" />
              Graph Analytics & Anomaly Detection Engine
            </h2>
            <p className="mt-1 text-xs text-slate-400">
              NetworkX cycle detection, rapid pass-through dwell analysis, fan-in consolidation,
              cross-bank symmetry, and merchant-aware suppression.
            </p>
          </div>
          <button
            onClick={handleRunDetection}
            disabled={running}
            className="fg-btn-primary shrink-0"
          >
            <Play className={`h-4 w-4 ${running ? 'animate-pulse' : ''}`} />
            {running ? 'Running Graph Scan...' : 'Re-Run Detection'}
          </button>
        </div>

        <div className="mt-4 grid grid-cols-1 gap-4 border-t border-slate-800/80 pt-4 sm:grid-cols-3">
          <label className="flex cursor-pointer items-center justify-between rounded-lg border border-slate-800 bg-navy-950/70 px-3.5 py-2.5 text-xs">
            <span className="text-slate-200 font-medium">Isolation Forest (Scikit-learn)</span>
            <input
              type="checkbox"
              checked={useIsoForest}
              onChange={(e) => setUseIsoForest(e.target.checked)}
              className="h-4 w-4 rounded border-slate-600 bg-navy-900 text-cyan-500"
            />
          </label>
          <div className="rounded-lg border border-slate-800 bg-navy-950/70 px-3.5 py-2">
            <div className="flex justify-between text-xs">
              <span className="text-slate-400">Medium Risk Threshold</span>
              <span className="font-mono font-semibold text-amber-300">{mediumThreshold}</span>
            </div>
            <input
              type="range"
              min={20}
              max={60}
              value={mediumThreshold}
              onChange={(e) => setMediumThreshold(Number(e.target.value))}
              className="mt-1.5 w-full accent-amber-400"
            />
          </div>
          <div className="rounded-lg border border-slate-800 bg-navy-950/70 px-3.5 py-2">
            <div className="flex justify-between text-xs">
              <span className="text-slate-400">High Risk Threshold</span>
              <span className="font-mono font-semibold text-rose-300">{highThreshold}</span>
            </div>
            <input
              type="range"
              min={55}
              max={90}
              value={highThreshold}
              onChange={(e) => setHighThreshold(Number(e.target.value))}
              className="mt-1.5 w-full accent-rose-500"
            />
          </div>
        </div>

        {runMessage && (
          <div className="mt-3 flex items-center gap-2 rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-3.5 py-2 text-xs text-emerald-200">
            <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-400" />
            {runMessage}
          </div>
        )}
      </div>

      {/* Detected Clusters Overview */}
      {clusters.length > 0 && (
        <div>
          <h3 className="mb-3 flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-slate-400">
            <Network className="h-4 w-4 text-rose-400" />
            Detected Suspicious Clusters ({clusters.length})
          </h3>
          <div className="grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-3">
            {clusters.map((c) => (
              <div key={c.cluster_id} className="fg-panel fg-panel-hover p-4">
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <p className="font-mono text-[11px] font-bold text-rose-400">{c.cluster_id}</p>
                    <h4 className="text-sm font-bold text-white">{c.cluster_name}</h4>
                  </div>
                  <RiskBadge category={c.risk_level} score={c.avg_risk_score} />
                </div>
                <p className="mt-2 text-xs text-slate-400">{c.summary}</p>
                <div className="mt-3 flex flex-wrap gap-1.5">
                  {c.banks_involved.map((b) => (
                    <span
                      key={b}
                      className="rounded bg-slate-800 px-1.5 py-0.5 font-mono text-[10px] text-cyan-300"
                    >
                      {b}
                    </span>
                  ))}
                </div>
                <div className="mt-3 flex items-center justify-between border-t border-slate-800/80 pt-2.5 text-xs">
                  <span className="text-slate-400">
                    {c.account_count} accts · {formatCurrency(c.total_volume, true)}
                  </span>
                  <Link
                    to={`/network?cluster=${c.cluster_id}`}
                    className="font-semibold text-cyan-400 hover:text-cyan-300"
                  >
                    Inspect Graph →
                  </Link>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Flagged Account Register */}
      <div className="fg-panel overflow-hidden">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 p-4">
          <div className="relative min-w-[220px] flex-1 max-w-md">
            <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-500" />
            <input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search account ID, bank, cluster, or reason..."
              className="fg-input w-full pl-9"
            />
          </div>
          <div className="flex flex-wrap items-center gap-1.5 text-xs">
            {[
              { id: 'flagged', label: 'Flagged Only' },
              { id: 'High Risk', label: 'High Risk' },
              { id: 'Medium Risk', label: 'Medium Risk' },
              { id: 'merchant', label: 'Merchants (Verify)' },
              { id: 'all', label: 'All Accounts' },
            ].map((tab) => (
              <button
                key={tab.id}
                onClick={() => setRiskFilter(tab.id)}
                className={`rounded-lg border px-3 py-1.5 font-medium transition ${
                  riskFilter === tab.id
                    ? 'border-cyan-500/40 bg-cyan-500/15 text-cyan-300'
                    : 'border-slate-800 bg-navy-950/70 text-slate-400 hover:text-white'
                }`}
              >
                {tab.label}
              </button>
            ))}
          </div>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-800 bg-navy-850/90 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
              <tr>
                <th className="px-4 py-3">Account</th>
                <th className="px-4 py-3">Bank</th>
                <th className="px-4 py-3">Risk Score</th>
                <th className="px-4 py-3">Category</th>
                <th className="px-4 py-3">Explainable Reason Codes</th>
                <th className="px-4 py-3">Cluster</th>
                <th className="px-4 py-3">Alert Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {filtered.length === 0 ? (
                <tr>
                  <td colSpan={7} className="px-4 py-12 text-center text-xs text-slate-400">
                    No accounts match this filter.
                  </td>
                </tr>
              ) : (
                filtered.slice(0, 60).map((a) => {
                  const al = alertByAccount.get(a.account_id);
                  return (
                    <tr
                      key={a.account_id}
                      onClick={() => setSelectedAccount(a.account_id)}
                      className="cursor-pointer transition hover:bg-navy-800/50"
                    >
                      <td className="px-4 py-3 whitespace-nowrap">
                        <div className="flex items-center gap-2">
                          {a.account_type === 'merchant' ? (
                            <Store className="h-4 w-4 text-cyan-400" />
                          ) : a.is_flagged ? (
                            <ShieldAlert className="h-4 w-4 text-rose-400" />
                          ) : null}
                          <div>
                            <p className="font-mono text-xs font-bold text-cyan-300">
                              {a.account_id}
                            </p>
                            <p className="text-[11px] text-slate-400">{a.account_name}</p>
                          </div>
                        </div>
                      </td>
                      <td className="px-4 py-3 font-mono text-xs text-slate-300">{a.bank_code}</td>
                      <td className="px-4 py-3">
                        <div className="flex items-center gap-2">
                          <span className="font-mono text-sm font-bold text-white">
                            {a.risk_score.toFixed(1)}
                          </span>
                          <div className="h-1.5 w-16 overflow-hidden rounded-full bg-slate-800">
                            <div
                              className={`h-full ${
                                a.risk_category === 'High Risk'
                                  ? 'bg-rose-500'
                                  : a.risk_category === 'Medium Risk'
                                    ? 'bg-amber-400'
                                    : 'bg-emerald-400'
                              }`}
                              style={{ width: `${Math.min(100, a.risk_score)}%` }}
                            />
                          </div>
                        </div>
                        <p className="mt-0.5 text-[10px] text-slate-500">
                          Rule {a.rule_score.toFixed(0)} · ML {a.anomaly_score.toFixed(0)}
                        </p>
                      </td>
                      <td className="px-4 py-3 whitespace-nowrap">
                        <RiskBadge category={a.risk_category} />
                      </td>
                      <td className="px-4 py-3 max-w-md">
                        {a.reason_codes.length === 0 ? (
                          <span className="text-xs text-slate-500">Normal baseline profile</span>
                        ) : (
                          <div className="flex flex-wrap gap-1">
                            {a.reason_codes.slice(0, 3).map((r, i) => (
                              <span
                                key={i}
                                className={`rounded border px-1.5 py-0.5 text-[10px] font-medium ${
                                  r.severity === 'high'
                                    ? 'border-rose-500/30 bg-rose-500/10 text-rose-300'
                                    : r.severity === 'info'
                                      ? 'border-emerald-500/30 bg-emerald-500/10 text-emerald-300'
                                      : 'border-amber-500/30 bg-amber-500/10 text-amber-300'
                                }`}
                              >
                                {r.label}
                              </span>
                            ))}
                          </div>
                        )}
                      </td>
                      <td className="px-4 py-3 font-mono text-xs text-slate-300">
                        {a.cluster_id ? (
                          <span className="rounded bg-rose-500/15 px-1.5 py-0.5 text-[10px] text-rose-300">
                            {a.cluster_id}
                          </span>
                        ) : (
                          '—'
                        )}
                      </td>
                      <td
                        className="px-4 py-3 whitespace-nowrap"
                        onClick={(e) => e.stopPropagation()}
                      >
                        {al ? (
                          <select
                            value={al.status}
                            onChange={(e) =>
                              handleAlertStatus(al.alert_id, e.target.value as AlertItem['status'])
                            }
                            className="fg-select py-1 text-[11px]"
                          >
                            <option value="open">Open</option>
                            <option value="reviewing">Reviewing</option>
                            <option value="escalated">Escalated</option>
                            <option value="dismissed">Dismissed</option>
                          </select>
                        ) : (
                          <StatusBadge status="clear" />
                        )}
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </div>

      <AccountDrawer
        accountId={selectedAccount}
        onClose={() => setSelectedAccount(null)}
        onSelectAccount={(id) => setSelectedAccount(id)}
      />
    </div>
  );
};
