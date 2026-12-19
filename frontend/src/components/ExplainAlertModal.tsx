import React, { useEffect, useState } from 'react';
import { X, AlertTriangle, CheckCircle2, Info, ShieldAlert, ArrowRight } from 'lucide-react';
import { Link } from 'react-router-dom';
import { api, formatCurrency, formatDateTime } from '../services/api';
import { RiskBadge, StatusBadge } from './RiskBadge';

interface ExplainAlertModalProps {
  alertId?: string | null;
  accountId?: string | null;
  onClose: () => void;
}

export const ExplainAlertModal: React.FC<ExplainAlertModalProps> = ({
  alertId,
  accountId,
  onClose,
}) => {
  const [data, setData] = useState<any | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!alertId && !accountId) {
      setData(null);
      return;
    }
    setLoading(true);
    setError(null);
    const promise = alertId
      ? api.explainAlert(alertId)
      : api.explainAccount(accountId!);
    promise
      .then(setData)
      .catch((err) => setError(err.message))
      .finally(() => setLoading(false));
  }, [alertId, accountId]);

  if (!alertId && !accountId) return null;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
      <div className="absolute inset-0 bg-slate-900/40 backdrop-blur-[2px]" onClick={onClose} />
      <div className="relative z-10 flex max-h-[90vh] w-full max-w-3xl flex-col overflow-hidden rounded-lg border border-slate-200 bg-white shadow-2xl">
        {/* Header */}
        <div className="flex items-start justify-between border-b border-slate-200 bg-slate-50 px-6 py-4">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <span className="inline-flex items-center gap-1 rounded border border-blue-200 bg-blue-50 px-2 py-0.5 text-[11px] font-semibold text-blue-700">
                <ShieldAlert className="h-3 w-3" /> Explain This Alert
              </span>
              {data?.alert_id && (
                <span className="font-mono text-xs text-slate-500">{data.alert_id}</span>
              )}
              {data && <RiskBadge category={data.risk_category} score={data.risk_score} />}
            </div>
            <h2 className="mt-1.5 text-lg font-bold text-slate-900">
              {data ? `${data.account_id} — ${data.account_name}` : 'Loading alert explanation...'}
            </h2>
            {data && (
              <p className="text-xs text-slate-500">
                {data.bank_name} ({data.bank_code}) · Engine {data.engine_version} · Thresholds:
                Medium ≥ {data.thresholds.medium_risk}, High ≥ {data.thresholds.high_risk}
              </p>
            )}
          </div>
          <button
            onClick={onClose}
            className="rounded-md p-1.5 text-slate-500 hover:bg-slate-200/70 hover:text-slate-900"
            aria-label="Close"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        {/* Body */}
        <div className="flex-1 overflow-y-auto px-6 py-5 space-y-5 text-sm">
          {loading && (
            <div className="flex items-center justify-center py-12">
              <div className="h-7 w-7 animate-spin rounded-full border-2 border-slate-200 border-t-blue-600" />
            </div>
          )}
          {error && (
            <div className="rounded-md border border-red-200 bg-red-50 p-3 text-sm text-red-700">
              {error}
            </div>
          )}
          {!loading && data && (
            <>
              {/* A. Why Was This Account Flagged? */}
              <div className="rounded-lg border border-blue-200 bg-blue-50/70 p-4">
                <p className="text-xs font-semibold uppercase tracking-wider text-blue-800">
                  A. Why was this account flagged?
                </p>
                <p className="mt-1 text-sm leading-relaxed text-slate-800">
                  {data.why_flagged_summary}
                </p>
              </div>

              {/* D. Risk Score Breakdown */}
              <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                <div className="rounded-md border border-slate-200 bg-white p-3">
                  <p className="text-[11px] font-medium text-slate-500">Alert Score</p>
                  <p className="mt-0.5 font-mono text-2xl font-bold text-slate-900">
                    {data.risk_score.toFixed(1)}
                    <span className="text-xs font-normal text-slate-400">/100</span>
                  </p>
                </div>
                <div className="rounded-md border border-slate-200 bg-white p-3">
                  <p className="text-[11px] font-medium text-slate-500">Rules Score</p>
                  <p className="mt-0.5 font-mono text-2xl font-bold text-blue-700">
                    {data.rule_score.toFixed(1)}
                  </p>
                </div>
                <div className="rounded-md border border-slate-200 bg-white p-3">
                  <p className="text-[11px] font-medium text-slate-500">Supervised ML</p>
                  <p className="mt-0.5 font-mono text-2xl font-bold text-emerald-700">
                    {(data.ml_score ?? 0).toFixed(1)}
                  </p>
                </div>
                <div className="rounded-md border border-slate-200 bg-white p-3">
                  <p className="text-[11px] font-medium text-slate-500">Combined (60/40)</p>
                  <p className="mt-0.5 font-mono text-2xl font-bold text-slate-800">
                    {(data.combined_score ?? data.risk_score).toFixed(1)}
                  </p>
                </div>
              </div>
              {data.recommended_checks && data.recommended_checks.length > 0 && (
                <div className="rounded-md border border-slate-200 bg-slate-50 p-3 text-xs">
                  <p className="font-semibold text-slate-800 mb-1">Recommended Investigation Checks:</p>
                  <ul className="list-disc pl-4 space-y-0.5 text-slate-600">
                    {data.recommended_checks.map((chk: string, idx: number) => (
                      <li key={idx}>{chk}</li>
                    ))}
                  </ul>
                </div>
              )}

              {/* B. Detection Signals Checklist */}
              <div>
                <h3 className="mb-2 text-xs font-semibold uppercase tracking-wider text-slate-500">
                  B. Detection Signals
                </h3>
                <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                  {data.detection_signals.map((sig: any) => (
                    <div
                      key={sig.code}
                      className={`flex items-center justify-between rounded-md border px-3 py-2 text-xs ${
                        sig.triggered
                          ? 'border-red-200 bg-red-50/70 text-red-900'
                          : 'border-slate-200 bg-slate-50 text-slate-500'
                      }`}
                    >
                      <span className="flex items-center gap-2 font-medium">
                        {sig.triggered ? (
                          <AlertTriangle className="h-3.5 w-3.5 text-red-600" />
                        ) : (
                          <CheckCircle2 className="h-3.5 w-3.5 text-slate-400" />
                        )}
                        {sig.label}
                      </span>
                      <span className="font-mono text-[10px]">
                        {sig.triggered ? 'TRIGGERED' : 'Clear'}
                      </span>
                    </div>
                  ))}
                </div>
              </div>

              {/* E. Feature Contributions & Why It Matters */}
              <div>
                <h3 className="mb-2 text-xs font-semibold uppercase tracking-wider text-slate-500">
                  C. Feature Contributions &amp; Why It Matters
                </h3>
                {data.feature_contributions.length === 0 ? (
                  <p className="rounded-md border border-slate-200 bg-slate-50 p-3 text-xs text-slate-600">
                    No suspicious rules triggered for this account.
                  </p>
                ) : (
                  <div className="space-y-2">
                    {data.feature_contributions.map((f: any, idx: number) => (
                      <div key={idx} className="rounded-md border border-slate-200 bg-white p-3">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <span className="text-xs font-semibold text-slate-900">
                            {f.label}{' '}
                            <span className="font-mono text-[10px] font-normal text-slate-500">
                              ({f.code})
                            </span>
                          </span>
                          {f.weight > 0 && (
                            <span className="rounded bg-blue-50 px-1.5 py-0.5 font-mono text-[11px] font-semibold text-blue-700">
                              +{f.weight} pts
                            </span>
                          )}
                        </div>
                        <p className="mt-1 text-xs text-slate-700">{f.detail}</p>
                        <p className="mt-1 text-[11px] text-slate-500">
                          <strong>Why it matters:</strong> {f.why_it_matters}
                        </p>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              {/* D. Actual Evidence Transactions */}
              <div>
                <h3 className="mb-2 text-xs font-semibold uppercase tracking-wider text-slate-500">
                  D. Evidence Transactions (Actual Stored Records)
                </h3>
                <div className="overflow-x-auto rounded-md border border-slate-200">
                  <table className="w-full text-left text-xs">
                    <thead className="bg-slate-50 text-[10px] font-semibold uppercase tracking-wider text-slate-500">
                      <tr>
                        <th className="px-3 py-2">TXN ID / Time</th>
                        <th className="px-3 py-2">Sender → Receiver</th>
                        <th className="px-3 py-2 text-right">Amount</th>
                        <th className="px-3 py-2">Feature</th>
                        <th className="px-3 py-2">Status</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {data.evidence_transactions.map((t: any) => (
                        <tr key={t.transaction_id} className="hover:bg-slate-50">
                          <td className="px-3 py-2 whitespace-nowrap">
                            <p className="font-mono font-medium text-blue-700">{t.transaction_id}</p>
                            <p className="text-[10px] text-slate-500">{formatDateTime(t.timestamp)}</p>
                          </td>
                          <td className="px-3 py-2 whitespace-nowrap font-mono text-[11px] text-slate-700">
                            {t.sender_account} ({t.sender_bank}) → {t.receiver_account} ({t.receiver_bank})
                          </td>
                          <td className="px-3 py-2 text-right font-mono font-semibold text-slate-900 whitespace-nowrap">
                            {formatCurrency(t.amount)}
                          </td>
                          <td className="px-3 py-2 font-mono text-[10px] text-slate-600">
                            {t.relevant_feature}
                          </td>
                          <td className="px-3 py-2">
                            <StatusBadge status={t.status} />
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>

              {/* F. Limitations */}
              <div className="flex items-start gap-2 rounded-md border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900">
                <Info className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" />
                <span>
                  <strong>Limitations:</strong> {data.limitations}
                </span>
              </div>
            </>
          )}
        </div>

        {/* Footer */}
        {data && (
          <div className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-200 bg-slate-50 px-6 py-3">
            <Link
              to={`/network?account=${data.account_id}`}
              onClick={onClose}
              className="fg-btn-secondary text-xs"
            >
              Trace Money Flow
            </Link>
            <div className="flex items-center gap-2">
              <button onClick={onClose} className="fg-btn-secondary text-xs">
                Close
              </button>
              <Link
                to={`/accounts/${data.account_id}`}
                onClick={onClose}
                className="fg-btn-primary text-xs"
              >
                Open Account Details <ArrowRight className="h-3.5 w-3.5" />
              </Link>
            </div>
          </div>
        )}
      </div>
    </div>
  );
};
