import React, { useEffect, useState } from 'react';
import { Sliders, Globe2, Activity, Info, AlertTriangle, CheckCircle2 } from 'lucide-react';
import {
  ResponsiveContainer,
  LineChart,
  Line,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
} from 'recharts';
import { api, formatCurrency } from '../services/api';

const TOOLTIP_STYLE = {
  backgroundColor: '#ffffff',
  borderColor: '#e2e8f0',
  borderRadius: '8px',
  fontSize: '12px',
  color: '#0f172a',
  boxShadow: '0 4px 12px rgba(15,23,42,0.08)',
};

const fmtPct = (v: number | null | undefined, digits = 1) =>
  v == null ? 'Not available' : `${(v * 100).toFixed(digits)}%`;

export const AnalyticsV5Sections: React.FC = () => {
  // Feature 4 — Risk Threshold Simulator
  const [simThreshold, setSimThreshold] = useState(38);
  const [simScope, setSimScope] = useState('demo_generated');
  const [simScoreMode, setSimScoreMode] = useState('risk_score');
  const [simData, setSimData] = useState<any | null>(null);

  // Feature 5 — Cross-Bank Money Corridor Intelligence
  const [corBank, setCorBank] = useState('ALL');
  const [corDate, setCorDate] = useState('all');
  const [corData, setCorData] = useState<any | null>(null);

  // Feature 7 — Model Drift & Data Quality Monitoring
  const [driftData, setDriftData] = useState<any | null>(null);

  useEffect(() => {
    api
      .simulateThreshold({
        threshold: simThreshold,
        dataset_scope: simScope,
        score_mode: simScoreMode,
      })
      .then(setSimData)
      .catch(() => {});
  }, [simThreshold, simScope, simScoreMode]);

  useEffect(() => {
    api
      .getCorridors({ date_filter: corDate, bank: corBank })
      .then(setCorData)
      .catch(() => {});
  }, [corDate, corBank]);

  useEffect(() => {
    api.getDriftMonitoring().then(setDriftData).catch(() => {});
  }, []);

  // Build circular SVG layout coordinates for all 10 fictional banks
  const bankNodes = (corData?.banks || []).map((b: any, i: number, arr: any[]) => {
    const ang = (2 * Math.PI * i) / Math.max(1, arr.length) - Math.PI / 2;
    return {
      ...b,
      x: 210 + Math.cos(ang) * 145,
      y: 165 + Math.sin(ang) * 120,
    };
  });
  const bankPosMap = new Map<string, any>(bankNodes.map((b: any) => [b.bank_code, b]));

  return (
    <div className="space-y-6">
      {/* Feature 4: Risk Threshold Simulator */}
      <div className="fg-panel p-5 space-y-4">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h2 className="flex items-center gap-2 text-base font-bold text-slate-900">
              <Sliders className="h-4 w-4 text-blue-600" /> Risk Threshold Simulator (Read-Only)
            </h2>
            <p className="text-xs text-slate-500">
              Explore alert-volume and precision/recall trade-offs against segregated ground-truth labels without changing production thresholds.
            </p>
          </div>
          <div className="flex flex-wrap gap-2 text-xs">
            <select value={simScope} onChange={(e) => setSimScope(e.target.value)} className="fg-select py-1.5 text-xs">
              <option value="demo_generated">Demo Generated (1,000 accts)</option>
              <option value="combined">Combined (1,113 accts)</option>
              <option value="ibm_amlsim">IBM AMLSim (113 accts)</option>
            </select>
            <select value={simScoreMode} onChange={(e) => setSimScoreMode(e.target.value)} className="fg-select py-1.5 text-xs">
              <option value="risk_score">Alert Risk Score</option>
              <option value="rule_score">Rule-Only Score</option>
              <option value="ml_score">Supervised ML Score</option>
            </select>
          </div>
        </div>

        {simData && (
          <>
            <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
              {(simData.profiles || []).map((p: any) => (
                <button
                  key={p.id}
                  onClick={() => setSimThreshold(p.threshold)}
                  className={`rounded-lg border p-3 text-left transition ${
                    Math.abs(simThreshold - p.threshold) < 0.5
                      ? 'border-blue-500 bg-blue-50/70 ring-1 ring-blue-300'
                      : 'border-slate-200 bg-slate-50 hover:bg-white'
                  }`}
                >
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-bold text-slate-900">{p.label}</span>
                    <span className="font-mono text-xs font-semibold text-blue-700">≥ {p.threshold}</span>
                  </div>
                  <p className="mt-0.5 text-[11px] text-slate-600">{p.description}</p>
                  <p className="mt-1.5 font-mono text-[10px] text-slate-700">
                    Alerts: {p.metrics.total_alerts ?? '—'} · P: {fmtPct(p.metrics.precision)} · R: {fmtPct(p.metrics.recall)} · F1: {fmtPct(p.metrics.f1_score)}
                  </p>
                </button>
              ))}
            </div>

            <div className="flex flex-wrap items-center gap-4 rounded-lg border border-slate-200 bg-slate-50 px-4 py-3 text-xs">
              <label className="font-semibold text-slate-800 whitespace-nowrap">
                Custom Threshold: <span className="font-mono text-blue-700">≥ {simThreshold}</span>
              </label>
              <input
                type="range"
                min={15}
                max={90}
                step={1}
                value={simThreshold}
                onChange={(e) => setSimThreshold(Number(e.target.value))}
                className="flex-1 min-w-[180px] accent-blue-600"
              />
              <span className="font-mono text-[11px] text-slate-500">
                Unit: {simData.evaluation_unit} · Test Set: {simData.test_set_size} (Pos {simData.positive_count} / Neg {simData.negative_count})
              </span>
            </div>

            <div className="grid grid-cols-2 gap-3 sm:grid-cols-5 lg:grid-cols-9 text-center text-xs">
              {[
                ['Alerts', simData.metrics.total_alerts ?? 'Not available', 'text-slate-900'],
                ['TP', simData.metrics.true_positives ?? 'Not available', 'text-emerald-700'],
                ['FP', simData.metrics.false_positives ?? 'Not available', 'text-amber-700'],
                ['TN', simData.metrics.true_negatives ?? 'Not available', 'text-blue-700'],
                ['FN', simData.metrics.false_negatives ?? 'Not available', 'text-red-700'],
                ['Precision', fmtPct(simData.metrics.precision), 'text-blue-700'],
                ['Recall', fmtPct(simData.metrics.recall), 'text-emerald-700'],
                ['F1', fmtPct(simData.metrics.f1_score), 'text-slate-900'],
                ['FPR', fmtPct(simData.metrics.false_positive_rate, 2), 'text-amber-700'],
              ].map(([lbl, val, cls]) => (
                <div key={String(lbl)} className="rounded-md border border-slate-200 bg-white p-2">
                  <p className="text-[10px] uppercase text-slate-500">{lbl}</p>
                  <p className={`mt-0.5 font-mono text-sm font-bold ${cls}`}>{val}</p>
                </div>
              ))}
            </div>

            <div className="h-52">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={simData.curve || []}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis dataKey="threshold" tick={{ fill: '#64748b', fontSize: 10 }} />
                  <YAxis domain={[0, 100]} tick={{ fill: '#64748b', fontSize: 10 }} unit="%" />
                  <Tooltip contentStyle={TOOLTIP_STYLE} />
                  <Legend wrapperStyle={{ fontSize: '11px' }} />
                  <Line type="monotone" dataKey="precision" name="Precision (%)" stroke="#2563eb" strokeWidth={2} dot={false} />
                  <Line type="monotone" dataKey="recall" name="Recall (%)" stroke="#059669" strokeWidth={2} dot={false} />
                  <Line type="monotone" dataKey="f1" name="F1-Score (%)" stroke="#0f172a" strokeWidth={2} dot={false} />
                </LineChart>
              </ResponsiveContainer>
            </div>
            <p className="text-[11px] text-slate-500 flex items-center gap-1.5">
              <Info className="h-3.5 w-3.5 text-blue-600 shrink-0" /> {simData.read_only_notice}
            </p>
          </>
        )}
      </div>

      {/* Feature 5: Cross-Bank Money Corridor Intelligence */}
      {corData && (
        <div className="fg-panel p-5 space-y-4">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <h2 className="flex items-center gap-2 text-base font-bold text-slate-900">
                <Globe2 className="h-4 w-4 text-blue-600" /> Cross-Bank Money Corridor Intelligence ({corData.banks_count} Fictional Banks)
              </h2>
              <p className="text-xs text-slate-500">{corData.note}</p>
            </div>
            <div className="flex flex-wrap gap-2 text-xs">
              <select value={corBank} onChange={(e) => setCorBank(e.target.value)} className="fg-select py-1.5 text-xs">
                <option value="ALL">All 10 Banks</option>
                {(corData.banks || []).map((b: any) => (
                  <option key={b.bank_code} value={b.bank_code}>{b.bank_code} — {b.bank_name}</option>
                ))}
              </select>
              <select value={corDate} onChange={(e) => setCorDate(e.target.value)} className="fg-select py-1.5 text-xs">
                <option value="all">All Time</option>
                <option value="last_7_days">Last 7 Days</option>
                <option value="last_30_days">Last 30 Days</option>
                <option value="last_90_days">Last 90 Days</option>
              </select>
            </div>
          </div>

          <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
            {/* Interactive SVG Bank-to-Bank Graph */}
            <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 lg:col-span-5">
              <p className="mb-1 text-[11px] font-semibold text-slate-700">Interactive Bank Corridor Map (click any bank)</p>
              <svg viewBox="0 0 420 330" className="w-full h-72">
                {(corData.corridors || []).slice(0, 32).map((c: any) => {
                  const s = bankPosMap.get(c.sender_bank);
                  const d = bankPosMap.get(c.receiver_bank);
                  if (!s || !d) return null;
                  const active = corBank === 'ALL' || corBank === c.sender_bank || corBank === c.receiver_bank;
                  const stroke =
                    c.context_status === 'elevated_alert_density'
                      ? '#dc2626'
                      : c.flagged_tx_count > 0
                        ? '#f59e0b'
                        : '#93c5fd';
                  return (
                    <line
                      key={`${c.sender_bank}-${c.receiver_bank}`}
                      x1={s.x}
                      y1={s.y}
                      x2={d.x}
                      y2={d.y}
                      stroke={stroke}
                      strokeWidth={Math.min(4, Math.max(0.8, c.flagged_tx_count > 0 ? 1.8 : 1.0))}
                      opacity={active ? (c.context_status === 'elevated_alert_density' ? 0.9 : 0.45) : 0.08}
                    />
                  );
                })}
                {bankNodes.map((b: any) => {
                  const sel = corBank === b.bank_code;
                  return (
                    <g
                      key={b.bank_code}
                      onClick={() => setCorBank((cur) => (cur === b.bank_code ? 'ALL' : b.bank_code))}
                      className="cursor-pointer"
                    >
                      <circle
                        cx={b.x}
                        cy={b.y}
                        r={sel ? 22 : 18}
                        fill={sel ? '#1d4ed8' : '#ffffff'}
                        stroke={sel ? '#1e3a8a' : '#2563eb'}
                        strokeWidth={sel ? 2.5 : 1.6}
                      />
                      <text
                        x={b.x}
                        y={b.y + 4}
                        textAnchor="middle"
                        fontSize="9"
                        fontWeight="700"
                        fontFamily="JetBrains Mono, monospace"
                        fill={sel ? '#ffffff' : '#0f172a'}
                      >
                        {b.bank_code}
                      </text>
                    </g>
                  );
                })}
              </svg>
              <div className="mt-1 flex flex-wrap gap-3 text-[10px] text-slate-600 justify-center">
                <span className="flex items-center gap-1"><span className="h-2 w-2 rounded-full bg-red-600" /> Elevated Alert Density (z≥1.5)</span>
                <span className="flex items-center gap-1"><span className="h-2 w-2 rounded-full bg-amber-500" /> Has Flagged Links</span>
                <span className="flex items-center gap-1"><span className="h-2 w-2 rounded-full bg-blue-300" /> Routine Flow</span>
              </div>
            </div>

            {/* Corridor Detail Table */}
            <div className="overflow-x-auto rounded-lg border border-slate-200 lg:col-span-7 max-h-80 overflow-y-auto">
              <table className="w-full text-left text-xs">
                <thead className="sticky top-0 bg-slate-50 text-[10px] font-semibold uppercase text-slate-500">
                  <tr>
                    <th className="px-3 py-2">Corridor</th>
                    <th className="px-3 py-2 text-right">Txns</th>
                    <th className="px-3 py-2 text-right">Total / Avg (INR)</th>
                    <th className="px-3 py-2 text-right">Accts / Alerts</th>
                    <th className="px-3 py-2 text-right">Flagged (z)</th>
                    <th className="px-3 py-2">Context</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {(corData.corridors || [])
                    .filter((c: any) => corBank === 'ALL' || c.sender_bank === corBank || c.receiver_bank === corBank)
                    .slice(0, 20)
                    .map((c: any) => (
                      <tr key={`${c.sender_bank}-${c.receiver_bank}`} className="hover:bg-slate-50">
                        <td className="px-3 py-2 font-mono font-semibold text-blue-700 whitespace-nowrap">{c.sender_bank} → {c.receiver_bank}</td>
                        <td className="px-3 py-2 text-right font-mono">{c.tx_count}</td>
                        <td className="px-3 py-2 text-right font-mono whitespace-nowrap">
                          {formatCurrency(c.total_volume, true)} <span className="text-[10px] text-slate-400">/ {formatCurrency(c.avg_tx_value, true)}</span>
                        </td>
                        <td className="px-3 py-2 text-right font-mono">{c.connected_accounts} / <span className="text-amber-700">{c.alerts_count}</span></td>
                        <td className="px-3 py-2 text-right font-mono">
                          {c.flagged_tx_count} <span className="text-[10px] text-slate-400">({c.baseline_z_score >= 0 ? '+' : ''}{c.baseline_z_score})</span>
                        </td>
                        <td className="px-3 py-2 whitespace-nowrap">
                          <span className={`rounded-full border px-2 py-0.5 text-[10px] font-semibold ${
                            c.context_status === 'elevated_alert_density'
                              ? 'border-red-200 bg-red-50 text-red-700'
                              : c.context_status === 'watch'
                                ? 'border-amber-200 bg-amber-50 text-amber-800'
                                : 'border-emerald-200 bg-emerald-50 text-emerald-700'
                          }`}>
                            {c.context_status === 'elevated_alert_density' ? 'Elevated Density' : c.context_status === 'watch' ? 'Watch' : 'Normal'}
                          </span>
                        </td>
                      </tr>
                    ))}
                </tbody>
              </table>
            </div>
          </div>

          {corData.selected_bank_detail?.weekly_volume?.length > 0 && (
            <div className="rounded-lg border border-slate-200 p-4">
              <p className="mb-2 text-xs font-semibold text-slate-900">
                Weekly Inter-Bank Corridor Volume — {corData.selected_bank_detail.bank_code} (INR)
              </p>
              <div className="h-44">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={corData.selected_bank_detail.weekly_volume}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis dataKey="week" tick={{ fill: '#64748b', fontSize: 10 }} />
                    <YAxis tick={{ fill: '#64748b', fontSize: 10 }} tickFormatter={(v) => formatCurrency(v, true)} />
                    <Tooltip contentStyle={TOOLTIP_STYLE} formatter={(v: number) => formatCurrency(v)} />
                    <Bar dataKey="volume" name="Volume (INR)" fill="#2563eb" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
          )}
        </div>
      )}

      {/* Feature 7: Model Drift & Data Quality Monitoring */}
      {driftData && driftData.available && (
        <div className="fg-panel p-5 space-y-4">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <h2 className="flex items-center gap-2 text-base font-bold text-slate-900">
                <Activity className="h-4 w-4 text-blue-600" /> Model Drift &amp; Data Quality Monitoring
              </h2>
              <p className="text-xs text-slate-500">
                Compares older Reference window ({driftData.reference_window.tx_count.toLocaleString()} txns) vs newest Recent window ({driftData.recent_window.tx_count.toLocaleString()} txns) using Population Stability Index (PSI).
              </p>
            </div>
            <span className={`inline-flex items-center gap-1 rounded-full border px-3 py-1 text-xs font-semibold ${
              driftData.overall_drift_status === 'significant_drift'
                ? 'border-amber-300 bg-amber-50 text-amber-800'
                : 'border-emerald-200 bg-emerald-50 text-emerald-700'
            }`}>
              {driftData.overall_drift_status === 'significant_drift' ? <AlertTriangle className="h-3.5 w-3.5" /> : <CheckCircle2 className="h-3.5 w-3.5" />}
              {driftData.overall_drift_status === 'significant_drift' ? 'Distribution Shift Detected' : 'Stable / Moderate Variation'}
            </span>
          </div>

          <div className="grid grid-cols-2 gap-3 sm:grid-cols-5 text-xs">
            <div className="rounded-md border border-slate-200 bg-slate-50 p-3 text-center">
              <p className="text-[10px] uppercase text-slate-500">Data Quality Score</p>
              <p className="mt-1 font-mono text-xl font-bold text-emerald-700">{driftData.data_quality.score}%</p>
            </div>
            <div className="rounded-md border border-slate-200 bg-slate-50 p-3 text-center">
              <p className="text-[10px] uppercase text-slate-500">Missing Rate</p>
              <p className="mt-1 font-mono text-xl font-bold text-slate-900">{driftData.data_quality.missing_value_rate_pct}%</p>
            </div>
            <div className="rounded-md border border-slate-200 bg-slate-50 p-3 text-center">
              <p className="text-[10px] uppercase text-slate-500">Invalid Amounts</p>
              <p className="mt-1 font-mono text-xl font-bold text-slate-900">{driftData.data_quality.invalid_amounts}</p>
            </div>
            <div className="rounded-md border border-slate-200 bg-slate-50 p-3 text-center">
              <p className="text-[10px] uppercase text-slate-500">Invalid Timestamps</p>
              <p className="mt-1 font-mono text-xl font-bold text-slate-900">{driftData.data_quality.invalid_timestamps}</p>
            </div>
            <div className="rounded-md border border-slate-200 bg-slate-50 p-3 text-center">
              <p className="text-[10px] uppercase text-slate-500">Duplicate Tx IDs</p>
              <p className="mt-1 font-mono text-xl font-bold text-slate-900">{driftData.data_quality.duplicate_tx_ids}</p>
            </div>
          </div>

          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            <div className="overflow-x-auto rounded-md border border-slate-200">
              <table className="w-full text-left text-xs">
                <thead className="bg-slate-50 text-[10px] uppercase text-slate-500">
                  <tr>
                    <th className="px-3 py-2">Feature</th>
                    <th className="px-3 py-2 text-right">Ref Mean</th>
                    <th className="px-3 py-2 text-right">Recent Mean</th>
                    <th className="px-3 py-2 text-right">Shift</th>
                    <th className="px-3 py-2 text-right">PSI</th>
                    <th className="px-3 py-2">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {(driftData.feature_drift || []).map((f: any) => (
                    <tr key={f.feature}>
                      <td className="px-3 py-2 font-medium text-slate-800">{f.feature}</td>
                      <td className="px-3 py-2 text-right font-mono">{f.reference_mean ?? '—'}</td>
                      <td className="px-3 py-2 text-right font-mono">{f.recent_mean ?? '—'}</td>
                      <td className="px-3 py-2 text-right font-mono">{f.mean_shift_pct != null ? `${f.mean_shift_pct >= 0 ? '+' : ''}${f.mean_shift_pct}%` : '—'}</td>
                      <td className="px-3 py-2 text-right font-mono font-semibold">{f.psi ?? 'N/A'}</td>
                      <td className="px-3 py-2">
                        <span className={`rounded-full border px-2 py-0.5 text-[10px] font-semibold ${
                          f.status === 'significant_drift'
                            ? 'border-red-200 bg-red-50 text-red-700'
                            : f.status === 'moderate_shift'
                              ? 'border-amber-200 bg-amber-50 text-amber-800'
                              : 'border-emerald-200 bg-emerald-50 text-emerald-700'
                        }`}>
                          {f.status.replace('_', ' ')}
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <div className="rounded-lg border border-slate-200 p-4">
              <p className="mb-2 text-xs font-semibold text-slate-900">Weekly Flagged Transaction Rate (%)</p>
              <div className="h-52">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={driftData.alert_rate_trend || []}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis dataKey="week" tick={{ fill: '#64748b', fontSize: 10 }} />
                    <YAxis tick={{ fill: '#64748b', fontSize: 10 }} unit="%" />
                    <Tooltip contentStyle={TOOLTIP_STYLE} />
                    <Line type="monotone" dataKey="flagged_rate_pct" name="Flagged Tx %" stroke="#dc2626" strokeWidth={2} />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </div>
          </div>

          <div className="rounded-md border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900">
            <strong>Important Distinction:</strong> {driftData.interpretation_note}
          </div>
        </div>
      )}
    </div>
  );
};
