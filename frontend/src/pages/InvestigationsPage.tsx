import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { Briefcase, Plus, Info, Trash2, CheckCircle2, X, MessageSquare, Clock, ShieldAlert, FileDown, Printer, FileSpreadsheet } from 'lucide-react';
import { api, formatCurrency, formatDateTime } from '../services/api';
import type { InvestigationCase } from '../types';
import { RiskBadge, StatusBadge } from '../components/RiskBadge';
import { EmptyState, LoadingSpinner } from '../components/EmptyState';
import { ExplainAlertModal } from '../components/ExplainAlertModal';

export const InvestigationsPage: React.FC = () => {
  const [cases, setCases] = useState<InvestigationCase[]>([]);
  const [summary, setSummary] = useState({
    total_cases: 0,
    open_cases: 0,
    resolved_cases: 0,
    total_under_investigation: 0,
    total_traced: 0,
    total_simulated_frozen: 0,
    total_simulated_recovered: 0,
  });
  const [statusFilter, setStatusFilter] = useState('all');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [activeCaseDetail, setActiveCaseDetail] = useState<any | null>(null);
  const [noteText, setNoteText] = useState('');
  const [noteAuthor, setNoteAuthor] = useState('Investigator Demo-1');
  const [showNew, setShowNew] = useState(false);
  const [explainAccountId, setExplainAccountId] = useState<string | null>(null);

  const [newForm, setNewForm] = useState({
    account_id: '',
    assigned_investigator: 'Investigator Demo-1',
    amount_under_review: '0',
    notes: '',
  });
  const [feedback, setFeedback] = useState<string | null>(null);

  const load = () => {
    setLoading(true);
    setError(null);
    api
      .getCases(statusFilter)
      .then((res) => {
        setCases(res.items);
        setSummary(res.summary);
      })
      .catch((err) => setError(err.message))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    load();
  }, [statusFilter]);

  const openWorkspace = (caseId: string) => {
    api
      .getCaseDetail(caseId)
      .then(setActiveCaseDetail)
      .catch((err) => setError(err.message));
  };

  const handleCreate = () => {
    if (!newForm.account_id.trim()) return;
    api
      .createCase({
        account_id: newForm.account_id.trim(),
        assigned_investigator: newForm.assigned_investigator,
        amount_under_review: Number(newForm.amount_under_review) || 0,
        notes: newForm.notes,
        status: 'open',
      })
      .then((c) => {
        setShowNew(false);
        setNewForm({ account_id: '', assigned_investigator: 'Investigator Demo-1', amount_under_review: '0', notes: '' });
        setFeedback(`Opened case ${c.case_id}. Simulated frozen/recovered default to ₹0.`);
        load();
        openWorkspace(c.case_id);
      })
      .catch((err) => setError(err.message));
  };

  const handleSaveCase = () => {
    if (!activeCaseDetail) return;
    api
      .updateCase(activeCaseDetail.case_id, {
        status: activeCaseDetail.status,
        assigned_investigator: activeCaseDetail.assigned_investigator,
        amount_under_review: Number(activeCaseDetail.amount_under_review) || 0,
        amount_traced: Number(activeCaseDetail.amount_traced) || 0,
        simulated_amount_frozen: Number(activeCaseDetail.simulated_amount_frozen) || 0,
        simulated_amount_recovered: Number(activeCaseDetail.simulated_amount_recovered) || 0,
      })
      .then(() => {
        setFeedback(`Saved outcomes for ${activeCaseDetail.case_id}.`);
        load();
        openWorkspace(activeCaseDetail.case_id);
      })
      .catch((err) => setError(err.message));
  };

  const handleAddNote = () => {
    if (!activeCaseDetail || !noteText.trim()) return;
    api
      .addCaseNote(activeCaseDetail.case_id, { author: noteAuthor, note_text: noteText })
      .then(() => {
        setNoteText('');
        openWorkspace(activeCaseDetail.case_id);
      })
      .catch((err) => setError(err.message));
  };

  const handleDelete = (caseId: string) => {
    if (!window.confirm(`Delete case ${caseId}?`)) return;
    api.deleteCase(caseId).then(() => {
      if (activeCaseDetail?.case_id === caseId) setActiveCaseDetail(null);
      load();
    });
  };

  if (loading && cases.length === 0) return <LoadingSpinner label="Loading investigator workspace..." />;

  return (
    <div className="space-y-5">
      <div className="flex items-start gap-2 rounded-md border border-amber-200 bg-amber-50 px-4 py-2.5 text-xs text-amber-900">
        <Info className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" />
        <span>
          <strong>Simulated Outcomes Only:</strong> FlowGuard AI never automatically claims money
          was frozen or recovered. Values change only when explicitly entered and saved by an investigator.
        </span>
      </div>

      {/* KPI Strip */}
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
        {[
          { label: 'Open Cases', val: summary.open_cases },
          { label: 'Resolved', val: summary.resolved_cases },
          { label: 'Under Investigation', val: formatCurrency(summary.total_under_investigation, true) },
          { label: 'Amount Traced', val: formatCurrency(summary.total_traced, true) },
          { label: 'Simulated Frozen', val: formatCurrency(summary.total_simulated_frozen, true) },
          { label: 'Simulated Recovered', val: formatCurrency(summary.total_simulated_recovered, true) },
        ].map((k) => (
          <div key={k.label} className="fg-panel p-3.5">
            <p className="text-[11px] font-medium text-slate-500">{k.label}</p>
            <p className="mt-1 font-mono text-xl font-bold text-slate-900">{k.val}</p>
          </div>
        ))}
      </div>

      {feedback && (
        <div className="flex items-center gap-2 rounded-md border border-emerald-200 bg-emerald-50 px-3.5 py-2 text-xs text-emerald-800">
          <CheckCircle2 className="h-4 w-4 text-emerald-600" /> {feedback}
        </div>
      )}
      {error && <EmptyState error={error} onRetry={load} />}

      {/* Filter & Create */}
      <div className="fg-panel flex flex-wrap items-center justify-between gap-3 p-3.5">
        <div className="flex flex-wrap gap-1.5 text-xs">
          {['all', 'open', 'under_review', 'escalated', 'resolved', 'dismissed'].map((st) => (
            <button
              key={st}
              onClick={() => setStatusFilter(st)}
              className={`rounded-md border px-2.5 py-1.5 font-medium capitalize ${
                statusFilter === st
                  ? 'border-blue-300 bg-blue-50 text-blue-700'
                  : 'border-slate-200 bg-white text-slate-600 hover:bg-slate-50'
              }`}
            >
              {st.replace('_', ' ')}
            </button>
          ))}
        </div>
        <button onClick={() => setShowNew(true)} className="fg-btn-primary text-xs">
          <Plus className="h-3.5 w-3.5" /> New Case
        </button>
      </div>

      <div className="grid grid-cols-1 gap-5 xl:grid-cols-12">
        {/* Cases List */}
        <div className={`fg-panel overflow-hidden ${activeCaseDetail ? 'xl:col-span-6' : 'xl:col-span-12'}`}>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-200 bg-slate-50 text-[10px] font-semibold uppercase tracking-wider text-slate-500">
                <tr>
                  <th className="px-4 py-2.5">Case / Account</th>
                  <th className="px-4 py-2.5">Status</th>
                  <th className="px-4 py-2.5 text-right">Under Review</th>
                  <th className="px-4 py-2.5 text-right">Sim. Rec.</th>
                  <th className="px-4 py-2.5 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {cases.length === 0 ? (
                  <tr>
                    <td colSpan={5} className="px-4 py-12 text-center text-slate-500">
                      <Briefcase className="mx-auto mb-2 h-6 w-6 text-slate-300" />
                      No cases yet. Click <strong>New Case</strong> or open one from Account Details.
                    </td>
                  </tr>
                ) : (
                  cases.map((c) => (
                    <tr
                      key={c.case_id}
                      onClick={() => openWorkspace(c.case_id)}
                      className={`cursor-pointer hover:bg-slate-50 ${
                        activeCaseDetail?.case_id === c.case_id ? 'bg-blue-50/60' : ''
                      }`}
                    >
                      <td className="px-4 py-3">
                        <p className="font-mono font-bold text-blue-700">{c.case_id}</p>
                        <p className="text-[11px] text-slate-600">{c.account_id} · {c.assigned_investigator}</p>
                      </td>
                      <td className="px-4 py-3"><StatusBadge status={c.status.replace('_', ' ')} /></td>
                      <td className="px-4 py-3 text-right font-mono text-slate-900">{formatCurrency(c.amount_under_review)}</td>
                      <td className="px-4 py-3 text-right font-mono text-emerald-700">{formatCurrency(c.simulated_amount_recovered)}</td>
                      <td className="px-4 py-3 text-right" onClick={(e) => e.stopPropagation()}>
                        <button onClick={() => handleDelete(c.case_id)} className="rounded p-1 text-slate-400 hover:bg-red-50 hover:text-red-600">
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </div>

        {/* Active Case Investigator Workspace */}
        {activeCaseDetail && (
          <div className="fg-panel p-5 space-y-5 xl:col-span-6">
            <div className="flex items-start justify-between border-b border-slate-100 pb-3">
              <div>
                <div className="flex items-center gap-2">
                  <span className="font-mono text-sm font-bold text-blue-700">{activeCaseDetail.case_id}</span>
                  <RiskBadge category={activeCaseDetail.risk_category} score={activeCaseDetail.risk_score} />
                </div>
                <p className="mt-0.5 text-sm font-semibold text-slate-900">
                  {activeCaseDetail.account_id} — {activeCaseDetail.account_name}
                </p>
              </div>
              <button onClick={() => setActiveCaseDetail(null)} className="text-slate-400 hover:text-slate-700">
                <X className="h-4 w-4" />
              </button>
            </div>

            {/* Quick Links */}
            <div className="flex flex-wrap gap-2">
              <button onClick={() => setExplainAccountId(activeCaseDetail.account_id)} className="fg-btn-secondary py-1 text-xs">
                <ShieldAlert className="h-3.5 w-3.5 text-blue-600" /> Explain Alert
              </button>
              <Link to={`/accounts/${activeCaseDetail.account_id}`} className="fg-btn-secondary py-1 text-xs">
                Account Details
              </Link>
              <Link to={`/network?account=${activeCaseDetail.account_id}`} className="fg-btn-secondary py-1 text-xs">
                Trace Money Flow
              </Link>
              <a
                href={api.downloadCasePdfUrl(activeCaseDetail.case_id)}
                download
                className="fg-btn-primary py-1 text-xs"
              >
                <FileDown className="h-3.5 w-3.5" /> Evidence PDF
              </a>
              <a
                href={api.downloadCaseEvidenceCsvUrl(activeCaseDetail.case_id)}
                download
                className="fg-btn-secondary py-1 text-xs"
              >
                <FileSpreadsheet className="h-3.5 w-3.5" /> Evidence CSV
              </a>
              <button
                onClick={() => window.print()}
                className="fg-btn-secondary py-1 text-xs print:hidden"
              >
                <Printer className="h-3.5 w-3.5" /> Print
              </button>
            </div>

            {/* Status & Financial Tracking */}
            <div className="grid grid-cols-2 gap-3 text-xs">
              <div>
                <label className="mb-1 block text-slate-500">Status</label>
                <select
                  value={activeCaseDetail.status}
                  onChange={(e) => setActiveCaseDetail({ ...activeCaseDetail, status: e.target.value })}
                  className="fg-select w-full py-1.5 text-xs"
                >
                  <option value="open">Open</option>
                  <option value="under_review">Under Review</option>
                  <option value="escalated">Escalated</option>
                  <option value="resolved">Resolved</option>
                  <option value="dismissed">Dismissed</option>
                </select>
              </div>
              <div>
                <label className="mb-1 block text-slate-500">Assigned Investigator</label>
                <input
                  value={activeCaseDetail.assigned_investigator}
                  onChange={(e) => setActiveCaseDetail({ ...activeCaseDetail, assigned_investigator: e.target.value })}
                  className="fg-input w-full py-1.5 text-xs"
                />
              </div>
              <div>
                <label className="mb-1 block text-slate-500">Amount Under Investigation (₹)</label>
                <input type="number" value={activeCaseDetail.amount_under_review} onChange={(e) => setActiveCaseDetail({ ...activeCaseDetail, amount_under_review: Number(e.target.value) })} className="fg-input w-full py-1.5 text-xs font-mono" />
              </div>
              <div>
                <label className="mb-1 block text-slate-500">Amount Traced (₹)</label>
                <input type="number" value={activeCaseDetail.amount_traced} onChange={(e) => setActiveCaseDetail({ ...activeCaseDetail, amount_traced: Number(e.target.value) })} className="fg-input w-full py-1.5 text-xs font-mono" />
              </div>
              <div>
                <label className="mb-1 block text-blue-700 font-medium">Simulated Frozen (₹)</label>
                <input type="number" value={activeCaseDetail.simulated_amount_frozen} onChange={(e) => setActiveCaseDetail({ ...activeCaseDetail, simulated_amount_frozen: Number(e.target.value) })} className="fg-input w-full py-1.5 text-xs font-mono" />
              </div>
              <div>
                <label className="mb-1 block text-emerald-700 font-medium">Simulated Recovered (₹)</label>
                <input type="number" value={activeCaseDetail.simulated_amount_recovered} onChange={(e) => setActiveCaseDetail({ ...activeCaseDetail, simulated_amount_recovered: Number(e.target.value) })} className="fg-input w-full py-1.5 text-xs font-mono" />
              </div>
            </div>
            <button onClick={handleSaveCase} className="fg-btn-primary text-xs">
              Save Case &amp; Outcomes
            </button>

            {/* Permanent Investigation Notes */}
            <div className="border-t border-slate-100 pt-4 space-y-2.5">
              <h3 className="flex items-center gap-1.5 text-xs font-semibold text-slate-900">
                <MessageSquare className="h-3.5 w-3.5 text-blue-600" /> Investigation Notes (Saved in SQLite)
              </h3>
              <div className="flex gap-2">
                <input
                  value={noteText}
                  onChange={(e) => setNoteText(e.target.value)}
                  placeholder="Add permanent compliance note..."
                  className="fg-input flex-1 py-1.5 text-xs"
                />
                <button onClick={handleAddNote} className="fg-btn-secondary py-1.5 text-xs">Add</button>
              </div>
              <div className="max-h-40 space-y-1.5 overflow-y-auto">
                {(activeCaseDetail.notes_list || []).map((n: any) => (
                  <div key={n.note_id} className="rounded border border-slate-200 bg-slate-50 px-3 py-2 text-xs">
                    <div className="flex justify-between text-[10px] text-slate-500">
                      <span className="font-semibold text-slate-700">{n.author}</span>
                      <span>{formatDateTime(n.created_at)}</span>
                    </div>
                    <p className="mt-0.5 text-slate-800">{n.note_text}</p>
                  </div>
                ))}
              </div>
            </div>

            {/* Case Activity History (Append-Only Audit Trail) */}
            <div className="border-t border-slate-100 pt-4 space-y-2">
              <div className="flex items-center justify-between">
                <h3 className="flex items-center gap-1.5 text-xs font-semibold text-slate-900">
                  <Clock className="h-3.5 w-3.5 text-slate-500" /> Investigation Audit Trail (Append-Only)
                </h3>
                <span className="text-[10px] text-slate-400">Demo actor identities · IST</span>
              </div>
              <div className="max-h-48 space-y-1.5 overflow-y-auto text-[11px]">
                {(activeCaseDetail.activity_log || []).map((act: any) => (
                  <div key={act.activity_id} className="rounded border border-slate-100 bg-slate-50 px-2.5 py-1.5 text-slate-700">
                    <div className="flex justify-between gap-2">
                      <span><strong>{act.action}</strong> · <span className="text-slate-500">{act.actor}</span></span>
                      <span className="shrink-0 font-mono text-[10px] text-slate-400">{formatDateTime(act.created_at)}</span>
                    </div>
                    <p className="mt-0.5 text-[10px] text-slate-600">{act.details}</p>
                    {(act.previous_value || act.new_value) && (
                      <p className="mt-0.5 font-mono text-[9px] text-blue-700">
                        {act.previous_value || '—'} → {act.new_value || '—'}
                      </p>
                    )}
                  </div>
                ))}
              </div>
              <p className="text-[10px] text-slate-400">
                Prototype audit history is append-only via application APIs — not tamper-proof production logging.
              </p>
            </div>
          </div>
        )}
      </div>

      {/* Create Case Modal */}
      {showNew && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
          <div className="absolute inset-0 bg-slate-900/40" onClick={() => setShowNew(false)} />
          <div className="relative z-10 w-full max-w-md rounded-lg border border-slate-200 bg-white p-6 shadow-xl space-y-3">
            <div className="flex items-center justify-between">
              <h3 className="text-base font-bold text-slate-900">New Investigation Case</h3>
              <button onClick={() => setShowNew(false)} className="text-slate-400 hover:text-slate-700"><X className="h-5 w-5" /></button>
            </div>
            <div>
              <label className="mb-1 block text-xs text-slate-600">Account ID</label>
              <input value={newForm.account_id} onChange={(e) => setNewForm({ ...newForm, account_id: e.target.value })} placeholder="ACC-10001" className="fg-input w-full" />
            </div>
            <div>
              <label className="mb-1 block text-xs text-slate-600">Assigned Investigator</label>
              <input value={newForm.assigned_investigator} onChange={(e) => setNewForm({ ...newForm, assigned_investigator: e.target.value })} className="fg-input w-full" />
            </div>
            <div>
              <label className="mb-1 block text-xs text-slate-600">Amount Under Investigation (₹)</label>
              <input type="number" value={newForm.amount_under_review} onChange={(e) => setNewForm({ ...newForm, amount_under_review: e.target.value })} className="fg-input w-full" />
            </div>
            <div>
              <label className="mb-1 block text-xs text-slate-600">Initial Notes</label>
              <textarea rows={3} value={newForm.notes} onChange={(e) => setNewForm({ ...newForm, notes: e.target.value })} className="fg-input w-full" />
            </div>
            <div className="flex justify-end gap-2 pt-1">
              <button onClick={() => setShowNew(false)} className="fg-btn-secondary">Cancel</button>
              <button onClick={handleCreate} className="fg-btn-primary">Create Case</button>
            </div>
          </div>
        </div>
      )}

      <ExplainAlertModal accountId={explainAccountId} onClose={() => setExplainAccountId(null)} />
    </div>
  );
};
