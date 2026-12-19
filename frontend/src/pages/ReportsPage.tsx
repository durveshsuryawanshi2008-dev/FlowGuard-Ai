import React, { useEffect, useState } from 'react';
import { FileDown, FileSpreadsheet, FileText, ShieldAlert, Network, Info } from 'lucide-react';
import { api, formatCurrency } from '../services/api';
import type { ReportSummary } from '../types';
import { RiskBadge } from '../components/RiskBadge';
import { EmptyState, LoadingSpinner } from '../components/EmptyState';

export const ReportsPage: React.FC = () => {
  const [report, setReport] = useState<ReportSummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = () => {
    setLoading(true);
    setError(null);
    api
      .getReportSummary()
      .then(setReport)
      .catch((err) => setError(err.message))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    load();
  }, []);

  if (loading) return <LoadingSpinner label="Preparing downloadable report..." />;
  if (error) return <EmptyState error={error} onRetry={load} />;
  if (!report || report.total_transactions === 0) return <EmptyState />;

  return (
    <div className="space-y-6">
      {/* Export Actions Card */}
      <div className="fg-panel flex flex-col justify-between gap-4 bg-gradient-to-r from-navy-900 to-sky-950/35 p-6 md:flex-row md:items-center">
        <div>
          <span className="inline-flex items-center gap-1.5 rounded-full border border-cyan-500/30 bg-cyan-500/10 px-2.5 py-0.5 text-[10px] font-bold uppercase tracking-wider text-cyan-300">
            <FileDown className="h-3 w-3" /> Export Intelligence
          </span>
          <h2 className="mt-2 text-xl font-bold text-white">FlowGuard AI Investigation Report</h2>
          <p className="mt-1 text-xs text-slate-400">
            Includes executive summary, flagged accounts with explainable reason codes, suspicious
            network clusters, and synthetic holdout metrics. Generated {report.generated_at}.
          </p>
        </div>
        <div className="flex shrink-0 flex-wrap gap-3">
          <a
            href={api.downloadReportUrl('csv')}
            download
            className="fg-btn-secondary"
          >
            <FileSpreadsheet className="h-4 w-4 text-emerald-400" />
            Download CSV
          </a>
          <a
            href={api.downloadReportUrl('pdf')}
            download
            className="fg-btn-primary"
          >
            <FileText className="h-4 w-4" />
            Download PDF Report
          </a>
        </div>
      </div>

      {/* Disclaimer */}
      <div className="flex items-start gap-2.5 rounded-xl border border-sky-500/25 bg-sky-500/10 px-4 py-3 text-xs text-sky-200">
        <Info className="mt-0.5 h-4 w-4 shrink-0 text-sky-400" />
        <span>
          Exported reports clearly denote simulated educational risk indicators generated from
          fictional cross-bank transactions — not proof of criminal activity.
        </span>
      </div>

      {/* Summary Snapshot */}
      <div className="grid grid-cols-2 gap-4 sm:grid-cols-5">
        {[
          { label: 'Accounts', value: report.total_accounts },
          { label: 'Transactions', value: report.total_transactions.toLocaleString() },
          { label: 'Volume', value: formatCurrency(report.total_volume, true) },
          { label: 'Flagged', value: report.flagged_count },
          { label: 'Clusters', value: report.cluster_count },
        ].map((k) => (
          <div key={k.label} className="fg-panel p-4 text-center">
            <p className="text-[11px] uppercase tracking-wider text-slate-400">{k.label}</p>
            <p className="mt-1 font-mono text-2xl font-bold text-white">{k.value}</p>
          </div>
        ))}
      </div>

      {/* Model Evaluation Snapshot (Matches Exported CSV & PDF) */}
      {report.latest_run && Boolean(report.latest_run.has_ground_truth) && (
        <div className="fg-panel p-5 space-y-2">
          <h3 className="text-sm font-bold text-slate-900">
            Included Detection Performance Metrics ({report.latest_run.run_id})
          </h3>
          <p className="font-mono text-[11px] text-slate-500">
            Evaluation Unit: <strong>{(report.latest_run as any).evaluation_unit || 'accounts'}</strong> · Scope: {(report.latest_run as any).dataset_scope || 'combined'} · Engine: {(report.latest_run as any).engine_version || 'v4.1.0'} · Evaluated: {((report.latest_run.true_positives ?? 0) + (report.latest_run.false_positives ?? 0) + (report.latest_run.false_negatives ?? 0) + (report.latest_run.true_negatives ?? 0))} accounts
          </p>
          <div className="mt-3 grid grid-cols-2 gap-3 sm:grid-cols-4 lg:grid-cols-7 text-center">
            {[
              {
                label: 'Precision',
                value: `${((report.latest_run.precision_score || 0) * 100).toFixed(1)}%`,
                cls: 'text-blue-700',
              },
              {
                label: 'Recall',
                value: `${((report.latest_run.recall_score || 0) * 100).toFixed(1)}%`,
                cls: 'text-emerald-700',
              },
              {
                label: 'F1-Score',
                value: `${((report.latest_run.f1_score || 0) * 100).toFixed(1)}%`,
                cls: 'text-slate-900',
              },
              { label: 'TP', value: report.latest_run.true_positives ?? 0, cls: 'text-emerald-700' },
              { label: 'FP', value: report.latest_run.false_positives ?? 0, cls: 'text-amber-700' },
              { label: 'FN', value: report.latest_run.false_negatives ?? 0, cls: 'text-red-700' },
              { label: 'TN', value: report.latest_run.true_negatives ?? 0, cls: 'text-slate-800' },
            ].map((m) => (
              <div key={m.label} className="rounded-lg border border-slate-200 bg-slate-50 p-2.5">
                <p className="text-[10px] uppercase tracking-wider text-slate-500">{m.label}</p>
                <p className={`mt-0.5 font-mono text-base font-bold ${m.cls}`}>{m.value}</p>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Clusters Preview */}
      <div className="fg-panel overflow-hidden">
        <div className="flex items-center gap-2 border-b border-slate-800 px-5 py-3.5">
          <Network className="h-4 w-4 text-cyan-400" />
          <h3 className="text-sm font-bold text-white">
            Network Clusters Summary ({report.clusters.length})
          </h3>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-navy-850 text-[10px] uppercase tracking-wider text-slate-400">
              <tr>
                <th className="px-4 py-2.5">Cluster</th>
                <th className="px-4 py-2.5">Type</th>
                <th className="px-4 py-2.5">Risk</th>
                <th className="px-4 py-2.5 text-right">Accounts</th>
                <th className="px-4 py-2.5">Banks</th>
                <th className="px-4 py-2.5 text-right">Volume</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {report.clusters.length === 0 ? (
                <tr>
                  <td colSpan={6} className="px-4 py-8 text-center text-slate-500">
                    No clusters detected.
                  </td>
                </tr>
              ) : (
                report.clusters.map((c) => (
                  <tr key={c.cluster_id}>
                    <td className="px-4 py-3">
                      <p className="font-mono font-bold text-cyan-300">{c.cluster_id}</p>
                      <p className="text-slate-300">{c.cluster_name}</p>
                    </td>
                    <td className="px-4 py-3 capitalize text-slate-400">
                      {c.cluster_type.replace(/_/g, ' ')}
                    </td>
                    <td className="px-4 py-3">
                      <RiskBadge category={c.risk_level} score={c.avg_risk_score} />
                    </td>
                    <td className="px-4 py-3 text-right font-mono text-white">{c.account_count}</td>
                    <td className="px-4 py-3 font-mono text-slate-300">{c.banks_involved}</td>
                    <td className="px-4 py-3 text-right font-mono text-emerald-300">
                      {formatCurrency(c.total_volume)}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Flagged Accounts Preview */}
      <div className="fg-panel overflow-hidden">
        <div className="flex items-center gap-2 border-b border-slate-800 px-5 py-3.5">
          <ShieldAlert className="h-4 w-4 text-rose-400" />
          <h3 className="text-sm font-bold text-white">
            Flagged Accounts Register ({report.flagged_accounts.length})
          </h3>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-navy-850 text-[10px] uppercase tracking-wider text-slate-400">
              <tr>
                <th className="px-4 py-2.5">Account</th>
                <th className="px-4 py-2.5">Bank</th>
                <th className="px-4 py-2.5">Risk</th>
                <th className="px-4 py-2.5">Cluster</th>
                <th className="px-4 py-2.5">Explainable Reasons</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {report.flagged_accounts.length === 0 ? (
                <tr>
                  <td colSpan={5} className="px-4 py-8 text-center text-slate-500">
                    No flagged accounts in current report.
                  </td>
                </tr>
              ) : (
                report.flagged_accounts.slice(0, 40).map((a) => (
                  <tr key={a.account_id}>
                    <td className="px-4 py-2.5 whitespace-nowrap">
                      <span className="font-mono font-bold text-cyan-300">{a.account_id}</span> ·{' '}
                      <span className="text-slate-300">{a.account_name}</span>
                    </td>
                    <td className="px-4 py-2.5 font-mono text-slate-400">{a.bank_code}</td>
                    <td className="px-4 py-2.5">
                      <RiskBadge category={a.risk_category} score={a.risk_score} />
                    </td>
                    <td className="px-4 py-2.5 font-mono text-rose-300">{a.cluster_id}</td>
                    <td className="px-4 py-2.5 text-slate-300">{a.reasons}</td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};
