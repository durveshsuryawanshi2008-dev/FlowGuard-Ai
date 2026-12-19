import React, { useEffect, useState } from 'react';
import {
  X,
  ShieldAlert,
  Building2,
  ArrowUpRight,
  ArrowDownLeft,
  Network,
  CheckCircle2,
  AlertTriangle,
  Info,
} from 'lucide-react';
import { Link } from 'react-router-dom';
import { api, formatCurrency, formatDateTime } from '../services/api';
import type { AccountDetail } from '../types';
import { RiskBadge, StatusBadge } from './RiskBadge';

interface AccountDrawerProps {
  accountId: string | null;
  onClose: () => void;
  onSelectAccount?: (accountId: string) => void;
}

export const AccountDrawer: React.FC<AccountDrawerProps> = ({
  accountId,
  onClose,
  onSelectAccount,
}) => {
  const [detail, setDetail] = useState<AccountDetail | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!accountId) {
      setDetail(null);
      return;
    }
    let active = true;
    setLoading(true);
    setError(null);
    api
      .getAccountDetail(accountId)
      .then((res) => {
        if (active) setDetail(res);
      })
      .catch((err) => {
        if (active) setError(err.message);
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [accountId]);

  if (!accountId) return null;

  return (
    <div className="fixed inset-0 z-50 flex justify-end">
      <div
        className="absolute inset-0 bg-slate-950/70 backdrop-blur-sm transition-opacity"
        onClick={onClose}
      />
      <aside className="relative z-10 flex h-full w-full max-w-xl flex-col border-l border-slate-800 bg-navy-900 shadow-2xl">
        {/* Header */}
        <div className="flex items-start justify-between border-b border-slate-800 px-6 py-4">
          <div>
            <div className="flex items-center gap-2">
              <span className="font-mono text-sm font-bold text-cyan-300">{accountId}</span>
              {detail && <RiskBadge category={detail.risk_category} score={detail.risk_score} />}
            </div>
            <h2 className="mt-1 text-lg font-bold text-white">
              {detail?.account_name || 'Loading account forensics...'}
            </h2>
            {detail && (
              <div className="mt-1 flex flex-wrap items-center gap-3 text-xs text-slate-400">
                <span className="inline-flex items-center gap-1">
                  <Building2 className="h-3.5 w-3.5 text-slate-500" />
                  {detail.bank_name} ({detail.bank_code})
                </span>
                <span className="capitalize rounded bg-slate-800 px-1.5 py-0.5 text-[11px] text-slate-300">
                  {detail.account_type}
                </span>
                {detail.kyc_verified ? (
                  <span className="inline-flex items-center gap-1 text-emerald-400">
                    <CheckCircle2 className="h-3 w-3" /> KYC Verified
                  </span>
                ) : (
                  <span className="inline-flex items-center gap-1 text-amber-400">
                    <AlertTriangle className="h-3 w-3" /> KYC Pending
                  </span>
                )}
              </div>
            )}
          </div>
          <div className="flex items-center gap-2">
            <Link
              to={`/accounts/${accountId}`}
              onClick={onClose}
              className="rounded-lg border border-cyan-500/35 bg-cyan-500/10 px-2.5 py-1 text-[11px] font-semibold text-cyan-300 transition hover:bg-cyan-500/20"
            >
              Open Account 360 →
            </Link>
            <button
              onClick={onClose}
              className="rounded-lg p-1.5 text-slate-400 transition hover:bg-slate-800 hover:text-white"
              aria-label="Close panel"
            >
              <X className="h-5 w-5" />
            </button>
          </div>
        </div>

        {/* Body */}
        <div className="flex-1 overflow-y-auto px-6 py-5 space-y-6">
          {loading && (
            <div className="flex items-center justify-center py-16">
              <div className="h-8 w-8 animate-spin rounded-full border-2 border-cyan-500/20 border-t-cyan-400" />
            </div>
          )}
          {error && (
            <div className="rounded-lg border border-rose-500/30 bg-rose-500/10 p-4 text-sm text-rose-300">
              {error}
            </div>
          )}
          {!loading && detail && (
            <>
              {/* Simulation Disclaimer */}
              <div className="flex items-start gap-2.5 rounded-lg border border-sky-500/25 bg-sky-500/10 px-3.5 py-2.5 text-xs text-sky-200">
                <Info className="mt-0.5 h-4 w-4 shrink-0 text-sky-400" />
                <span>
                  Simulated risk indicator only — not proof of criminal activity. Scores combine
                  explainable graph rules (82%) and Isolation Forest anomaly detection (18%).
                </span>
              </div>

              {/* Score Breakdown */}
              <div className="grid grid-cols-3 gap-3">
                <div className="rounded-xl border border-slate-800 bg-navy-950/70 p-3.5">
                  <p className="text-[11px] uppercase tracking-wider text-slate-400">Final Score</p>
                  <p className="mt-1 font-mono text-2xl font-bold text-white">
                    {detail.risk_score.toFixed(1)}
                  </p>
                  <p className="text-[11px] text-slate-500">out of 100</p>
                </div>
                <div className="rounded-xl border border-slate-800 bg-navy-950/70 p-3.5">
                  <p className="text-[11px] uppercase tracking-wider text-slate-400">Rule Score</p>
                  <p className="mt-1 font-mono text-2xl font-bold text-cyan-300">
                    {detail.rule_score.toFixed(1)}
                  </p>
                  <p className="text-[11px] text-slate-500">explainable rules</p>
                </div>
                <div className="rounded-xl border border-slate-800 bg-navy-950/70 p-3.5">
                  <p className="text-[11px] uppercase tracking-wider text-slate-400">ML Anomaly</p>
                  <p className="mt-1 font-mono text-2xl font-bold text-indigo-300">
                    {detail.anomaly_score.toFixed(1)}
                  </p>
                  <p className="text-[11px] text-slate-500">isolation forest</p>
                </div>
              </div>

              {/* Flow Stats */}
              <div className="grid grid-cols-3 gap-3 text-center">
                <div className="rounded-lg border border-slate-800/70 bg-navy-850/60 p-3">
                  <p className="text-[11px] text-slate-400">Total Inflow ({detail.stats.in_count})</p>
                  <p className="mt-0.5 font-mono text-sm font-semibold text-emerald-300">
                    {formatCurrency(detail.stats.total_in)}
                  </p>
                </div>
                <div className="rounded-lg border border-slate-800/70 bg-navy-850/60 p-3">
                  <p className="text-[11px] text-slate-400">Total Outflow ({detail.stats.out_count})</p>
                  <p className="mt-0.5 font-mono text-sm font-semibold text-rose-300">
                    {formatCurrency(detail.stats.total_out)}
                  </p>
                </div>
                <div className="rounded-lg border border-slate-800/70 bg-navy-850/60 p-3">
                  <p className="text-[11px] text-slate-400">Net Position</p>
                  <p className="mt-0.5 font-mono text-sm font-semibold text-slate-200">
                    {formatCurrency(detail.stats.net_flow)}
                  </p>
                </div>
              </div>

              {/* Cluster link */}
              {detail.cluster && (
                <div className="flex items-center justify-between gap-3 rounded-xl border border-rose-500/25 bg-rose-500/5 p-3.5">
                  <div className="flex items-center gap-3">
                    <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-rose-500/15 text-rose-300">
                      <Network className="h-4 w-4" />
                    </div>
                    <div>
                      <p className="text-sm font-semibold text-white">
                        {detail.cluster.cluster_name} ({detail.cluster.cluster_id})
                      </p>
                      <p className="text-xs text-slate-400">
                        {detail.cluster.account_count} accounts · Banks:{' '}
                        {detail.cluster.banks_involved.join(', ')}
                      </p>
                    </div>
                  </div>
                  <Link
                    to={`/network?cluster=${detail.cluster.cluster_id}`}
                    onClick={onClose}
                    className="rounded-lg border border-cyan-500/35 bg-cyan-500/10 px-3 py-1.5 text-xs font-semibold text-cyan-300 transition hover:bg-cyan-500/20"
                  >
                    View Graph
                  </Link>
                </div>
              )}

              {/* Reason Codes */}
              <div>
                <h3 className="mb-2.5 flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-slate-400">
                  <ShieldAlert className="h-4 w-4 text-cyan-400" />
                  Explainable Detection Reasons ({detail.reason_codes.length})
                </h3>
                {detail.reason_codes.length === 0 ? (
                  <div className="rounded-lg border border-slate-800 bg-navy-950/60 px-4 py-3 text-xs text-slate-400">
                    No suspicious topology or rapid pass-through rules triggered for this account.
                  </div>
                ) : (
                  <div className="space-y-2">
                    {detail.reason_codes.map((r, idx) => {
                      const sevClass =
                        r.severity === 'high'
                          ? 'border-rose-500/30 bg-rose-500/10 text-rose-300'
                          : r.severity === 'medium'
                            ? 'border-amber-500/30 bg-amber-500/10 text-amber-300'
                            : r.severity === 'info'
                              ? 'border-emerald-500/30 bg-emerald-500/10 text-emerald-300'
                              : 'border-sky-500/30 bg-sky-500/10 text-sky-300';
                      return (
                        <div key={idx} className={`rounded-lg border px-3.5 py-2.5 ${sevClass}`}>
                          <div className="flex items-center justify-between gap-2">
                            <span className="text-xs font-semibold">{r.label}</span>
                            <span className="font-mono text-[10px] opacity-80">
                              {r.code} {r.weight > 0 ? `+${r.weight}` : ''}
                            </span>
                          </div>
                          <p className="mt-1 text-xs opacity-90">{r.detail}</p>
                        </div>
                      );
                    })}
                  </div>
                )}
              </div>

              {/* Connected Accounts */}
              <div>
                <h3 className="mb-2.5 text-xs font-semibold uppercase tracking-wider text-slate-400">
                  Connected Counterparties ({detail.connected_accounts.length})
                </h3>
                <div className="max-h-56 overflow-y-auto rounded-lg border border-slate-800 bg-navy-950/50 divide-y divide-slate-800/70">
                  {detail.connected_accounts.map((c, idx) => (
                    <button
                      key={`${c.account_id}-${c.direction}-${idx}`}
                      onClick={() => onSelectAccount && onSelectAccount(c.account_id)}
                      className="flex w-full items-center justify-between px-3.5 py-2.5 text-left transition hover:bg-navy-800/60"
                    >
                      <div className="flex items-center gap-2.5">
                        {c.direction === 'outbound' ? (
                          <ArrowUpRight className="h-4 w-4 text-rose-400" />
                        ) : (
                          <ArrowDownLeft className="h-4 w-4 text-emerald-400" />
                        )}
                        <div>
                          <p className="text-xs font-semibold text-slate-100">
                            <span className="font-mono text-cyan-300">{c.account_id}</span> ·{' '}
                            {c.account_name}
                          </p>
                          <p className="text-[11px] text-slate-400">
                            {c.bank_code} · {c.tx_count} txns · {c.direction}
                          </p>
                        </div>
                      </div>
                      <div className="text-right">
                        <p className="font-mono text-xs font-semibold text-slate-200">
                          {formatCurrency(c.total_amount)}
                        </p>
                        <p className="text-[10px] text-slate-400">{c.risk_category}</p>
                      </div>
                    </button>
                  ))}
                </div>
              </div>

              {/* Transaction History */}
              <div>
                <h3 className="mb-2.5 text-xs font-semibold uppercase tracking-wider text-slate-400">
                  Recent Transactions ({detail.transactions.length})
                </h3>
                <div className="overflow-hidden rounded-lg border border-slate-800 bg-navy-950/50">
                  <table className="w-full text-left text-xs">
                    <thead className="bg-navy-850 text-[10px] uppercase tracking-wider text-slate-400">
                      <tr>
                        <th className="px-3 py-2">TXN / Counterparty</th>
                        <th className="px-3 py-2">Route</th>
                        <th className="px-3 py-2 text-right">Amount</th>
                        <th className="px-3 py-2 text-right">Status</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-800/70">
                      {detail.transactions.slice(0, 20).map((tx) => {
                        const isOut = tx.sender_account === detail.account_id;
                        return (
                          <tr key={tx.transaction_id} className="hover:bg-navy-800/40">
                            <td className="px-3 py-2">
                              <p className="font-mono text-[11px] text-slate-300">
                                {tx.transaction_id}
                              </p>
                              <p className="text-[11px] text-slate-400">
                                {isOut ? `→ ${tx.receiver_account}` : `← ${tx.sender_account}`} ·{' '}
                                {formatDateTime(tx.timestamp)}
                              </p>
                            </td>
                            <td className="px-3 py-2 font-mono text-[11px] text-slate-400">
                              {tx.sender_bank}→{tx.receiver_bank}
                            </td>
                            <td
                              className={`px-3 py-2 text-right font-mono font-semibold ${
                                isOut ? 'text-rose-300' : 'text-emerald-300'
                              }`}
                            >
                              {isOut ? '-' : '+'}
                              {formatCurrency(tx.amount)}
                            </td>
                            <td className="px-3 py-2 text-right">
                              <StatusBadge status={tx.status} />
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              </div>
            </>
          )}
        </div>
      </aside>
    </div>
  );
};
