import React, { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Search, ShieldAlert, Info, CheckCircle2, Scale, Network, FileSearch } from 'lucide-react';
import { api, formatCurrency, formatDateTime } from '../services/api';
import { RiskBadge, StatusBadge } from '../components/RiskBadge';
import { EmptyState, LoadingSpinner } from '../components/EmptyState';
import { ExplainAlertModal } from '../components/ExplainAlertModal';

const PRIORITY_STYLE: Record<string, string> = {
  Critical: 'border-red-300 bg-red-50 text-red-800',
  High: 'border-orange-300 bg-orange-50 text-orange-800',
  Medium: 'border-amber-300 bg-amber-50 text-amber-800',
  Low: 'border-emerald-300 bg-emerald-50 text-emerald-800',
};

export const SuspiciousAccountsPage: React.FC = () => {
  const navigate = useNavigate();
  const [view, setView] = useState<'queue' | 'comparison'>('queue');

  // Intelligent Alert Priority Queue (Feature 6)
  const [items, setItems] = useState<any[]>([]);
  const [prioCounts, setPrioCounts] = useState<Record<string, number>>({});
  const [priority, setPriority] = useState('all');
  const [statusFilter, setStatusFilter] = useState('all');
  const [sortBy, setSortBy] = useState('risk_score');
  const [search, setSearch] = useState('');
  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [bulkMsg, setBulkMsg] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [explainAlertId, setExplainAlertId] = useState<string | null>(null);

  // Normal vs Suspicious Behaviour Comparison (Feature 9)
  const [compData, setCompData] = useState<any | null>(null);

  const loadQueue = () => {
    setLoading(true);
    setError(null);
    api
      .getAlertQueue({
        priority,
        status: statusFilter,
        sort_by: sortBy,
        sort_dir: 'desc',
        search: search.trim() || undefined,
      })
      .then((res) => {
        setItems(res.items || []);
        setPrioCounts(res.priority_counts || {});
      })
      .catch((err) => setError(err.message))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    if (view === 'queue') {
      const t = setTimeout(loadQueue, 150);
      return () => clearTimeout(t);
    }
    setLoading(true);
    api
      .getBehaviourComparison()
      .then(setCompData)
      .catch((err) => setError(err.message))
      .finally(() => setLoading(false));
  }, [view, priority, statusFilter, sortBy, search]);

  const toggleSelect = (id: string) => {
    setSelectedIds((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]));
  };

  const handleBulk = (newStatus: string) => {
    if (selectedIds.length === 0) return;
    api
      .bulkUpdateAlerts(selectedIds, newStatus)
      .then((res) => {
        setBulkMsg(`Updated ${res.updated_count} alert(s) to '${res.status}'. ${res.note}`);
        setSelectedIds([]);
        loadQueue();
      })
      .catch((err) => setError(err.message));
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="inline-flex rounded-md border border-slate-200 bg-slate-100 p-0.5 text-xs">
          <button
            onClick={() => setView('queue')}
            className={`inline-flex items-center gap-1.5 rounded px-3 py-1.5 font-medium transition ${
              view === 'queue' ? 'bg-white text-blue-700 shadow-sm' : 'text-slate-600'
            }`}
          >
            <ShieldAlert className="h-3.5 w-3.5" /> Alert Priority Queue
          </button>
          <button
            onClick={() => setView('comparison')}
            className={`inline-flex items-center gap-1.5 rounded px-3 py-1.5 font-medium transition ${
              view === 'comparison' ? 'bg-white text-blue-700 shadow-sm' : 'text-slate-600'
            }`}
          >
            <Scale className="h-3.5 w-3.5" /> Why Flagged vs Not Flagged
          </button>
        </div>

        {view === 'queue' && (
          <div className="flex flex-wrap gap-1.5 text-[11px]">
            {['Critical', 'High', 'Medium', 'Low'].map((p) => (
              <button
                key={p}
                onClick={() => setPriority((cur) => (cur === p ? 'all' : p))}
                className={`rounded-full border px-2.5 py-0.5 font-semibold ${PRIORITY_STYLE[p]} ${
                  priority === p ? 'ring-2 ring-blue-300' : 'opacity-85 hover:opacity-100'
                }`}
              >
                {p}: {prioCounts[p] ?? 0}
              </button>
            ))}
          </div>
        )}
      </div>

      <div className="flex items-start gap-2 rounded-md border border-blue-200 bg-blue-50 px-3.5 py-2 text-xs text-blue-900">
        <Info className="mt-0.5 h-3.5 w-3.5 shrink-0 text-blue-600" />
        <span>
          <strong>Risk indicators support human review — not proof of criminal activity.</strong>{' '}
          FlowGuard AI never automatically freezes accounts or blocks transactions.
        </span>
      </div>

      {view === 'queue' ? (
        <>
          <div className="fg-panel flex flex-wrap items-center gap-2.5 p-3.5 text-xs">
            <div className="relative min-w-[200px] flex-1">
              <Search className="pointer-events-none absolute left-2.5 top-2 h-3.5 w-3.5 text-slate-400" />
              <input
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Search alert ID, account, or reason..."
                className="fg-input w-full py-1.5 pl-8 text-xs"
              />
            </div>
            <select value={priority} onChange={(e) => setPriority(e.target.value)} className="fg-select py-1.5 text-xs">
              <option value="all">All Priorities</option>
              <option value="Critical">Critical (≥80)</option>
              <option value="High">High (68–79)</option>
              <option value="Medium">Medium (38–67)</option>
              <option value="Low">Low (&lt;38)</option>
            </select>
            <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)} className="fg-select py-1.5 text-xs">
              <option value="all">All Statuses</option>
              <option value="open">Open</option>
              <option value="reviewing">Under Review</option>
              <option value="escalated">Escalated</option>
              <option value="resolved">Resolved</option>
              <option value="dismissed">Dismissed</option>
            </select>
            <select value={sortBy} onChange={(e) => setSortBy(e.target.value)} className="fg-select py-1.5 text-xs">
              <option value="risk_score">Sort: Risk Score</option>
              <option value="recency">Sort: Alert Recency</option>
              <option value="network_size">Sort: Network Size</option>
              <option value="evidence_strength">Sort: Evidence Strength</option>
              <option value="banks_count">Sort: Involved Banks</option>
            </select>
          </div>

          {selectedIds.length > 0 && (
            <div className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-blue-200 bg-blue-50 px-4 py-2 text-xs text-blue-900">
              <span><strong>{selectedIds.length}</strong> alert(s) selected — administrative status only:</span>
              <div className="flex flex-wrap gap-1.5">
                <button onClick={() => handleBulk('reviewing')} className="fg-btn-secondary py-1 text-[11px]">Mark Reviewing</button>
                <button onClick={() => handleBulk('escalated')} className="fg-btn-secondary py-1 text-[11px]">Escalate</button>
                <button onClick={() => handleBulk('dismissed')} className="fg-btn-secondary py-1 text-[11px]">Dismiss</button>
                <button onClick={() => setSelectedIds([])} className="text-[11px] text-slate-600 hover:underline px-1">Clear</button>
              </div>
            </div>
          )}

          {bulkMsg && (
            <div className="flex items-center gap-2 rounded-md border border-emerald-200 bg-emerald-50 px-3.5 py-2 text-xs text-emerald-800">
              <CheckCircle2 className="h-4 w-4 text-emerald-600" /> {bulkMsg}
            </div>
          )}

          {loading && items.length === 0 ? (
            <LoadingSpinner label="Loading alert priority queue..." />
          ) : error ? (
            <EmptyState error={error} onRetry={loadQueue} />
          ) : (
            <div className="fg-panel overflow-hidden">
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-slate-200 bg-slate-50 text-[10px] font-semibold uppercase text-slate-500">
                    <tr>
                      <th className="px-3 py-2.5 w-8">
                        <input
                          type="checkbox"
                          checked={items.length > 0 && selectedIds.length === items.length}
                          onChange={(e) => setSelectedIds(e.target.checked ? items.map((x) => x.alert_id) : [])}
                        />
                      </th>
                      <th className="px-3 py-2.5">Alert / Account</th>
                      <th className="px-3 py-2.5">Priority / Risk</th>
                      <th className="px-3 py-2.5">Detection Reason &amp; Next Step</th>
                      <th className="px-3 py-2.5 text-right">Net / Banks</th>
                      <th className="px-3 py-2.5">Last Activity (IST)</th>
                      <th className="px-3 py-2.5">Status</th>
                      <th className="px-3 py-2.5 text-right">Actions</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {items.length === 0 ? (
                      <tr><td colSpan={8} className="px-4 py-12 text-center text-slate-500">No alerts match these filters.</td></tr>
                    ) : (
                      items.map((a) => (
                        <tr key={a.alert_id} className="hover:bg-slate-50">
                          <td className="px-3 py-2.5">
                            <input type="checkbox" checked={selectedIds.includes(a.alert_id)} onChange={() => toggleSelect(a.alert_id)} />
                          </td>
                          <td className="px-3 py-2.5 whitespace-nowrap">
                            <p className="font-mono text-[10px] text-slate-500">{a.alert_id}</p>
                            <button onClick={() => navigate(`/accounts/${a.account_id}`)} className="font-mono font-bold text-blue-700 hover:underline">
                              {a.account_id}
                            </button>{' '}
                            <span className="text-[10px] text-slate-500">{a.bank_code}</span>
                          </td>
                          <td className="px-3 py-2.5 whitespace-nowrap">
                            <span className={`inline-block rounded-full border px-2 py-0.5 text-[10px] font-bold mb-1 ${PRIORITY_STYLE[a.priority]}`}>
                              {a.priority}
                            </span>
                            <div><RiskBadge category={a.risk_category} score={a.risk_score} /></div>
                          </td>
                          <td className="px-3 py-2.5 max-w-xs">
                            <p className="font-medium text-slate-900">{a.primary_reason}</p>
                            <p className="mt-0.5 text-[10px] text-slate-500">{a.recommended_next_step}</p>
                            <p className="mt-0.5 font-mono text-[9px] text-slate-400">{a.source_engine}</p>
                          </td>
                          <td className="px-3 py-2.5 text-right font-mono whitespace-nowrap text-slate-700">
                            {a.network_size} acct · {a.banks_involved} bnk
                          </td>
                          <td className="px-3 py-2.5 text-[11px] text-slate-500 whitespace-nowrap">
                            {a.last_tx_at ? formatDateTime(a.last_tx_at) : '—'}
                          </td>
                          <td className="px-3 py-2.5"><StatusBadge status={a.status} /></td>
                          <td className="px-3 py-2.5 text-right whitespace-nowrap">
                            <div className="inline-flex gap-1.5">
                              <button onClick={() => setExplainAlertId(a.alert_id)} className="rounded border border-blue-200 bg-blue-50 px-2 py-1 text-[10px] font-semibold text-blue-700 hover:bg-blue-100">
                                <FileSearch className="inline h-3 w-3 mr-0.5" /> Explain
                              </button>
                              <button
                                onClick={() => navigate(a.cluster_id ? `/network?cluster=${a.cluster_id}&playback=1` : `/network?account=${a.account_id}`)}
                                className="rounded border border-slate-200 bg-white px-2 py-1 text-[10px] font-medium text-slate-700 hover:bg-slate-50"
                              >
                                <Network className="inline h-3 w-3 mr-0.5" /> Flow
                              </button>
                            </div>
                          </td>
                        </tr>
                      ))
                    )}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </>
      ) : loading || !compData ? (
        <LoadingSpinner label="Loading side-by-side behaviour comparison..." />
      ) : (
        <div className="space-y-5">
          <div className="fg-panel p-4 text-xs text-slate-700">
            <strong>Why Two Similar Accounts Can Receive Different Risk Assessments:</strong>{' '}
            {compData.comparison_note}
          </div>
          <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
            {/* Legitimate Column */}
            <div className="space-y-3">
              <h3 className="text-sm font-bold text-emerald-800 flex items-center gap-1.5">
                <CheckCircle2 className="h-4 w-4 text-emerald-600" /> Why These Were NOT Flagged ({compData.legitimate_examples.length} Legitimate Cases)
              </h3>
              {compData.legitimate_examples.map((ex: any) => (
                <div key={ex.account_id} className="fg-panel p-4 border-l-4 border-l-emerald-500 space-y-2 text-xs">
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <p className="font-semibold text-slate-900">{ex.title}</p>
                      <button onClick={() => navigate(`/accounts/${ex.account_id}`)} className="font-mono text-[11px] font-bold text-blue-700 hover:underline">
                        {ex.account_id}
                      </button>{' '}
                      <span className="text-slate-500">· {ex.bank_code} · {ex.account_type}</span>
                    </div>
                    <RiskBadge category={ex.risk_category} score={ex.risk_score} />
                  </div>
                  <p className="text-slate-600">{ex.explanation}</p>
                  <p className="font-mono text-[11px] text-slate-700">
                    In: {formatCurrency(ex.incoming_value, true)} ({ex.incoming_count}) · Out: {formatCurrency(ex.outgoing_value, true)} ({ex.outgoing_count}) · {ex.counterparties} peers
                  </p>
                  <div className="text-[10px] text-slate-500">
                    Absent signals: {ex.signals_absent.join(', ')}
                  </div>
                </div>
              ))}
            </div>

            {/* Suspicious Column */}
            <div className="space-y-3">
              <h3 className="text-sm font-bold text-red-800 flex items-center gap-1.5">
                <ShieldAlert className="h-4 w-4 text-red-600" /> Why These WERE Flagged ({compData.suspicious_examples.length} Suspicious Synthetic Cases)
              </h3>
              {compData.suspicious_examples.map((ex: any) => (
                <div key={ex.account_id} className="fg-panel p-4 border-l-4 border-l-red-500 space-y-2 text-xs">
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <p className="font-semibold text-slate-900">{ex.title}</p>
                      <button onClick={() => navigate(`/accounts/${ex.account_id}`)} className="font-mono text-[11px] font-bold text-blue-700 hover:underline">
                        {ex.account_id}
                      </button>{' '}
                      <span className="text-slate-500">· {ex.bank_code} · {ex.account_type}</span>
                    </div>
                    <RiskBadge category={ex.risk_category} score={ex.risk_score} />
                  </div>
                  <p className="text-slate-600">{ex.explanation}</p>
                  <p className="font-mono text-[11px] text-slate-700">
                    In: {formatCurrency(ex.incoming_value, true)} ({ex.incoming_count}) · Out: {formatCurrency(ex.outgoing_value, true)} ({ex.outgoing_count}) · {ex.counterparties} peers
                  </p>
                  <div className="flex flex-wrap gap-1">
                    {ex.signals_detected.map((s: string) => (
                      <span key={s} className="rounded bg-red-50 border border-red-200 px-1.5 py-0.5 font-mono text-[9px] text-red-700">{s}</span>
                    ))}
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      <ExplainAlertModal alertId={explainAlertId} onClose={() => setExplainAlertId(null)} />
    </div>
  );
};
