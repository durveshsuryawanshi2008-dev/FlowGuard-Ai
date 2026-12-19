import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { FlaskConical, Play, RotateCcw, CheckCircle2, AlertCircle, ShieldAlert, Store } from 'lucide-react';
import { api } from '../services/api';
import type { ScenarioCatalogItem } from '../types';
import { RiskBadge } from '../components/RiskBadge';
import { EmptyState, LoadingSpinner } from '../components/EmptyState';

export const ScenarioLabPage: React.FC = () => {
  const [scenarios, setScenarios] = useState<ScenarioCatalogItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [busyKey, setBusyKey] = useState<string | null>(null);
  const [allowDuplicate, setAllowDuplicate] = useState(false);
  const [feedback, setFeedback] = useState<{ type: 'ok' | 'err'; text: string } | null>(null);

  const load = () => {
    setLoading(true);
    api
      .getScenarios()
      .then((res) => setScenarios(res.items))
      .catch((err) => setFeedback({ type: 'err', text: err.message }))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    load();
  }, []);

  const handleRun = (key: string) => {
    setBusyKey(key);
    setFeedback(null);
    api
      .runScenario(key, allowDuplicate)
      .then((res) => {
        setFeedback({
          type: 'ok',
          text: `Executed "${res.scenario_name}" (${res.scenario_tag}): created ${res.summary.accounts_created} accounts & ${res.summary.transactions_created} txns. Real detection flagged ${res.summary.flagged_count} accounts (${res.summary.detected_reason_codes.join(', ') || 'none'}).`,
        });
        load();
      })
      .catch((err) => setFeedback({ type: 'err', text: err.message }))
      .finally(() => setBusyKey(null));
  };

  const handleReset = (tag: string, name: string) => {
    setBusyKey(tag);
    setFeedback(null);
    api
      .resetScenario(tag)
      .then((res) => {
        setFeedback({
          type: 'ok',
          text: `Reset "${name}" (${tag}): removed ${res.deleted.accounts_deleted} accounts & ${res.deleted.transactions_deleted} txns. IBM AMLSim and other demo records were untouched.`,
        });
        load();
      })
      .catch((err) => setFeedback({ type: 'err', text: err.message }))
      .finally(() => setBusyKey(null));
  };

  if (loading && scenarios.length === 0) return <LoadingSpinner label="Loading Scenario Lab..." />;

  return (
    <div className="space-y-6">
      <div className="fg-panel flex flex-col justify-between gap-4 bg-gradient-to-r from-navy-900 to-cyan-950/30 p-5 sm:flex-row sm:items-center">
        <div>
          <span className="inline-flex items-center gap-1.5 rounded-full border border-cyan-500/35 bg-cyan-500/10 px-2.5 py-0.5 text-[10px] font-bold uppercase tracking-wider text-cyan-300">
            <FlaskConical className="h-3 w-3" /> Live Demo Lab
          </span>
          <h2 className="mt-2 text-lg font-bold text-white">Repeatable Hackathon Scenario Lab</h2>
          <p className="mt-1 text-xs text-slate-400">
            Generate isolated synthetic scenarios, run the real NetworkX + Isolation Forest engine,
            and reset only that scenario without affecting imported IBM AMLSim data.
          </p>
        </div>
        <label className="flex shrink-0 cursor-pointer items-center gap-2 rounded-lg border border-slate-700 bg-navy-950 px-3 py-2 text-xs text-slate-200">
          <input
            type="checkbox"
            checked={allowDuplicate}
            onChange={(e) => setAllowDuplicate(e.target.checked)}
            className="rounded border-slate-600 bg-navy-900 text-cyan-500"
          />
          Allow duplicate runs
        </label>
      </div>

      {feedback && (
        <div
          className={`flex items-start gap-2.5 rounded-xl border px-4 py-3 text-xs ${
            feedback.type === 'ok'
              ? 'border-emerald-500/35 bg-emerald-500/10 text-emerald-200'
              : 'border-rose-500/35 bg-rose-500/10 text-rose-200'
          }`}
        >
          {feedback.type === 'ok' ? (
            <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-400" />
          ) : (
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-400" />
          )}
          <span>{feedback.text}</span>
        </div>
      )}

      {scenarios.length === 0 ? (
        <EmptyState />
      ) : (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          {scenarios.map((s) => {
            const catStyle =
              s.category === 'legitimate'
                ? 'border-emerald-500/35 bg-emerald-500/10 text-emerald-300'
                : s.category === 'suspicious'
                  ? 'border-rose-500/35 bg-rose-500/10 text-rose-300'
                  : 'border-amber-500/35 bg-amber-500/10 text-amber-300';
            const Icon = s.category === 'legitimate' ? Store : ShieldAlert;

            return (
              <div key={s.key} className="fg-panel flex flex-col justify-between p-5">
                <div>
                  <div className="flex items-start justify-between gap-3">
                    <div className="flex items-center gap-2.5">
                      <Icon className="h-4 w-4 text-cyan-400" />
                      <h3 className="text-sm font-bold text-white">{s.name}</h3>
                    </div>
                    <span className={`rounded-full border px-2 py-0.5 text-[10px] font-semibold uppercase ${catStyle}`}>
                      {s.category}
                    </span>
                  </div>
                  <p className="mt-2 text-xs leading-relaxed text-slate-400">{s.description}</p>

                  {/* Active Runs */}
                  {s.active_runs.length > 0 && (
                    <div className="mt-4 space-y-2.5">
                      {s.active_runs.map((run) => (
                        <div
                          key={run.scenario_tag}
                          className="rounded-lg border border-slate-800 bg-navy-950/75 p-3 text-xs space-y-2"
                        >
                          <div className="flex items-center justify-between gap-2">
                            <span className="font-mono text-[11px] font-bold text-cyan-300">
                              {run.scenario_tag}
                            </span>
                            <button
                              disabled={busyKey !== null}
                              onClick={() => handleReset(run.scenario_tag, s.name)}
                              className="inline-flex items-center gap-1 rounded border border-rose-500/35 bg-rose-500/10 px-2 py-0.5 text-[10px] font-semibold text-rose-300 hover:bg-rose-500/20"
                            >
                              <RotateCcw className="h-3 w-3" /> Reset Scenario
                            </button>
                          </div>
                          <p className="text-[11px] text-slate-400">
                            {run.accounts_created} accts · {run.transactions_created} txns ·{' '}
                            <strong className={run.detected_summary.flagged_count > 0 ? 'text-rose-300' : 'text-emerald-300'}>
                              {run.detected_summary.flagged_count} flagged
                            </strong>
                          </p>
                          {run.detected_summary.detected_reason_codes.length > 0 && (
                            <div className="flex flex-wrap gap-1">
                              {run.detected_summary.detected_reason_codes.map((code) => (
                                <span
                                  key={code}
                                  className="rounded border border-rose-500/30 bg-rose-500/10 px-1.5 py-0.5 font-mono text-[9px] text-rose-200"
                                >
                                  {code}
                                </span>
                              ))}
                            </div>
                          )}
                          <div className="flex flex-wrap gap-1.5 pt-1">
                            {run.detected_summary.all_accounts.slice(0, 6).map((a) => (
                              <Link
                                key={a.account_id}
                                to={`/accounts/${a.account_id}`}
                                className="inline-flex items-center gap-1 rounded bg-slate-800/80 px-1.5 py-0.5 font-mono text-[10px] text-cyan-300 hover:bg-slate-700"
                              >
                                {a.account_id}
                                <span className="opacity-75">({a.risk_score.toFixed(0)})</span>
                              </Link>
                            ))}
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                </div>

                <div className="mt-4 flex items-center justify-between border-t border-slate-800/70 pt-3">
                  <RiskBadge category={s.category === 'legitimate' ? 'Low Risk' : s.category === 'suspicious' ? 'High Risk' : 'Medium Risk'} />
                  <button
                    disabled={busyKey !== null}
                    onClick={() => handleRun(s.key)}
                    className="fg-btn-primary py-1.5 text-xs"
                  >
                    <Play className="h-3.5 w-3.5" />
                    {busyKey === s.key ? 'Running...' : 'Run Scenario'}
                  </button>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
};
