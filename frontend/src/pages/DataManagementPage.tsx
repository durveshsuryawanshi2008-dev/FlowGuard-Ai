import React, { useEffect, useRef, useState } from 'react';
import {
  Database,
  Upload,
  Sparkles,
  Trash2,
  RotateCcw,
  CheckCircle2,
  AlertCircle,
  Download,
  BookOpen,
  ShieldCheck,
} from 'lucide-react';
import { api, datasetSourceLabel, formatCurrency, formatDateTime } from '../services/api';
import type { DataSourceSummary, DatasetImportRecord } from '../types';

export const DataManagementPage: React.FC = () => {
  const [counts, setCounts] = useState<Record<string, number> | null>(null);
  const [imports, setImports] = useState<DatasetImportRecord[]>([]);
  const [sources, setSources] = useState<DataSourceSummary[]>([]);
  const [dictionary, setDictionary] = useState<any | null>(null);

  const [numAccounts, setNumAccounts] = useState(2000);
  const [numTransactions, setNumTransactions] = useState(25000);
  const [seed, setSeed] = useState('2026');
  const [uploadMode, setUploadMode] = useState<'append' | 'replace'>('append');
  const [busy, setBusy] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<{ type: 'ok' | 'err'; text: string } | null>(null);
  const fileRef = useRef<HTMLInputElement | null>(null);

  const loadAll = () => {
    api.health().then((res) => setCounts(res.counts)).catch(() => {});
    api.getImports().then((res) => {
      setImports(res.items);
      setSources(res.data_sources);
    }).catch(() => {});
    api.getDataDictionary().then(setDictionary).catch(() => {});
  };

  useEffect(() => {
    loadAll();
  }, []);

  const handleImportIbm = () => {
    setBusy('ibm');
    setFeedback(null);
    api
      .importIbmAmlSim({ max_transactions: 600, target_fraud_accounts: 28, scale_to_inr: 85, auto_detect: true })
      .then((res) => {
        const imp = res.import;
        setFeedback({
          type: 'ok',
          text: `IBM AMLSim (${imp.licence}): imported ${imp.imported_row_count} txns & ${imp.accounts_imported} accounts (duplicates skipped: ${imp.duplicate_count}, rejected: ${imp.rejected_row_count}). Original dataset size: ${imp.original_row_count.toLocaleString()} txns.`,
        });
        loadAll();
      })
      .catch((err) => setFeedback({ type: 'err', text: err.message }))
      .finally(() => setBusy(null));
  };

  const handleGenerate = () => {
    setBusy('generate');
    setFeedback(null);
    api
      .generateData({
        num_accounts: numAccounts,
        num_transactions: numTransactions,
        seed: seed.trim() ? Number(seed) : undefined,
        auto_detect: true,
        preserve_imported: true,
      })
      .then((res) => {
        setFeedback({
          type: 'ok',
          text: `Generated ${res.dataset.accounts} fictional INR demo accounts & ${res.dataset.transactions} txns (IBM AMLSim research data preserved). Flagged: ${res.detection?.flagged_accounts || 0}.`,
        });
        loadAll();
      })
      .catch((err) => setFeedback({ type: 'err', text: err.message }))
      .finally(() => setBusy(null));
  };

  const handleUpload = (file: File) => {
    setBusy('upload');
    setFeedback(null);
    api
      .uploadCsv(file, uploadMode, true)
      .then((res) => {
        const rejText = Object.keys(res.rejection_reasons || {}).length
          ? ` Rejection reasons: ${JSON.stringify(res.rejection_reasons)}.`
          : '';
        setFeedback({
          type: 'ok',
          text: `Uploaded "${res.filename}" (${res.mode}): inserted ${res.rows_inserted} txns, skipped ${res.duplicates_skipped} duplicates & ${res.invalid_rows_skipped} invalid rows.${rejText}`,
        });
        loadAll();
      })
      .catch((err) => setFeedback({ type: 'err', text: err.message }))
      .finally(() => {
        setBusy(null);
        if (fileRef.current) fileRef.current.value = '';
      });
  };

  const handleResetDemoOnly = () => {
    if (!window.confirm('Clear ONLY generated demo and Scenario Lab data? Imported IBM AMLSim & CSV records will be preserved.')) return;
    setBusy('clear-demo');
    setFeedback(null);
    api
      .clearDemoOnly()
      .then((res) => {
        setFeedback({
          type: 'ok',
          text: `Demo data cleared (${res.deleted.accounts_deleted} accounts, ${res.deleted.transactions_deleted} txns removed). Imported research records were preserved.`,
        });
        loadAll();
      })
      .catch((err) => setFeedback({ type: 'err', text: err.message }))
      .finally(() => setBusy(null));
  };

  const handleClearAll = () => {
    if (!window.confirm('PERMANENTLY wipe ALL accounts, transactions, imports, cases, and alerts?')) return;
    setBusy('clear-all');
    setFeedback(null);
    api
      .clearData()
      .then(() => {
        setFeedback({ type: 'ok', text: 'All database records cleared.' });
        loadAll();
      })
      .catch((err) => setFeedback({ type: 'err', text: err.message }))
      .finally(() => setBusy(null));
  };

  const handleReloadSample = () => {
    setBusy('reload');
    setFeedback(null);
    api
      .reloadSample()
      .then((res) => {
        setFeedback({
          type: 'ok',
          text: `Reloaded canonical INR demo dataset (${res.dataset.accounts} accounts, ${res.dataset.transactions} txns). Imported research data preserved.`,
        });
        loadAll();
      })
      .catch((err) => setFeedback({ type: 'err', text: err.message }))
      .finally(() => setBusy(null));
  };

  return (
    <div className="space-y-6">
      {/* Data Source Breakdown */}
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {sources.length === 0 ? (
          <div className="fg-panel p-4 text-xs text-slate-400 col-span-full">No data sources currently loaded.</div>
        ) : (
          sources.map((s) => {
            const b = datasetSourceLabel(s.source);
            return (
              <div key={s.source} className="fg-panel p-4">
                <span className={`inline-block rounded-full border px-2 py-0.5 text-[10px] font-semibold ${b.cls}`}>
                  {s.label}
                </span>
                <p className="mt-2 font-mono text-xl font-bold text-white">{s.tx_count.toLocaleString()} txns</p>
                <p className="text-xs text-slate-400">
                  {s.account_count} accounts · {formatCurrency(s.total_volume, true)}
                </p>
              </div>
            );
          })
        )}
      </div>

      {feedback && (
        <div className={`flex items-start gap-2.5 rounded-xl border px-4 py-3 text-xs ${feedback.type === 'ok' ? 'border-emerald-500/35 bg-emerald-500/10 text-emerald-200' : 'border-rose-500/35 bg-rose-500/10 text-rose-200'}`}>
          {feedback.type === 'ok' ? <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-400" /> : <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-400" />}
          <span>{feedback.text}</span>
        </div>
      )}

      {/* IBM AMLSim Research Import Card */}
      <div className="fg-panel flex flex-col justify-between gap-4 border-violet-500/30 bg-gradient-to-r from-navy-900 to-violet-950/25 p-5 lg:flex-row lg:items-center">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <span className="inline-flex items-center gap-1 rounded-full border border-violet-500/40 bg-violet-500/15 px-2.5 py-0.5 text-[10px] font-bold uppercase text-violet-300">
              <BookOpen className="h-3 w-3" /> Published Research Dataset
            </span>
            <span className="rounded bg-slate-800 px-2 py-0.5 font-mono text-[10px] text-emerald-300">
              Licence: Apache-2.0
            </span>
          </div>
          <h2 className="mt-2 text-base font-bold text-white">IBM AMLSim Sample (20K_fanin200cycle200)</h2>
          <p className="mt-1 text-xs text-slate-400">
            Reproducible closed-subgraph import from IBM-Labs/AMLSim containing real synthetic cycle &amp; fan-in laundering structures. Preserves original node IDs (IBM-*) and segregated isFraud labels.
          </p>
        </div>
        <button onClick={handleImportIbm} disabled={busy !== null} className="fg-btn-primary shrink-0 text-xs">
          <BookOpen className="h-4 w-4" />
          {busy === 'ibm' ? 'Importing...' : 'Import IBM AMLSim Sample'}
        </button>
      </div>

      {/* Generator + CSV Upload */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <div className="fg-panel p-6 space-y-4">
          <div className="flex items-center gap-2.5">
            <Sparkles className="h-5 w-5 text-cyan-400" />
            <div>
              <h3 className="text-base font-bold text-white">Generate INR Demo Environment</h3>
              <p className="text-xs text-slate-400">10 fictional INR banks · preserves imported research data</p>
            </div>
          </div>
          <div>
            <label className="mb-1 flex justify-between text-xs text-slate-300"><span>Demo Accounts (10 banks)</span><span className="font-mono font-bold text-cyan-300">{numAccounts.toLocaleString()}</span></label>
            <input type="range" min={200} max={3000} step={200} value={numAccounts} onChange={(e) => setNumAccounts(Number(e.target.value))} className="w-full accent-blue-600" />
          </div>
          <div>
            <label className="mb-1 flex justify-between text-xs text-slate-300"><span>Synthetic Transactions</span><span className="font-mono font-bold text-cyan-300">{numTransactions.toLocaleString()}</span></label>
            <input type="range" min={1000} max={100000} step={1000} value={numTransactions} onChange={(e) => setNumTransactions(Number(e.target.value))} className="w-full accent-blue-600" />
          </div>
          <input type="number" value={seed} onChange={(e) => setSeed(e.target.value)} placeholder="Optional seed (e.g. 2026)" className="fg-input w-full" />
          <button onClick={handleGenerate} disabled={busy !== null} className="fg-btn-primary">
            <Sparkles className="h-4 w-4" />
            {busy === 'generate' ? 'Generating...' : 'Generate Demo & Detect'}
          </button>
        </div>

        <div className="fg-panel p-6 space-y-4">
          <div className="flex items-center gap-2.5">
            <Upload className="h-5 w-5 text-blue-400" />
            <div>
              <h3 className="text-base font-bold text-white">Upload Transaction CSV</h3>
              <p className="text-xs text-slate-400">Validated, deduplicated & logged in Import History</p>
            </div>
          </div>
          <div className="flex items-center gap-4 text-xs">
            <label className="flex items-center gap-1.5 text-slate-200"><input type="radio" checked={uploadMode === 'append'} onChange={() => setUploadMode('append')} /> Append</label>
            <label className="flex items-center gap-1.5 text-slate-200"><input type="radio" checked={uploadMode === 'replace'} onChange={() => setUploadMode('replace')} /> Replace all</label>
          </div>
          <label className="flex cursor-pointer flex-col items-center justify-center rounded-xl border-2 border-dashed border-slate-700 bg-navy-950/60 px-4 py-7 text-center hover:border-cyan-500/60">
            <Upload className="h-6 w-6 text-cyan-400" />
            <span className="mt-2 text-sm font-semibold text-white">{busy === 'upload' ? 'Validating...' : 'Select .csv file'}</span>
            <span className="mt-1 font-mono text-[10px] text-slate-500">transaction_id, sender_account, receiver_account, sender_bank, receiver_bank, amount, timestamp</span>
            <input ref={fileRef} type="file" accept=".csv,text/csv" className="hidden" disabled={busy !== null} onChange={(e) => e.target.files?.[0] && handleUpload(e.target.files[0])} />
          </label>
          <a href={api.sampleCsvUrl()} download className="inline-flex items-center gap-1.5 text-xs text-cyan-400 hover:underline">
            <Download className="h-3.5 w-3.5" /> Download sample CSV template
          </a>
        </div>
      </div>

      {/* Import History Table */}
      <div className="fg-panel overflow-hidden">
        <div className="flex items-center gap-2 border-b border-slate-800 px-5 py-3.5">
          <ShieldCheck className="h-4 w-4 text-cyan-400" />
          <h3 className="text-sm font-bold text-white">Dataset Import Provenance & Error Report ({imports.length})</h3>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-navy-850 text-[10px] uppercase text-slate-400">
              <tr>
                <th className="px-4 py-2.5">Dataset / Licence</th>
                <th className="px-4 py-2.5">Imported At</th>
                <th className="px-4 py-2.5 text-right">Source Rows</th>
                <th className="px-4 py-2.5 text-right">Imported</th>
                <th className="px-4 py-2.5 text-right">Duplicates</th>
                <th className="px-4 py-2.5 text-right">Rejected</th>
                <th className="px-4 py-2.5">Rejection Reasons</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60">
              {imports.length === 0 ? (
                <tr><td colSpan={7} className="px-4 py-8 text-center text-slate-500">No imports recorded yet.</td></tr>
              ) : (
                imports.map((imp) => (
                  <tr key={imp.import_id}>
                    <td className="px-4 py-2.5">
                      <p className="font-semibold text-white">{imp.dataset_name}</p>
                      <p className="font-mono text-[10px] text-emerald-300">{imp.licence} · {imp.import_id}</p>
                    </td>
                    <td className="px-4 py-2.5 text-slate-400 whitespace-nowrap">{formatDateTime(imp.imported_at)}</td>
                    <td className="px-4 py-2.5 text-right font-mono text-slate-300">{imp.original_row_count.toLocaleString()}</td>
                    <td className="px-4 py-2.5 text-right font-mono font-bold text-cyan-300">{imp.imported_row_count.toLocaleString()}</td>
                    <td className="px-4 py-2.5 text-right font-mono text-amber-300">{imp.duplicate_count}</td>
                    <td className="px-4 py-2.5 text-right font-mono text-rose-300">{imp.rejected_row_count}</td>
                    <td className="px-4 py-2.5 font-mono text-[10px] text-slate-400">
                      {Object.keys(imp.rejection_reasons).length ? JSON.stringify(imp.rejection_reasons) : 'None'}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Data Dictionary & Risk Scoring Config */}
      {dictionary && (
        <div className="fg-panel overflow-hidden">
          <div className="border-b border-slate-200 px-5 py-3.5">
            <h3 className="text-sm font-bold text-slate-900">Data Dictionary &amp; Composite Account Identity</h3>
            <p className="mt-0.5 font-mono text-[11px] text-blue-700">{dictionary.composite_identity}</p>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-50 text-[10px] uppercase text-slate-500">
                <tr>
                  <th className="px-4 py-2">Field</th>
                  <th className="px-4 py-2">Type</th>
                  <th className="px-4 py-2">Description</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {dictionary.fields.map((f: any) => (
                  <tr key={f.field}>
                    <td className="px-4 py-2 font-mono font-semibold text-blue-700">{f.field}</td>
                    <td className="px-4 py-2 font-mono text-[11px] text-slate-500">{f.type}</td>
                    <td className="px-4 py-2 text-slate-700">{f.description}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="border-t border-slate-200 bg-slate-50 px-5 py-3 text-xs text-slate-600">
            <strong>Risk Scoring Starting Weights (v{dictionary.risk_config.engine_version.replace('v', '')}):</strong>{' '}
            {Object.entries(dictionary.risk_config.feature_weights).map(([k, v]) => `${k} (up to ${v})`).join(' · ')}.{' '}
            Categories: 0–29 Low · 30–59 Medium · 60–100 High.
          </div>
        </div>
      )}

      {/* Safe Maintenance */}
      <div className="fg-panel flex flex-col justify-between gap-4 p-5 sm:flex-row sm:items-center">
        <div className="flex items-center gap-3">
          <Database className="h-5 w-5 text-slate-400" />
          <div>
            <h3 className="text-sm font-bold text-white">Workspace Reset Controls</h3>
            <p className="text-xs text-slate-400">
              {counts ? `${counts.accounts} accounts · ${counts.transactions} txns · ${counts.investigation_cases ?? 0} cases` : ''} — Reset Demo keeps IBM AMLSim intact.
            </p>
          </div>
        </div>
        <div className="flex flex-wrap gap-2">
          <button onClick={handleReloadSample} disabled={busy !== null} className="fg-btn-secondary text-xs">
            <RotateCcw className="h-3.5 w-3.5" /> Reload Demo Sample
          </button>
          <button onClick={handleResetDemoOnly} disabled={busy !== null} className="fg-btn-secondary text-xs border-amber-500/40 text-amber-300">
            <Trash2 className="h-3.5 w-3.5" /> Reset Demo Data Only
          </button>
          <button onClick={handleClearAll} disabled={busy !== null} className="fg-btn-danger text-xs">
            <Trash2 className="h-3.5 w-3.5" /> Wipe All Data
          </button>
        </div>
      </div>
    </div>
  );
};
