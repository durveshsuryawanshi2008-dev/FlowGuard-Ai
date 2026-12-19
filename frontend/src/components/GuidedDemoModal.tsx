import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  X,
  ChevronRight,
  ChevronLeft,
  ShieldAlert,
  Store,
  CheckCircle2,
  Info,
  Play,
  Briefcase,
  FileSearch,
  Network,
  UserCheck,
  Building2,
} from 'lucide-react';
import { api, formatCurrency, formatDateTime } from '../services/api';
import { RiskBadge } from './RiskBadge';

interface GuidedDemoModalProps {
  open: boolean;
  onClose: () => void;
}

export const GuidedDemoModal: React.FC<GuidedDemoModalProps> = ({ open, onClose }) => {
  const [data, setData] = useState<any | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [stepIdx, setStepIdx] = useState(0);

  useEffect(() => {
    if (!open) return;
    setLoading(true);
    setError(null);
    setStepIdx(0);
    api
      .getGuidedDemo()
      .then(setData)
      .catch((err) => setError(err.message))
      .finally(() => setLoading(false));
  }, [open]);

  if (!open) return null;

  const steps: any[] = data?.steps || [];
  const cur = steps[stepIdx];

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
      <div className="absolute inset-0 bg-slate-900/50 backdrop-blur-[1px]" onClick={onClose} />
      <div className="relative z-10 flex max-h-[92vh] w-full max-w-3xl flex-col overflow-hidden rounded-xl border border-slate-200 bg-white shadow-2xl">
        <div className="flex items-start justify-between border-b border-slate-200 bg-slate-50 px-5 py-4">
          <div>
            <div className="flex items-center gap-2">
              <span className="rounded-full border border-blue-200 bg-blue-50 px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-blue-700">
                Demo Mode · 9-Step Judging Walkthrough
              </span>
              <span className="text-[11px] text-slate-500">Read-only · Zero data modified</span>
            </div>
            <h2 className="mt-1 text-base font-bold text-slate-900">
              FlowGuard AI — Detect the Network. Trace the Money. Explain the Risk.
            </h2>
          </div>
          <button onClick={onClose} className="rounded-md p-1 text-slate-400 hover:bg-slate-200/60 hover:text-slate-700" aria-label="Exit demo">
            <X className="h-5 w-5" />
          </button>
        </div>

        {steps.length > 0 && (
          <div className="flex items-center gap-1.5 overflow-x-auto border-b border-slate-200 bg-white px-5 py-2 text-[10px]">
            {steps.map((s, idx) => (
              <button
                key={s.id}
                onClick={() => setStepIdx(idx)}
                className={`shrink-0 rounded-full border px-2 py-1 font-medium transition ${
                  idx === stepIdx
                    ? 'border-blue-600 bg-blue-600 text-white'
                    : idx < stepIdx
                      ? 'border-emerald-200 bg-emerald-50 text-emerald-700'
                      : 'border-slate-200 bg-slate-50 text-slate-600 hover:bg-slate-100'
                }`}
              >
                {s.title}
              </button>
            ))}
          </div>
        )}

        <div className="flex-1 overflow-y-auto px-5 py-4 text-xs text-slate-700 space-y-4">
          {loading ? (
            <div className="py-16 text-center text-slate-500">Preparing deterministic live demo...</div>
          ) : error ? (
            <div className="rounded-md border border-red-200 bg-red-50 p-4 text-red-700">{error}</div>
          ) : !data || !cur ? null : (
            <>
              <div className="flex items-start justify-between gap-3">
                <div>
                  <h3 className="text-sm font-bold text-slate-900">{cur.title}</h3>
                  <p className="text-slate-500">{cur.subtitle}</p>
                </div>
                <span className="rounded border border-amber-200 bg-amber-50 px-2 py-0.5 text-[10px] font-semibold text-amber-800">
                  SYNTHETIC DEMO
                </span>
              </div>

              {cur.id === 'intro' && (
                <div className="space-y-3">
                  <div className="rounded-lg border border-blue-200 bg-blue-50/70 p-4 space-y-2">
                    <p className="text-sm font-bold text-slate-900">Why Cross-Bank Mule Networks Evade Single Banks</p>
                    <p className="text-slate-700">
                      Suspicious funds hop across multiple banks so no single institution sees the full trail. At the same time, busy legitimate retail merchants generate high transaction volume and often trigger false positives.
                    </p>
                    <p className="text-slate-700">
                      <strong>FlowGuard AI</strong> connects cross-bank flows, scores explainable graph signals, protects legitimate businesses, and equips human investigators with verifiable evidence.
                    </p>
                  </div>
                </div>
              )}

              {cur.id === 'transactions' && (
                <div className="space-y-3">
                  <div className="grid grid-cols-3 gap-3 text-center">
                    <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
                      <Building2 className="mx-auto mb-1 h-4 w-4 text-blue-600" />
                      <p className="font-mono text-lg font-bold text-slate-900">{data.environment_stats?.banks_count ?? 10}</p>
                      <p className="text-[10px] text-slate-500">Fictional INR Banks</p>
                    </div>
                    <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
                      <p className="font-mono text-lg font-bold text-slate-900 mt-5">{(data.environment_stats?.accounts_count ?? 0).toLocaleString()}</p>
                      <p className="text-[10px] text-slate-500">Monitored Accounts</p>
                    </div>
                    <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
                      <p className="font-mono text-lg font-bold text-slate-900 mt-5">{(data.environment_stats?.transactions_count ?? 0).toLocaleString()}</p>
                      <p className="text-[10px] text-slate-500">Analysed Transactions</p>
                    </div>
                  </div>
                  <p className="text-[11px] text-slate-600">
                    Combines reproducible synthetic banking activity (90 days, INR) with an Apache-2.0 licensed IBM AMLSim sample. All composite identities use <span className="font-mono">BANK_CODE::ACCOUNT_ID</span>.
                  </p>
                  <Link to="/transactions" onClick={onClose} className="fg-btn-secondary inline-flex text-xs">
                    Open Transaction Monitoring
                  </Link>
                </div>
              )}

              {cur.id === 'alert' && (
                <div className="space-y-3">
                  <div className="rounded-lg border border-red-200 bg-red-50/70 p-4 flex flex-wrap items-center justify-between gap-3">
                    <div className="flex items-center gap-3">
                      <ShieldAlert className="h-7 w-7 text-red-600 shrink-0" />
                      <div>
                        <p className="font-mono text-sm font-bold text-slate-900">
                          {data.alert.alert_id} · {data.alert.account_id}
                        </p>
                        <p className="text-slate-600">
                          {data.alert.account_name} · Bank <strong>{data.alert.bank_code}</strong> · {data.alert.account_type}
                        </p>
                      </div>
                    </div>
                    <RiskBadge category={data.alert.risk_category} score={data.alert.risk_score} />
                  </div>
                  <p className="rounded-md border border-slate-200 bg-slate-50 p-3">
                    <strong>Primary Signal:</strong> {data.alert.primary_reason}. Risk indicators prioritize human review — never proof of criminal activity.
                  </p>
                </div>
              )}

              {cur.id === 'explanation' && (
                <div className="space-y-3">
                  <div className="rounded-md border border-blue-200 bg-blue-50 p-3 text-slate-900">
                    <strong>Why Flagged:</strong> {data.explanation.why_flagged_summary}
                  </div>
                  <div className="space-y-1.5">
                    {(data.explanation.feature_contributions || []).map((f: any) => (
                      <div key={f.code} className="rounded-md border border-slate-200 p-2.5 flex items-start justify-between gap-3">
                        <div>
                          <p className="font-semibold text-slate-900">{f.label}</p>
                          <p className="text-[11px] text-slate-600">{f.detail}</p>
                        </div>
                        <span className="shrink-0 rounded bg-slate-100 px-2 py-0.5 font-mono text-[11px] font-bold text-slate-800">+{f.weight}</span>
                      </div>
                    ))}
                  </div>
                  <div className="overflow-x-auto rounded-md border border-slate-200">
                    <table className="w-full text-left text-[10px]">
                      <thead className="bg-slate-50 uppercase text-slate-500">
                        <tr><th className="px-2.5 py-1.5">Tx ID</th><th className="px-2.5 py-1.5">Route</th><th className="px-2.5 py-1.5 text-right">Amount</th><th className="px-2.5 py-1.5">Time (IST)</th></tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100">
                        {(data.evidence_transactions || []).slice(0, 5).map((t: any) => (
                          <tr key={t.transaction_id}>
                            <td className="px-2.5 py-1.5 font-mono text-blue-700">{t.transaction_id}</td>
                            <td className="px-2.5 py-1.5 font-mono">{t.sender_account} ({t.sender_bank}) → {t.receiver_account} ({t.receiver_bank})</td>
                            <td className="px-2.5 py-1.5 text-right font-mono font-semibold">{formatCurrency(t.amount)}</td>
                            <td className="px-2.5 py-1.5 text-slate-500">{formatDateTime(t.timestamp)}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              )}

              {cur.id === 'account' && (
                <div className="space-y-3">
                  <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                    {[
                      { l: 'Calculated Balance', v: formatCurrency(data.account_summary.current_balance) },
                      { l: 'Total Received', v: formatCurrency(data.account_summary.total_in) },
                      { l: 'Total Sent', v: formatCurrency(data.account_summary.total_out) },
                      { l: 'Transactions', v: `${data.account_summary.tx_count} (${data.account_summary.in_count} in / ${data.account_summary.out_count} out)` },
                    ].map((k) => (
                      <div key={k.l} className="rounded-lg border border-slate-200 bg-slate-50 p-3">
                        <p className="text-[10px] uppercase text-slate-500">{k.l}</p>
                        <p className="mt-1 font-mono text-xs font-bold text-slate-900">{k.v}</p>
                      </div>
                    ))}
                  </div>
                  <Link to={`/accounts/${data.alert.account_id}`} onClick={onClose} className="fg-btn-primary inline-flex text-xs">
                    <UserCheck className="h-3.5 w-3.5" /> Open Account 360 Intelligence
                  </Link>
                </div>
              )}

              {cur.id === 'network' && (
                <div className="space-y-3">
                  {data.cluster && (
                    <div className="rounded-lg border border-blue-200 bg-blue-50/60 p-4 space-y-1.5">
                      <p className="font-mono font-bold text-blue-800">{data.cluster.cluster_id} — {data.cluster.cluster_name}</p>
                      <p className="text-slate-700">{data.cluster.account_count} accounts across {(data.cluster.banks_involved || []).join(', ')} · Volume {formatCurrency(data.cluster.total_volume)}</p>
                      <p className="text-[11px] text-slate-600">{data.cluster.summary}</p>
                    </div>
                  )}
                  <p className="rounded-md border border-slate-200 bg-slate-50 p-3 text-[11px] text-slate-600">
                    Connected accounts ≠ potentially coordinated network ≠ verified common ownership. Pooled transfers are labelled <strong>Possible Flow Relationship</strong>.
                  </p>
                  <Link
                    to={data.cluster ? `/network?cluster=${data.cluster.cluster_id}&playback=1` : `/network?account=${data.alert.account_id}`}
                    onClick={onClose}
                    className="fg-btn-primary inline-flex text-xs"
                  >
                    <Network className="h-3.5 w-3.5" /> Launch Chronological Network Playback
                  </Link>
                </div>
              )}

              {cur.id === 'investigation' && (
                <div className="space-y-3">
                  <p className="rounded-md border border-slate-200 bg-slate-50 p-3">
                    Investigators manage cases with an <strong>append-only audit trail</strong> (recording before/after values, IST timestamps, and demo actor IDs), permanent notes, explicit simulated recovery tracking (defaulting to <strong>₹0</strong>), and downloadable <strong>Evidence PDF &amp; CSV</strong> dossiers.
                  </p>
                  <p className="text-[11px] text-slate-500">
                    Demo mode never creates duplicate cases automatically. Click below to inspect or open cases safely.
                  </p>
                  <Link to="/investigations" onClick={onClose} className="fg-btn-primary inline-flex text-xs">
                    <Briefcase className="h-3.5 w-3.5" /> Open Investigator Workspace
                  </Link>
                </div>
              )}

              {cur.id === 'merchant' && data.merchant_counter_example && (
                <div className="space-y-3">
                  <div className="rounded-lg border border-emerald-200 bg-emerald-50/70 p-4 flex flex-wrap items-center justify-between gap-3">
                    <div className="flex items-center gap-3">
                      <Store className="h-7 w-7 text-emerald-700 shrink-0" />
                      <div>
                        <p className="font-mono text-sm font-bold text-slate-900">
                          {data.merchant_counter_example.account_id} — {data.merchant_counter_example.account_name}
                        </p>
                        <p className="text-slate-600">
                          Bank {data.merchant_counter_example.bank_code} · {data.merchant_counter_example.tx_count} transactions · {formatCurrency(data.merchant_counter_example.total_inflow)} inflow
                        </p>
                      </div>
                    </div>
                    <span className="inline-flex items-center gap-1 rounded-full border border-emerald-300 bg-white px-2.5 py-1 text-[11px] font-semibold text-emerald-700">
                      <CheckCircle2 className="h-3.5 w-3.5" /> Low Risk ({data.merchant_counter_example.risk_score.toFixed(1)})
                    </span>
                  </div>
                  <p className="rounded-md border border-slate-200 bg-slate-50 p-3 flex items-start gap-2">
                    <Info className="h-4 w-4 shrink-0 text-blue-600 mt-0.5" />
                    <span>{data.merchant_counter_example.protection_note}</span>
                  </p>
                  <div className="flex flex-wrap gap-2">
                    <Link to={`/accounts/${data.merchant_counter_example.account_id}`} onClick={onClose} className="fg-btn-secondary inline-flex text-xs">
                      <FileSearch className="h-3.5 w-3.5" /> Inspect Protected Merchant
                    </Link>
                    <Link to="/suspicious" onClick={onClose} className="fg-btn-secondary inline-flex text-xs">
                      Compare Flagged vs Not Flagged
                    </Link>
                  </div>
                </div>
              )}

              {cur.id === 'conclusion' && (
                <div className="space-y-3">
                  <div className="rounded-lg border border-emerald-200 bg-emerald-50/60 p-4 space-y-1.5 text-slate-800">
                    <p className="font-bold text-emerald-900">Decision-Support Summary</p>
                    <p>
                      FlowGuard AI connects multi-bank transactions, surfaces high-precision suspicious patterns with zero false positives across all tough normal edge cases in the current synthetic benchmark, explains every score with actual transaction evidence, and leaves final decisions to human investigators.
                    </p>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    <Link to="/analytics" onClick={onClose} className="fg-btn-primary text-xs">Open Simulator, Corridors &amp; Drift</Link>
                    <Link to="/reports" onClick={onClose} className="fg-btn-secondary text-xs">Export Reports</Link>
                  </div>
                </div>
              )}
            </>
          )}
        </div>

        <div className="flex items-center justify-between border-t border-slate-200 bg-slate-50 px-5 py-3">
          <button
            onClick={() => setStepIdx((i) => Math.max(0, i - 1))}
            disabled={stepIdx === 0}
            className="fg-btn-secondary py-1.5 text-xs disabled:opacity-40"
          >
            <ChevronLeft className="h-3.5 w-3.5" /> Previous
          </button>
          <span className="font-mono text-[11px] text-slate-500">
            Step {stepIdx + 1} of {Math.max(1, steps.length)}
          </span>
          {stepIdx < steps.length - 1 ? (
            <button onClick={() => setStepIdx((i) => Math.min(steps.length - 1, i + 1))} className="fg-btn-primary py-1.5 text-xs">
              Next Step <ChevronRight className="h-3.5 w-3.5" />
            </button>
          ) : (
            <button onClick={onClose} className="fg-btn-primary py-1.5 text-xs">
              <Play className="h-3.5 w-3.5" /> Exit Demo
            </button>
          )}
        </div>
      </div>
    </div>
  );
};
