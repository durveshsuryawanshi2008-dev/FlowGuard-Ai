import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  ShieldCheck,
  Target,
  Activity,
  Store,
  TrendingUp,
  Info,
} from 'lucide-react';
import {
  ResponsiveContainer,
  BarChart,
  Bar,
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
  AreaChart,
  Area,
} from 'recharts';
import { api, formatCurrency, formatShortDate } from '../services/api';
import type { AnalyticsData, MetricsData, MovementAnalyticsData } from '../types';
import { EmptyState, LoadingSpinner } from '../components/EmptyState';
import { RiskBadge } from '../components/RiskBadge';
import { AnalyticsV5Sections } from '../components/AnalyticsV5Sections';

const TOOLTIP_STYLE = {
  backgroundColor: '#ffffff',
  borderColor: '#e2e8f0',
  borderRadius: '8px',
  fontSize: '12px',
  color: '#0f172a',
  boxShadow: '0 4px 12px rgba(15,23,42,0.08)',
};

export const AnalyticsPage: React.FC = () => {
  const [analytics, setAnalytics] = useState<AnalyticsData | null>(null);
  const [movement, setMovement] = useState<MovementAnalyticsData | null>(null);
  const [bankComp, setBankComp] = useState<any | null>(null);
  const [bankRels, setBankRels] = useState<any | null>(null);
  const [modelPerf, setModelPerf] = useState<any | null>(null);
  const [detailedEval, setDetailedEval] = useState<any | null>(null);
  const [trainingModel, setTrainingModel] = useState(false);
  const [metrics, setMetrics] = useState<MetricsData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Money Movement & Bank Comparison filters
  const [bank, setBank] = useState('ALL');
  const [acctType, setAcctType] = useState('all');
  const [riskCat, setRiskCat] = useState('all');
  const [dateFilter, setDateFilter] = useState('all');
  const [source, setSource] = useState('all');

  const refreshModel = () => {
    api.getModelPerformance().then(setModelPerf).catch(() => {});
  };

  useEffect(() => {
    setLoading(true);
    Promise.all([api.getAnalytics(), api.getMetrics(), api.getBankRelationships('all'), api.getModelPerformance(), api.getDetailedEvaluation()])
      .then(([a, m, br, mp, de]) => {
        setAnalytics(a);
        setMetrics(m);
        setBankRels(br);
        setModelPerf(mp);
        setDetailedEval(de);
      })
      .catch((err) => setError(err.message))
      .finally(() => setLoading(false));
  }, []);

  const handleRetrain = () => {
    setTrainingModel(true);
    api
      .trainModel('demo_generated')
      .then(() => {
        refreshModel();
      })
      .finally(() => setTrainingModel(false));
  };

  useEffect(() => {
    api
      .getMovementAnalytics({
        bank: bank !== 'ALL' ? bank : undefined,
        account_type: acctType !== 'all' ? acctType : undefined,
        risk_category: riskCat !== 'all' ? riskCat : undefined,
        date_filter: dateFilter,
        dataset_source: source !== 'all' ? source : undefined,
      })
      .then(setMovement)
      .catch(() => {});
    api
      .getBankComparison({
        date_filter: dateFilter,
        account_type: acctType !== 'all' ? acctType : undefined,
      })
      .then(setBankComp)
      .catch(() => {});
  }, [bank, acctType, riskCat, dateFilter, source]);

  if (loading) return <LoadingSpinner label="Computing money movement & model metrics..." />;
  if (error) return <EmptyState error={error} />;
  if (!analytics || !metrics) return <EmptyState />;

  const cm = metrics.confusion_matrix;

  return (
    <div className="space-y-6">
      {/* Merchant Volume Protection Notice */}
      <div className="flex items-start gap-2.5 rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-xs text-emerald-900">
        <Info className="mt-0.5 h-4 w-4 shrink-0 text-emerald-600" />
        <span>
          <strong>High transaction volume alone is not sufficient evidence of suspicious activity.</strong>{' '}
          Leaderboards below strictly separate <strong>Highest Volume (Count)</strong>,{' '}
          <strong>Highest Value (INR)</strong>, and <strong>Highest Suspicious Activity Score</strong>.
        </span>
      </div>

      {/* Model Performance & Supervised ML Comparison (Part 12) */}
      {modelPerf && modelPerf.has_model && (
        <div className="fg-panel p-5 space-y-5">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <h2 className="text-base font-bold text-slate-900">
                Model Performance — Rule-Based vs Supervised ML vs Combined
              </h2>
              <p className="text-xs text-slate-500">
                {modelPerf.model_type} · Eval Unit: <strong>{modelPerf.evaluation_unit || 'accounts'}</strong> · {modelPerf.split_strategy} · Train: {modelPerf.train_count} / Val (threshold {modelPerf.val_threshold ?? '—'}): {modelPerf.val_count} / Held-Out Test: {modelPerf.test_count}
              </p>
            </div>
            <button onClick={handleRetrain} disabled={trainingModel} className="fg-btn-secondary py-1.5 text-xs">
              {trainingModel ? 'Retraining...' : 'Retrain ML Model'}
            </button>
          </div>

          <div className="overflow-x-auto rounded-md border border-slate-200">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-50 text-[10px] font-semibold uppercase text-slate-500">
                <tr>
                  <th className="px-4 py-2.5">Model</th>
                  <th className="px-4 py-2.5 text-right">Threshold</th>
                  <th className="px-4 py-2.5 text-right">Precision</th>
                  <th className="px-4 py-2.5 text-right">Recall</th>
                  <th className="px-4 py-2.5 text-right">F1-Score</th>
                  <th className="px-4 py-2.5 text-right">FPR</th>
                  <th className="px-4 py-2.5 text-right">ROC-AUC</th>
                  <th className="px-4 py-2.5 text-right">PR-AUC</th>
                  <th className="px-4 py-2.5 text-right">TP / FP / FN / TN</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {[
                  { name: 'Rule-Based Graph Engine', m: modelPerf.comparison?.rule_based },
                  { name: 'Supervised RandomForest', m: modelPerf.comparison?.ml_random_forest },
                  { name: 'Combined (60% Rules + 40% ML)', m: modelPerf.comparison?.combined_60_40 },
                ].map(({ name, m }) =>
                  m ? (
                    <tr key={name}>
                      <td className="px-4 py-2.5 font-semibold text-slate-900">{name}</td>
                      <td className="px-4 py-2.5 text-right font-mono text-slate-600">{m.threshold != null ? `>= ${m.threshold}` : 'Not available'}</td>
                      <td className="px-4 py-2.5 text-right font-mono">{m.precision != null ? `${(m.precision * 100).toFixed(1)}%` : 'Not available'}</td>
                      <td className="px-4 py-2.5 text-right font-mono">{m.recall != null ? `${(m.recall * 100).toFixed(1)}%` : 'Not available'}</td>
                      <td className="px-4 py-2.5 text-right font-mono font-bold text-blue-700">{m.f1_score != null ? `${(m.f1_score * 100).toFixed(1)}%` : 'Not available'}</td>
                      <td className="px-4 py-2.5 text-right font-mono">{m.false_positive_rate != null ? `${(m.false_positive_rate * 100).toFixed(2)}%` : 'Not available'}</td>
                      <td className="px-4 py-2.5 text-right font-mono">{m.roc_auc ?? 'Not available'}</td>
                      <td className="px-4 py-2.5 text-right font-mono">{m.pr_auc ?? 'Not available'}</td>
                      <td className="px-4 py-2.5 text-right font-mono text-slate-600">
                        {m.confusion_matrix.tp} / {m.confusion_matrix.fp} / {m.confusion_matrix.fn} / {m.confusion_matrix.tn}
                      </td>
                    </tr>
                  ) : null
                )}
              </tbody>
            </table>
          </div>

          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            <div className="rounded-lg border border-slate-200 p-4">
              <p className="mb-2 text-xs font-semibold text-slate-900">Permutation Feature Importance (Held-Out Test Set)</p>
              <div className="h-52">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={(modelPerf.feature_importance || []).slice(0, 8)} layout="vertical" margin={{ left: 90 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis type="number" tick={{ fill: '#64748b', fontSize: 10 }} />
                    <YAxis type="category" dataKey="feature" tick={{ fill: '#334155', fontSize: 10 }} width={90} />
                    <Tooltip contentStyle={TOOLTIP_STYLE} />
                    <Bar dataKey="importance" name="F1 Drop" fill="#2563eb" radius={[0, 4, 4, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
            <div className="rounded-lg border border-amber-200 bg-amber-50/70 p-4 text-xs text-amber-900 space-y-2">
              <p className="font-semibold">Honest Synthetic Data &amp; RF 1.0 AUC Audit Findings</p>
              <p>{modelPerf.notes}</p>
              <p>
                <strong>No label/group leakage, but synthetic separability artifact:</strong>{' '}
                Split checks confirm zero group/account overlap across train (602), val (196), and test (202).
                However, because planted suspicious motifs lack normal intra-bank background traffic,{' '}
                <code>cross_bank_ratio</code> alone reaches univariate AUC <strong>0.9802</strong> (suspicious=1.000 vs normal=0.826)
                and <code>graph_degree</code> reaches <strong>0.9224</strong> (suspicious=1–6 vs normal=1–180), with 34 duplicate motif feature vectors across train/test.
                <strong> ROC-AUC / PR-AUC = 1.0 must NOT be interpreted as real-world banking accuracy.</strong>
              </p>
            </div>
          </div>
        </div>
      )}

      {/* Tough Normal Edge Cases & Per-Scenario Evaluation (Part G) */}
      {detailedEval && (
        <div className="fg-panel p-5 space-y-4">
          <div>
            <h2 className="text-base font-bold text-slate-900">
              Scenario &amp; Difficult Normal Edge-Case Evaluation
            </h2>
            <p className="text-xs text-slate-500">{detailedEval.note}</p>
          </div>
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            <div className="overflow-x-auto rounded-md border border-slate-200">
              <table className="w-full text-left text-xs">
                <thead className="bg-slate-50 text-[10px] uppercase text-slate-500">
                  <tr>
                    <th className="px-3 py-2">Scenario / Pattern</th>
                    <th className="px-3 py-2">Type</th>
                    <th className="px-3 py-2 text-right">Flagged / Total</th>
                    <th className="px-3 py-2 text-right">Avg Score</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {detailedEval.by_scenario.map((s: any) => (
                    <tr key={`${s.pattern_type}-${s.is_suspicious}`}>
                      <td className="px-3 py-2 font-mono text-[11px] text-slate-800">{s.pattern_type}</td>
                      <td className="px-3 py-2 text-[10px]">{s.is_suspicious ? <span className="text-red-700 font-semibold">Suspicious</span> : <span className="text-emerald-700 font-semibold">Normal</span>}</td>
                      <td className="px-3 py-2 text-right font-mono">{s.flagged} / {s.total} ({s.rate_pct}%)</td>
                      <td className="px-3 py-2 text-right font-mono">{s.avg_score}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div className="overflow-x-auto rounded-md border border-slate-200">
              <table className="w-full text-left text-xs">
                <thead className="bg-slate-50 text-[10px] uppercase text-slate-500">
                  <tr>
                    <th className="px-3 py-2">Account Type</th>
                    <th className="px-3 py-2 text-right">Total</th>
                    <th className="px-3 py-2 text-right">TP / FP</th>
                    <th className="px-3 py-2 text-right">FP Rate</th>
                    <th className="px-3 py-2 text-right">Avg Score</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {detailedEval.by_account_type.map((t: any) => (
                    <tr key={t.account_type}>
                      <td className="px-3 py-2 capitalize font-semibold text-slate-800">{t.account_type}</td>
                      <td className="px-3 py-2 text-right font-mono">{t.total}</td>
                      <td className="px-3 py-2 text-right font-mono">{t.tp} / {t.fp}</td>
                      <td className="px-3 py-2 text-right font-mono text-emerald-700">{t.fp_rate_pct}%</td>
                      <td className="px-3 py-2 text-right font-mono">{t.avg_score}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}

      {/* v5.0: Risk Threshold Simulator, Cross-Bank Corridors & Drift Monitoring */}
      <AnalyticsV5Sections />

      {/* Bank-to-Bank Relationship View */}
      {bankRels && bankRels.relationships?.length > 0 && (
        <div className="fg-panel p-5">
          <h3 className="text-sm font-bold text-slate-900">Top Inter-Bank Transfer Corridors</h3>
          <p className="text-xs text-slate-500 mb-3">{bankRels.note}</p>
          <div className="overflow-x-auto rounded-md border border-slate-200">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-50 text-[10px] font-semibold uppercase text-slate-500">
                <tr>
                  <th className="px-3 py-2">Sender Bank → Receiver Bank</th>
                  <th className="px-3 py-2 text-right">Transfers</th>
                  <th className="px-3 py-2 text-right">Flagged Links</th>
                  <th className="px-3 py-2 text-right">Total Volume (INR)</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {bankRels.relationships.slice(0, 12).map((r: any) => (
                  <tr key={`${r.sender_bank}-${r.receiver_bank}`}>
                    <td className="px-3 py-2 font-mono font-semibold text-blue-700">{r.sender_bank} → {r.receiver_bank}</td>
                    <td className="px-3 py-2 text-right font-mono">{r.tx_count.toLocaleString()}</td>
                    <td className="px-3 py-2 text-right font-mono text-red-700">{r.flagged_count}</td>
                    <td className="px-3 py-2 text-right font-mono font-semibold">{formatCurrency(r.total_volume)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Feature 5: Bank Comparison */}
      {bankComp && (
        <div className="fg-panel p-5 space-y-5">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <h2 className="text-base font-bold text-slate-900">
                Bank Comparison ({bankComp.banks?.length || 0} Fictional INR Banks)
              </h2>
              <p className="text-xs text-slate-500">{bankComp.note}</p>
            </div>
            <div className="flex flex-wrap gap-2 text-xs">
              <select value={acctType} onChange={(e) => setAcctType(e.target.value)} className="fg-select py-1.5 text-xs">
                <option value="all">All Account Types</option>
                <option value="individual">Individual</option>
                <option value="salary">Salary</option>
                <option value="business">Business</option>
                <option value="merchant">Merchant</option>
              </select>
              <select value={dateFilter} onChange={(e) => setDateFilter(e.target.value)} className="fg-select py-1.5 text-xs">
                <option value="all">All Time</option>
                <option value="this_week">This week (IST)</option>
                <option value="last_7_days">Last 7 days</option>
                <option value="last_30_days">Last 30 days</option>
                <option value="this_month">This month</option>
              </select>
            </div>
          </div>

          <div className="overflow-x-auto rounded-md border border-slate-200">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-50 text-[10px] font-semibold uppercase text-slate-500">
                <tr>
                  <th className="px-3 py-2.5">Bank</th>
                  <th className="px-3 py-2.5 text-right">Accounts</th>
                  <th className="px-3 py-2.5 text-right">Txns</th>
                  <th className="px-3 py-2.5 text-right">Transferred</th>
                  <th className="px-3 py-2.5 text-right">Incoming</th>
                  <th className="px-3 py-2.5 text-right">Outgoing</th>
                  <th className="px-3 py-2.5 text-right">Inter-Bank</th>
                  <th className="px-3 py-2.5 text-right">Avg Tx</th>
                  <th className="px-3 py-2.5 text-right">Alerts</th>
                  <th className="px-3 py-2.5 text-right">High Risk</th>
                  <th className="px-3 py-2.5 text-right">Open Cases</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {bankComp.banks.map((b: any) => (
                  <tr key={b.bank_code} className="hover:bg-slate-50">
                    <td className="px-3 py-2.5 whitespace-nowrap">
                      <span className="font-mono font-bold text-blue-700">{b.bank_code}</span>{' '}
                      <span className="text-slate-600">{b.bank_name}</span>
                    </td>
                    <td className="px-3 py-2.5 text-right font-mono">{b.total_accounts}</td>
                    <td className="px-3 py-2.5 text-right font-mono">{b.total_transactions.toLocaleString()}</td>
                    <td className="px-3 py-2.5 text-right font-mono font-semibold text-slate-900">{formatCurrency(b.total_transferred, true)}</td>
                    <td className="px-3 py-2.5 text-right font-mono text-emerald-700">{formatCurrency(b.incoming_value, true)}</td>
                    <td className="px-3 py-2.5 text-right font-mono text-slate-700">{formatCurrency(b.outgoing_value, true)}</td>
                    <td className="px-3 py-2.5 text-right font-mono text-blue-700">{formatCurrency(b.interbank_volume, true)}</td>
                    <td className="px-3 py-2.5 text-right font-mono">{formatCurrency(b.avg_transaction_value, true)}</td>
                    <td className="px-3 py-2.5 text-right font-mono text-amber-700">{b.alerts_count}</td>
                    <td className="px-3 py-2.5 text-right font-mono text-red-700">{b.high_risk_accounts}</td>
                    <td className="px-3 py-2.5 text-right font-mono">{b.open_cases}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            <div className="rounded-lg border border-slate-200 p-4">
              <p className="mb-2 text-xs font-semibold text-slate-900">1. Transaction Volume by Bank</p>
              <div className="h-52">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={bankComp.banks}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis dataKey="bank_code" tick={{ fill: '#334155', fontSize: 11 }} />
                    <YAxis tick={{ fill: '#64748b', fontSize: 11 }} />
                    <Tooltip contentStyle={TOOLTIP_STYLE} />
                    <Bar dataKey="total_transactions" name="Transactions" fill="#2563eb" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
            <div className="rounded-lg border border-slate-200 p-4">
              <p className="mb-2 text-xs font-semibold text-slate-900">2. Transaction Value by Bank (INR)</p>
              <div className="h-52">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={bankComp.banks}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis dataKey="bank_code" tick={{ fill: '#334155', fontSize: 11 }} />
                    <YAxis tick={{ fill: '#64748b', fontSize: 11 }} tickFormatter={(v) => formatCurrency(v, true)} />
                    <Tooltip contentStyle={TOOLTIP_STYLE} formatter={(v: number) => formatCurrency(v)} />
                    <Bar dataKey="total_transferred" name="Value (INR)" fill="#0ea5e9" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
            <div className="rounded-lg border border-slate-200 p-4">
              <p className="mb-2 text-xs font-semibold text-slate-900">3. Alert Count by Bank</p>
              <div className="h-52">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={bankComp.banks}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis dataKey="bank_code" tick={{ fill: '#334155', fontSize: 11 }} />
                    <YAxis tick={{ fill: '#64748b', fontSize: 11 }} />
                    <Tooltip contentStyle={TOOLTIP_STYLE} />
                    <Bar dataKey="alerts_count" name="Alerts" fill="#dc2626" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
            <div className="rounded-lg border border-slate-200 p-4">
              <p className="mb-2 text-xs font-semibold text-slate-900">4. Weekly Activity by Bank (INR)</p>
              <div className="h-52">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={bankComp.weekly_by_bank}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis dataKey="week" tick={{ fill: '#64748b', fontSize: 10 }} />
                    <YAxis tick={{ fill: '#64748b', fontSize: 10 }} tickFormatter={(v) => formatCurrency(v, true)} />
                    <Tooltip contentStyle={TOOLTIP_STYLE} formatter={(v: number) => formatCurrency(v)} />
                    <Legend wrapperStyle={{ fontSize: '10px' }} />
                    {bankComp.banks.map((b: any) => (
                      <Line key={b.bank_code} type="monotone" dataKey={b.bank_code} stroke={b.color || '#2563eb'} strokeWidth={2} dot={false} />
                    ))}
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Money Movement Analytics Filters */}
      <div className="fg-panel p-5 space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="flex items-center gap-2 text-base font-bold text-slate-900">
              <TrendingUp className="h-4 w-4 text-blue-600" /> Money Movement Analytics (INR · IST)
            </h2>
            <p className="text-xs text-slate-500">Calculated directly from filtered SQLite transactions</p>
          </div>
          <div className="flex flex-wrap gap-2 text-xs">
            <select value={bank} onChange={(e) => setBank(e.target.value)} className="fg-select py-1.5 text-xs">
              <option value="ALL">All Banks</option>
              {(bankComp?.banks || analytics.bank_activity || []).map((b: any) => (
                <option key={b.bank_code} value={b.bank_code}>{b.bank_code}</option>
              ))}
            </select>
            <select value={acctType} onChange={(e) => setAcctType(e.target.value)} className="fg-select py-1.5 text-xs">
              <option value="all">All Types</option>
              <option value="individual">Individual</option>
              <option value="salary">Salary</option>
              <option value="business">Business</option>
              <option value="merchant">Merchant</option>
            </select>
            <select value={riskCat} onChange={(e) => setRiskCat(e.target.value)} className="fg-select py-1.5 text-xs">
              <option value="all">All Risk Tiers</option>
              <option value="High Risk">High Risk</option>
              <option value="Medium Risk">Medium Risk</option>
              <option value="Low Risk">Low Risk</option>
            </select>
            <select value={dateFilter} onChange={(e) => setDateFilter(e.target.value)} className="fg-select py-1.5 text-xs">
              <option value="all">All Time</option>
              <option value="this_week">This Week (IST)</option>
              <option value="last_7_days">Last 7 Days</option>
              <option value="last_30_days">Last 30 Days</option>
            </select>
            <select value={source} onChange={(e) => setSource(e.target.value)} className="fg-select py-1.5 text-xs">
              <option value="all">All Sources</option>
              <option value="demo_generated">Demo INR</option>
              <option value="ibm_amlsim">IBM AMLSim</option>
              <option value="scenario_lab">Scenario Lab</option>
              <option value="csv_upload">CSV Import</option>
            </select>
          </div>
        </div>

        {movement && (
          <>
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
              {[
                { l: 'Total Transferred', v: formatCurrency(movement.summary.total_money_transferred, true), c: 'text-white' },
                { l: 'Total Received', v: formatCurrency(movement.summary.total_money_received, true), c: 'text-emerald-300' },
                { l: 'Total Sent', v: formatCurrency(movement.summary.total_money_sent, true), c: 'text-rose-300' },
                { l: 'Inter-Bank Volume', v: formatCurrency(movement.summary.interbank_volume, true), c: 'text-cyan-300' },
                { l: 'Inter-Bank Txns', v: movement.summary.interbank_count.toLocaleString(), c: 'text-blue-300' },
              ].map((k) => (
                <div key={k.l} className="rounded-xl border border-slate-800 bg-navy-950/75 p-3 text-center">
                  <p className="text-[10px] uppercase tracking-wider text-slate-400">{k.l}</p>
                  <p className={`mt-1 font-mono text-lg font-bold ${k.c}`}>{k.v}</p>
                </div>
              ))}
            </div>

            {/* Distinct Leaderboards: Volume (Count) vs Value (INR) vs Suspicious Score */}
            <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
              {[
                { title: 'Most Active (Tx Count)', subtitle: 'Volume ≠ Suspicion', rows: movement.most_active_accounts, metric: (a: any) => `${a.tx_count} txns` },
                { title: 'Highest Value Received (INR)', subtitle: 'Gross inflow leaders', rows: movement.highest_received_accounts, metric: (a: any) => formatCurrency(a.received, true) },
                { title: 'Highest Suspicious Score', subtitle: 'Graph + ML risk ranking', rows: movement.highest_risk_accounts, metric: (a: any) => `${a.risk_score.toFixed(1)} / 100` },
              ].map((board) => (
                <div key={board.title} className="rounded-xl border border-slate-800 bg-navy-950/60 p-4">
                  <p className="text-xs font-bold text-white">{board.title}</p>
                  <p className="text-[10px] text-slate-500">{board.subtitle}</p>
                  <div className="mt-2.5 divide-y divide-slate-800/60">
                    {board.rows.slice(0, 5).map((a: any) => (
                      <Link
                        key={a.account_id}
                        to={`/accounts/${a.account_id}`}
                        className="flex items-center justify-between py-2 text-xs hover:text-cyan-200"
                      >
                        <div className="min-w-0 pr-2">
                          <span className="font-mono font-bold text-cyan-300">{a.account_id}</span>
                          <p className="truncate text-[10px] text-slate-400">{a.bank_code} · {a.account_type}</p>
                        </div>
                        <div className="text-right shrink-0">
                          <p className="font-mono font-semibold text-white">{board.metric(a)}</p>
                          <p className="text-[10px] text-slate-400">{a.risk_category}</p>
                        </div>
                      </Link>
                    ))}
                  </div>
                </div>
              ))}
            </div>

            {/* Secondary Leaderboards: Counterparties, Rapid Pairs, Highest Value Sent */}
            <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
              {[
                { title: 'Highest Value Sent (INR)', rows: movement.highest_sent_accounts, metric: (a: any) => formatCurrency(a.sent, true) },
                { title: 'Most Unique Counterparties', rows: movement.highest_counterparty_accounts, metric: (a: any) => `${a.counterparty_count} CPs` },
                { title: 'Most Rapid In/Out Pairs (≤1h)', rows: movement.most_rapid_activity_accounts, metric: (a: any) => `${a.rapid_activity_pairs} bursts` },
              ].map((board) => (
                <div key={board.title} className="rounded-xl border border-slate-800 bg-navy-950/60 p-4">
                  <p className="text-xs font-bold text-white">{board.title}</p>
                  <div className="mt-2 divide-y divide-slate-800/60">
                    {board.rows.slice(0, 4).map((a: any) => (
                      <Link
                        key={a.account_id}
                        to={`/accounts/${a.account_id}`}
                        className="flex items-center justify-between py-1.5 text-xs"
                      >
                        <span className="font-mono text-cyan-300">{a.account_id}</span>
                        <span className="font-mono text-slate-200">{board.metric(a)}</span>
                      </Link>
                    ))}
                  </div>
                </div>
              ))}
            </div>

            {/* Weekly Trend Chart */}
            <div className="h-56">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={movement.weekly_trends}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                  <XAxis dataKey="week" tick={{ fill: '#cbd5e1', fontSize: 11 }} />
                  <YAxis tick={{ fill: '#94a3b8', fontSize: 11 }} tickFormatter={(v) => formatCurrency(v, true)} />
                  <Tooltip contentStyle={TOOLTIP_STYLE} formatter={(v: number, n: string) => (n.includes('Volume') ? formatCurrency(v) : v)} />
                  <Legend wrapperStyle={{ fontSize: '12px' }} />
                  <Bar dataKey="volume" name="Weekly Volume (INR)" fill="#38bdf8" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </>
        )}
      </div>

      {/* Model Performance Evaluation (Real Predictions vs Segregated Labels) */}
      <div className="fg-panel p-5 space-y-4">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <h2 className="flex items-center gap-2 text-base font-bold text-slate-900">
              <Target className="h-4 w-4 text-blue-600" /> Rule-Based Detection Performance (Evaluation Unit: {(metrics as any).evaluation_unit || 'accounts'})
            </h2>
            <p className="mt-1 max-w-3xl text-xs text-slate-600">{metrics.leakage_note}</p>
            {metrics.has_ground_truth && (
              <p className="mt-1 font-mono text-[11px] text-slate-500">
                Scope: <strong>{(metrics as any).dataset_scope || 'combined'}</strong> · Test-set size:{' '}
                <strong>{(metrics as any).test_set_size ?? (cm.true_positives + cm.false_positives + cm.false_negatives + cm.true_negatives)}</strong> accounts{' '}
                (pos: {(metrics as any).positive_count ?? (cm.true_positives + cm.false_negatives)}, neg: {(metrics as any).negative_count ?? (cm.true_negatives + cm.false_positives)}) ·{' '}
                Engine: <strong>{(metrics as any).engine_version || '—'}</strong> · Thresholds: Med ≥ {(metrics as any).medium_threshold ?? 38} / High ≥ {(metrics as any).high_threshold ?? 68}
              </p>
            )}
          </div>
          {metrics.latest_run && (
            <span className="rounded-md border border-slate-200 bg-slate-50 px-3 py-1 font-mono text-[11px] text-slate-700">
              {metrics.latest_run.run_id} · {metrics.latest_run.duration_ms.toFixed(0)} ms
            </span>
          )}
        </div>

        {!metrics.has_ground_truth ? (
          <p className="text-xs text-slate-500">Not available — no segregated ground-truth labels found in current dataset.</p>
        ) : (
          <div className="space-y-4">
            <div className="grid grid-cols-1 gap-5 lg:grid-cols-3">
              <div className="grid grid-cols-2 gap-3 lg:col-span-2">
                <div className="rounded-lg border border-blue-200 bg-blue-50/60 p-4">
                  <p className="text-[11px] font-medium uppercase text-slate-500">Precision (Accounts)</p>
                  <p className="mt-1 font-mono text-3xl font-bold text-blue-700">{metrics.precision != null ? `${(metrics.precision * 100).toFixed(1)}%` : 'Not available'}</p>
                </div>
                <div className="rounded-lg border border-emerald-200 bg-emerald-50/60 p-4">
                  <p className="text-[11px] font-medium uppercase text-slate-500">Recall (Accounts)</p>
                  <p className="mt-1 font-mono text-3xl font-bold text-emerald-700">{metrics.recall != null ? `${(metrics.recall * 100).toFixed(1)}%` : 'Not available'}</p>
                </div>
                <div className="rounded-lg border border-slate-200 bg-slate-50 p-4">
                  <p className="text-[11px] font-medium uppercase text-slate-500">F1-Score (Accounts)</p>
                  <p className="mt-1 font-mono text-3xl font-bold text-slate-900">{metrics.f1_score != null ? `${(metrics.f1_score * 100).toFixed(1)}%` : 'Not available'}</p>
                </div>
                <div className="rounded-lg border border-amber-200 bg-amber-50/60 p-4">
                  <p className="text-[11px] font-medium uppercase text-slate-500">False Positives (FPR)</p>
                  <p className="mt-1 font-mono text-3xl font-bold text-amber-700">
                    {cm.false_positives}{' '}
                    <span className="text-sm font-medium text-amber-800">
                      ({(metrics as any).false_positive_rate != null ? `${(((metrics as any).false_positive_rate) * 100).toFixed(2)}%` : '—'})
                    </span>
                  </p>
                </div>
              </div>
              <div className="rounded-lg border border-slate-200 bg-slate-50 p-4">
                <p className="mb-3 text-center text-xs font-semibold uppercase text-slate-700">Confusion Matrix (Accounts)</p>
                <div className="grid grid-cols-3 gap-2 text-center text-xs">
                  <div />
                  <div className="text-[10px] text-slate-500">Pred Flag</div>
                  <div className="text-[10px] text-slate-500">Pred Clear</div>
                  <div className="flex items-center justify-end pr-1 text-[10px] text-slate-500">Actual Susp</div>
                  <div className="rounded-md border border-emerald-200 bg-emerald-50 py-2.5"><p className="font-mono text-lg font-bold text-emerald-700">{cm.true_positives}</p><p className="text-[10px] text-slate-600">TP</p></div>
                  <div className="rounded-md border border-red-200 bg-red-50 py-2.5"><p className="font-mono text-lg font-bold text-red-700">{cm.false_negatives}</p><p className="text-[10px] text-slate-600">FN</p></div>
                  <div className="flex items-center justify-end pr-1 text-[10px] text-slate-500">Actual Clean</div>
                  <div className="rounded-md border border-amber-200 bg-amber-50 py-2.5"><p className="font-mono text-lg font-bold text-amber-700">{cm.false_positives}</p><p className="text-[10px] text-slate-600">FP</p></div>
                  <div className="rounded-md border border-blue-200 bg-blue-50 py-2.5"><p className="font-mono text-lg font-bold text-blue-700">{cm.true_negatives}</p><p className="text-[10px] text-slate-600">TN</p></div>
                </div>
              </div>
            </div>

            {(metrics as any).breakdown && Object.keys((metrics as any).breakdown).length > 0 && (
              <div className="overflow-x-auto rounded-md border border-slate-200">
                <table className="w-full text-left text-xs">
                  <thead className="bg-slate-50 text-[10px] font-semibold uppercase text-slate-500">
                    <tr>
                      <th className="px-3 py-2">Dataset Scope</th>
                      <th className="px-3 py-2">Eval Unit</th>
                      <th className="px-3 py-2 text-right">Accounts (Pos/Neg)</th>
                      <th className="px-3 py-2 text-right">Precision</th>
                      <th className="px-3 py-2 text-right">Recall</th>
                      <th className="px-3 py-2 text-right">F1</th>
                      <th className="px-3 py-2 text-right">FPR</th>
                      <th className="px-3 py-2 text-right">TP / FP / FN / TN</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {Object.entries((metrics as any).breakdown).map(([scope, d]: [string, any]) => (
                      <tr key={scope}>
                        <td className="px-3 py-2 font-mono font-semibold text-slate-800">{scope}</td>
                        <td className="px-3 py-2 text-slate-600">{d.evaluation_unit}</td>
                        <td className="px-3 py-2 text-right font-mono">{d.test_set_size} ({d.positive_count}/{d.negative_count})</td>
                        <td className="px-3 py-2 text-right font-mono">{(d.precision * 100).toFixed(1)}%</td>
                        <td className="px-3 py-2 text-right font-mono">{(d.recall * 100).toFixed(1)}%</td>
                        <td className="px-3 py-2 text-right font-mono font-bold text-blue-700">{(d.f1_score * 100).toFixed(1)}%</td>
                        <td className="px-3 py-2 text-right font-mono">{(d.false_positive_rate * 100).toFixed(2)}%</td>
                        <td className="px-3 py-2 text-right font-mono text-slate-600">{d.true_positives} / {d.false_positives} / {d.false_negatives} / {d.true_negatives}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        )}
      </div>

      {/* Merchant Protection Check */}
      <div className="fg-panel p-5">
        <div className="flex items-center justify-between gap-2">
          <div>
            <h3 className="flex items-center gap-2 text-sm font-bold text-white">
              <Store className="h-4 w-4 text-cyan-400" /> Legitimate High-Volume Merchant Protection
            </h3>
            <p className="text-xs text-slate-400">High transaction volume alone is not sufficient evidence of suspicious activity.</p>
          </div>
          <span className="inline-flex items-center gap-1 rounded-full border border-emerald-500/30 bg-emerald-500/10 px-3 py-1 text-xs font-medium text-emerald-300">
            <ShieldCheck className="h-3.5 w-3.5" />
            {analytics.merchant_check.filter((m) => !m.is_flagged).length}/{analytics.merchant_check.length} Clear
          </span>
        </div>
        <div className="mt-3 overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-slate-800 text-[10px] uppercase text-slate-400">
              <tr>
                <th className="py-2 pr-4">Merchant</th>
                <th className="py-2 pr-4">Bank</th>
                <th className="py-2 pr-4 text-right">Tx Count</th>
                <th className="py-2 pr-4 text-right">Inflow</th>
                <th className="py-2 pr-4 text-right">Risk Score</th>
                <th className="py-2 text-right">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60">
              {analytics.merchant_check.map((m) => (
                <tr key={m.account_id}>
                  <td className="py-2 pr-4">
                    <Link to={`/accounts/${m.account_id}`} className="font-mono font-semibold text-cyan-300 hover:underline">
                      {m.account_id}
                    </Link>{' '}
                    <span className="text-slate-300">{m.account_name}</span>
                  </td>
                  <td className="py-2 pr-4 font-mono text-slate-400">{m.bank_code}</td>
                  <td className="py-2 pr-4 text-right font-mono text-white">{m.tx_count}</td>
                  <td className="py-2 pr-4 text-right font-mono text-emerald-300">{formatCurrency(m.inflow)}</td>
                  <td className="py-2 pr-4 text-right font-mono text-slate-200">{m.risk_score.toFixed(1)}</td>
                  <td className="py-2 text-right"><RiskBadge category={m.risk_category} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Volume Trends & Risk Histogram */}
      <div className="grid grid-cols-1 gap-5 xl:grid-cols-2">
        <div className="fg-panel p-5">
          <h3 className="flex items-center gap-2 text-sm font-bold text-white">
            <Activity className="h-4 w-4 text-cyan-400" /> Score Distribution Histogram
          </h3>
          <div className="mt-3 h-56">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={analytics.score_distribution}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                <XAxis dataKey="range" tick={{ fill: '#94a3b8', fontSize: 11 }} />
                <YAxis tick={{ fill: '#94a3b8', fontSize: 11 }} />
                <Tooltip contentStyle={TOOLTIP_STYLE} />
                <Legend wrapperStyle={{ fontSize: '12px' }} />
                <Bar dataKey="normal" name="Normal" stackId="a" fill="#10b981" />
                <Bar dataKey="merchants" name="Merchants" stackId="a" fill="#22d3ee" />
                <Bar dataKey="suspicious" name="Flagged" stackId="a" fill="#f43f5e" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
        <div className="fg-panel p-5">
          <h3 className="text-sm font-bold text-white">Daily Total vs Flagged Volume (INR)</h3>
          <div className="mt-3 h-56">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={analytics.volume_trends.map((d) => ({ ...d, label: formatShortDate(d.date) }))}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                <XAxis dataKey="label" tick={{ fill: '#94a3b8', fontSize: 11 }} />
                <YAxis tick={{ fill: '#94a3b8', fontSize: 11 }} tickFormatter={(v) => formatCurrency(v, true)} />
                <Tooltip contentStyle={TOOLTIP_STYLE} formatter={(v: number) => formatCurrency(v)} />
                <Legend wrapperStyle={{ fontSize: '12px' }} />
                <Area type="monotone" dataKey="total_volume" name="Total Volume" stroke="#38bdf8" fill="#38bdf8" fillOpacity={0.18} />
                <Area type="monotone" dataKey="flagged_volume" name="Flagged Volume" stroke="#f43f5e" fill="#f43f5e" fillOpacity={0.25} />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>
    </div>
  );
};
