import React, { useEffect, useMemo, useState } from 'react';
import { useNavigate, useParams, Link } from 'react-router-dom';
import {
  ReactFlow,
  Background,
  Controls,
  MarkerType,
  Handle,
  Position,
  type Node,
  type Edge,
  type NodeProps,
} from '@xyflow/react';
import '@xyflow/react/dist/style.css';
import {
  Search,
  Building2,
  ArrowUpRight,
  ArrowDownLeft,
  ShieldAlert,
  CalendarDays,
  GitBranch,
  Briefcase,
  ArrowUpDown,
  Info,
  Store,
  UserCheck,
  CheckCircle2,
  AlertTriangle,
  X,
} from 'lucide-react';
import {
  ResponsiveContainer,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
} from 'recharts';
import {
  api,
  datasetSourceLabel,
  formatCurrency,
  formatDateTime,
  formatShortDate,
} from '../services/api';
import type {
  AccountActivityData,
  AccountDetail,
  AccountSummary,
  FlowTraceData,
} from '../types';
import { RiskBadge, StatusBadge } from '../components/RiskBadge';
import { EmptyState, LoadingSpinner } from '../components/EmptyState';
import { ExplainAlertModal } from '../components/ExplainAlertModal';

const TOOLTIP_STYLE = {
  backgroundColor: '#ffffff',
  borderColor: '#e2e8f0',
  borderRadius: '8px',
  fontSize: '12px',
  color: '#0f172a',
  boxShadow: '0 4px 12px rgba(15,23,42,0.08)',
};

const DATE_PRESETS = [
  { id: 'today', label: 'Today' },
  { id: 'last_7_days', label: 'Last 7 days' },
  { id: 'last_30_days', label: 'Last 30 days' },
  { id: 'last_90_days', label: 'Last 90 days' },
  { id: 'custom', label: 'Custom' },
];

interface TraceNodePayload extends Record<string, unknown> {
  label: string;
  bank: string;
  bankColor: string;
  riskCategory: string;
  riskScore: number;
  isFocus: boolean;
  isMerchant: boolean;
}

const TraceNode: React.FC<NodeProps<Node<TraceNodePayload>>> = ({ data }) => {
  const border = data.isFocus
    ? 'border-cyan-400 bg-cyan-950/90 ring-2 ring-cyan-400/50'
    : data.isMerchant
      ? 'border-sky-400/70 bg-sky-950/80'
      : data.riskCategory === 'High Risk'
        ? 'border-rose-500 bg-rose-950/85'
        : data.riskCategory === 'Medium Risk'
          ? 'border-amber-400 bg-amber-950/80'
          : 'border-slate-600 bg-navy-900/95';
  return (
    <div className={`min-w-[146px] rounded-xl border-2 px-3 py-2 shadow-lg ${border}`}>
      <Handle type="target" position={Position.Left} className="!h-2 !w-2 !bg-cyan-400" />
      <div className="flex items-center justify-between gap-2">
        <span className="font-mono text-[11px] font-bold text-white">{data.label}</span>
        <span
          className="rounded px-1 py-0.5 font-mono text-[9px] font-bold"
          style={{ backgroundColor: `${data.bankColor}28`, color: data.bankColor }}
        >
          {data.bank}
        </span>
      </div>
      <div className="mt-1 flex items-center justify-between text-[10px] text-slate-300">
        <span>{data.isFocus ? 'Focus' : data.isMerchant ? 'Merchant' : data.riskCategory}</span>
        <span className="font-mono">{data.riskScore.toFixed(0)}</span>
      </div>
      <Handle type="source" position={Position.Right} className="!h-2 !w-2 !bg-blue-400" />
    </div>
  );
};

const TRACE_NODE_TYPES = { trace: TraceNode };

export const Account360Page: React.FC = () => {
  const { accountId } = useParams<{ accountId?: string }>();
  const navigate = useNavigate();

  // Left directory search
  const [directory, setDirectory] = useState<AccountSummary[]>([]);
  const [search, setSearch] = useState('');
  const [bankFilter, setBankFilter] = useState('ALL');
  const [typeFilter, setTypeFilter] = useState('all');
  const [sourceFilter, setSourceFilter] = useState('all');

  // Selected Account 360 state
  const [detail, setDetail] = useState<AccountDetail | null>(null);
  const [activity, setActivity] = useState<AccountActivityData | null>(null);
  const [flowTrace, setFlowTrace] = useState<FlowTraceData | null>(null);
  const [loadingDetail, setLoadingDetail] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [activeTab, setActiveTab] = useState<'activity' | 'transactions' | 'connected' | 'trace' | 'delayed' | 'counterparties' | 'baseline'>('activity');
  const [intel, setIntel] = useState<any | null>(null);
  const [insights, setInsights] = useState<any | null>(null);
  const [selectedTx, setSelectedTx] = useState<any | null>(null);
  const [datePreset, setDatePreset] = useState('last_30_days');
  const [customStart, setCustomStart] = useState('');
  const [customEnd, setCustomEnd] = useState('');
  const [txSearch, setTxSearch] = useState('');
  const [txSort, setTxSort] = useState<{ col: 'timestamp' | 'amount'; dir: 'asc' | 'desc' }>({
    col: 'timestamp',
    dir: 'desc',
  });

  // Open Investigation modal
  const [showCaseModal, setShowCaseModal] = useState(false);
  const [showExplain, setShowExplain] = useState(false);
  const [caseNotes, setCaseNotes] = useState('');
  const [caseAmount, setCaseAmount] = useState('');
  const [caseInvestigator, setCaseInvestigator] = useState('Investigator Demo-1');
  const [caseSavedMsg, setCaseSavedMsg] = useState<string | null>(null);

  const loadDirectory = () => {
    api
      .getAccounts({
        search: search || undefined,
        bank: bankFilter !== 'ALL' ? bankFilter : undefined,
        account_type: typeFilter !== 'all' ? typeFilter : undefined,
        dataset_source: sourceFilter !== 'all' ? sourceFilter : undefined,
        limit: 120,
      })
      .then((res) => {
        setDirectory(res.items);
        if (!accountId && res.items.length > 0) {
          navigate(`/accounts/${res.items[0].account_id}`, { replace: true });
        }
      })
      .catch(() => {});
  };

  useEffect(() => {
    const t = setTimeout(loadDirectory, 160);
    return () => clearTimeout(t);
  }, [search, bankFilter, typeFilter, sourceFilter]);

  useEffect(() => {
    if (!accountId) return;
    setLoadingDetail(true);
    setError(null);
    setCaseSavedMsg(null);
    Promise.all([
      api.getAccountDetail(accountId),
      api.getAccountFlowTrace(accountId, { hops: 3 }),
      api.getAccountIntelligence(accountId),
      api.getAccountInsights(accountId),
    ])
      .then(([det, trace, intelRes, insRes]) => {
        setDetail(det);
        setFlowTrace(trace);
        setIntel(intelRes);
        setInsights(insRes);
        setCaseAmount(String(Math.round(det.stats.total_out || 0)));
      })
      .catch((err) => setError(err.message))
      .finally(() => setLoadingDetail(false));
  }, [accountId]);

  useEffect(() => {
    if (!accountId) return;
    if (datePreset === 'custom' && (!customStart || !customEnd)) return;
    api
      .getAccountActivity(accountId, {
        date_filter: datePreset,
        start_date: datePreset === 'custom' ? customStart : undefined,
        end_date: datePreset === 'custom' ? customEnd : undefined,
      })
      .then(setActivity)
      .catch(() => {});
  }, [accountId, datePreset, customStart, customEnd]);

  const sortedTxs = useMemo(() => {
    if (!detail) return [];
    const list = detail.transactions.filter((tx) => {
      if (!txSearch.trim()) return true;
      const q = txSearch.toLowerCase();
      return (
        tx.transaction_id.toLowerCase().includes(q) ||
        tx.sender_account.toLowerCase().includes(q) ||
        tx.receiver_account.toLowerCase().includes(q) ||
        (tx.memo || '').toLowerCase().includes(q)
      );
    });
    return [...list].sort((a, b) => {
      if (txSort.col === 'amount') {
        return txSort.dir === 'asc' ? a.amount - b.amount : b.amount - a.amount;
      }
      return txSort.dir === 'asc'
        ? a.timestamp.localeCompare(b.timestamp)
        : b.timestamp.localeCompare(a.timestamp);
    });
  }, [detail, txSearch, txSort]);

  const { traceNodes, traceEdges } = useMemo(() => {
    if (!flowTrace) return { traceNodes: [] as Node<TraceNodePayload>[], traceEdges: [] as Edge[] };
    const byLevel = new Map<number, typeof flowTrace.nodes>();
    flowTrace.nodes.forEach((n) => {
      if (!byLevel.has(n.hop_level)) byLevel.set(n.hop_level, []);
      byLevel.get(n.hop_level)!.push(n);
    });
    const nodes: Node<TraceNodePayload>[] = [];
    Array.from(byLevel.keys())
      .sort((a, b) => a - b)
      .forEach((lvl) => {
        const list = byLevel.get(lvl) || [];
        list.forEach((n, idx) => {
          nodes.push({
            id: n.account_id,
            type: 'trace',
            position: { x: (lvl + 1) * 260, y: idx * 105 - (list.length * 52) + 220 },
            data: {
              label: n.account_id,
              bank: n.bank_code,
              bankColor: n.bank_color || '#38bdf8',
              riskCategory: n.risk_category,
              riskScore: n.risk_score,
              isFocus: n.account_id === flowTrace.focus_account,
              isMerchant: n.account_type === 'merchant',
            },
          });
        });
      });

    const edges: Edge[] = flowTrace.edges.map((e) => ({
      id: e.id,
      source: e.sender_account,
      target: e.receiver_account,
      animated: e.is_flagged,
      label: `${formatCurrency(e.total_amount, true)} · ${formatDateTime(e.latest_timestamp)}`,
      labelStyle: { fill: '#e2e8f0', fontSize: 9, fontFamily: 'JetBrains Mono, monospace' },
      labelBgStyle: { fill: '#070d1f', fillOpacity: 0.92, stroke: e.is_flagged ? '#f43f5e' : '#334155' },
      labelBgPadding: [4, 2] as [number, number],
      labelBgBorderRadius: 4,
      style: {
        stroke: e.is_flagged ? '#f43f5e' : '#38bdf8',
        strokeWidth: e.is_flagged ? 2.4 : 1.5,
      },
      markerEnd: {
        type: MarkerType.ArrowClosed,
        color: e.is_flagged ? '#f43f5e' : '#38bdf8',
      },
    }));
    return { traceNodes: nodes, traceEdges: edges };
  }, [flowTrace]);

  const handleCreateCase = () => {
    if (!detail) return;
    api
      .createCase({
        account_id: detail.account_id,
        assigned_investigator: caseInvestigator,
        notes: caseNotes,
        status: 'open',
        amount_under_review: Number(caseAmount) || 0,
        related_transactions: detail.transactions
          .filter((t) => t.status === 'flagged')
          .slice(0, 10)
          .map((t) => t.transaction_id),
      })
      .then((c) => {
        setShowCaseModal(false);
        setCaseNotes('');
        setCaseSavedMsg(`Case ${c.case_id} opened for ${detail.account_id}. Simulated frozen/recovered remain ₹0 until explicitly recorded.`);
        api.getAccountDetail(detail.account_id).then(setDetail);
      })
      .catch((err) => setError(err.message));
  };

  return (
    <div className="grid grid-cols-1 gap-5 xl:grid-cols-12">
      {/* Left Account Search & Directory */}
      <div className="fg-panel flex flex-col xl:col-span-4 h-[calc(100vh-140px)] min-h-[540px] overflow-hidden">
        <div className="border-b border-slate-800 p-4 space-y-2.5">
          <h2 className="text-sm font-bold text-white">Account Directory</h2>
          <div className="relative">
            <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-500" />
            <input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search ID, holder, or business..."
              className="fg-input w-full pl-9 text-xs"
            />
          </div>
          <div className="grid grid-cols-3 gap-1.5">
            <select
              value={bankFilter}
              onChange={(e) => setBankFilter(e.target.value)}
              className="fg-select px-2 py-1.5 text-[11px]"
            >
              <option value="ALL">All Banks</option>
              <option value="ABCL">ABCL</option>
              <option value="CSBL">CSBL</option>
              <option value="DNBL">DNBL</option>
              <option value="HDBL">HDBL</option>
              <option value="MCBL">MCBL</option>
              <option value="NGBL">NGBL</option>
              <option value="SPBL">SPBL</option>
              <option value="UCBL">UCBL</option>
              <option value="VFBL">VFBL</option>
              <option value="WPBL">WPBL</option>
            </select>
            <select
              value={typeFilter}
              onChange={(e) => setTypeFilter(e.target.value)}
              className="fg-select px-2 py-1.5 text-[11px]"
            >
              <option value="all">All Types</option>
              <option value="individual">Individual</option>
              <option value="salary">Salary</option>
              <option value="business">Business</option>
              <option value="merchant">Merchant</option>
            </select>
            <select
              value={sourceFilter}
              onChange={(e) => setSourceFilter(e.target.value)}
              className="fg-select px-2 py-1.5 text-[11px]"
            >
              <option value="all">All Sources</option>
              <option value="demo_generated">Demo INR</option>
              <option value="ibm_amlsim">IBM AMLSim</option>
              <option value="scenario_lab">Scenario Lab</option>
              <option value="csv_upload">CSV Import</option>
            </select>
          </div>
        </div>

        <div className="flex-1 divide-y divide-slate-800/60 overflow-y-auto">
          {directory.length === 0 ? (
            <p className="p-6 text-center text-xs text-slate-500">No matching accounts found.</p>
          ) : (
            directory.map((a) => {
              const selected = a.account_id === accountId;
              const badge = datasetSourceLabel(a.dataset_source);
              return (
                <button
                  key={a.account_id}
                  onClick={() => navigate(`/accounts/${a.account_id}`)}
                  className={`flex w-full items-center justify-between gap-2 px-4 py-3 text-left transition ${
                    selected
                      ? 'bg-cyan-500/12 border-l-2 border-cyan-400'
                      : 'hover:bg-navy-800/50 border-l-2 border-transparent'
                  }`}
                >
                  <div className="min-w-0">
                    <div className="flex items-center gap-1.5">
                      {a.account_type === 'merchant' ? (
                        <Store className="h-3.5 w-3.5 shrink-0 text-cyan-400" />
                      ) : a.is_flagged ? (
                        <ShieldAlert className="h-3.5 w-3.5 shrink-0 text-rose-400" />
                      ) : null}
                      <span className="font-mono text-xs font-bold text-cyan-300">
                        {a.account_id}
                      </span>
                      <span className={`rounded border px-1 py-0.5 text-[9px] font-semibold ${badge.cls}`}>
                        {badge.text}
                      </span>
                    </div>
                    <p className="mt-0.5 truncate text-xs text-slate-300">{a.account_name}</p>
                    <p className="text-[10px] text-slate-500">
                      {a.bank_code} · {a.account_type} · {a.tx_count} txns
                    </p>
                  </div>
                  <div className="shrink-0 text-right">
                    <RiskBadge category={a.risk_category} score={a.risk_score} />
                    <p className="mt-1 font-mono text-[11px] text-slate-300">
                      {formatCurrency(a.current_balance, true)}
                    </p>
                  </div>
                </button>
              );
            })
          )}
        </div>
      </div>

      {/* Right Account 360 Workspace */}
      <div className="space-y-5 xl:col-span-8">
        {loadingDetail ? (
          <LoadingSpinner label="Loading Account 360 intelligence..." />
        ) : error ? (
          <EmptyState error={error} />
        ) : !detail ? (
          <EmptyState
            title="Select an account"
            description="Choose any account on the left to inspect its full Account 360 profile, weekly IST activity, connected accounts, and 3-hop money flow trace."
          />
        ) : (
          <>
            {/* A. Account Summary Header */}
            <div className="fg-panel p-5">
              <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-start">
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-mono text-lg font-extrabold text-cyan-300">
                      {detail.account_id}
                    </span>
                    <RiskBadge category={detail.risk_category} score={detail.risk_score} />
                    <span
                      className={`rounded-full border px-2 py-0.5 text-[10px] font-semibold ${datasetSourceLabel(detail.dataset_source).cls}`}
                    >
                      {datasetSourceLabel(detail.dataset_source).text}
                    </span>
                    <StatusBadge status={detail.investigation_status === 'none' ? 'clear' : detail.investigation_status} />
                  </div>
                  <h2 className="mt-1 text-xl font-bold text-white">{detail.account_name}</h2>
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
                        <UserCheck className="h-3.5 w-3.5" /> KYC Verified
                      </span>
                    ) : (
                      <span className="inline-flex items-center gap-1 text-amber-400">
                        <AlertTriangle className="h-3.5 w-3.5" /> KYC Pending
                      </span>
                    )}
                    <span className="text-slate-500">Opened {formatDateTime(detail.opened_date)}</span>
                  </div>
                </div>
                <div className="flex shrink-0 flex-wrap gap-2">
                  <button onClick={() => setShowExplain(true)} className="fg-btn-secondary text-xs">
                    <ShieldAlert className="h-3.5 w-3.5 text-blue-600" />
                    Explain Alert
                  </button>
                  <button onClick={() => setShowCaseModal(true)} className="fg-btn-primary text-xs">
                    <Briefcase className="h-3.5 w-3.5" />
                    Open Case
                  </button>
                  {detail.cluster_id && (
                    <Link
                      to={`/network?cluster=${detail.cluster_id}`}
                      className="fg-btn-secondary text-xs"
                    >
                      Cluster {detail.cluster_id}
                    </Link>
                  )}
                </div>
              </div>

              {caseSavedMsg && (
                <div className="mt-3 flex items-center gap-2 rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-3 py-2 text-xs text-emerald-200">
                  <CheckCircle2 className="h-4 w-4 text-emerald-400" />
                  {caseSavedMsg}
                </div>
              )}

              {/* Financial KPIs (calculated from opening balance + credits - debits) */}
              <div className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
                <div className="rounded-xl border border-cyan-500/25 bg-navy-950/80 p-3">
                  <p className="text-[10px] uppercase tracking-wider text-slate-400">
                    Calculated Balance
                  </p>
                  <p className="mt-1 font-mono text-base font-bold text-white">
                    {formatCurrency(detail.stats.current_balance)}
                  </p>
                  <p className="text-[10px] text-slate-500">
                    Open {formatCurrency(detail.stats.opening_balance, true)}
                  </p>
                </div>
                <div className="rounded-xl border border-slate-800 bg-navy-950/70 p-3">
                  <p className="text-[10px] uppercase tracking-wider text-slate-400">
                    Total Received ({detail.stats.in_count})
                  </p>
                  <p className="mt-1 font-mono text-base font-bold text-emerald-300">
                    {formatCurrency(detail.stats.total_in)}
                  </p>
                </div>
                <div className="rounded-xl border border-slate-800 bg-navy-950/70 p-3">
                  <p className="text-[10px] uppercase tracking-wider text-slate-400">
                    Total Sent ({detail.stats.out_count})
                  </p>
                  <p className="mt-1 font-mono text-base font-bold text-rose-300">
                    {formatCurrency(detail.stats.total_out)}
                  </p>
                </div>
                <div className="rounded-xl border border-slate-800 bg-navy-950/70 p-3">
                  <p className="text-[10px] uppercase tracking-wider text-slate-400">Net Flow</p>
                  <p className="mt-1 font-mono text-base font-bold text-cyan-300">
                    {formatCurrency(detail.stats.net_flow)}
                  </p>
                </div>
                <div className="rounded-xl border border-slate-800 bg-navy-950/70 p-3">
                  <p className="text-[10px] uppercase tracking-wider text-slate-400">
                    Transactions
                  </p>
                  <p className="mt-1 font-mono text-base font-bold text-white">
                    {detail.stats.tx_count}
                  </p>
                  <p className="text-[10px] text-slate-500">
                    Rule {detail.rule_score.toFixed(0)} · ML {detail.anomaly_score.toFixed(0)}
                  </p>
                </div>
              </div>

              {/* v5.0 Account Metadata Strip + Investigator Insights */}
              {insights && (
                <div className="mt-4 space-y-3 border-t border-slate-200 pt-3">
                  <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-[11px] text-slate-600">
                    <span>Unique Counterparties: <strong className="font-mono text-slate-900">{insights.unique_counterparties}</strong></span>
                    <span>Connected Banks: <strong className="font-mono text-slate-900">{insights.connected_banks_count}</strong> ({(insights.connected_banks || []).join(', ')})</span>
                    <span>Avg Tx: <strong className="font-mono text-slate-900">{formatCurrency(insights.avg_tx_value)}</strong></span>
                    <span>Confidence: <strong className="text-slate-900">{insights.risk_confidence}</strong></span>
                    {insights.first_transaction_at && (
                      <span>Active: <strong className="font-mono text-slate-900">{formatShortDate(insights.first_transaction_at.slice(0, 10))} → {formatShortDate(insights.last_transaction_at.slice(0, 10))}</strong></span>
                    )}
                  </div>
                  <div className="rounded-lg border border-blue-200 bg-blue-50/50 p-3 space-y-1.5">
                    <div className="flex items-center justify-between">
                      <p className="text-xs font-semibold text-blue-900">Investigator Insights</p>
                      <span className="text-[10px] text-blue-700">Explainable indicators — not proof of wrongdoing</span>
                    </div>
                    {(insights.insights || []).map((ins: any, idx: number) => (
                      <div key={idx} className="flex items-start gap-2 text-[11px] text-slate-700">
                        <span className={`mt-1 h-2 w-2 shrink-0 rounded-full ${ins.severity === 'high' ? 'bg-red-600' : ins.severity === 'medium' ? 'bg-amber-500' : 'bg-blue-600'}`} />
                        <span><strong className="text-slate-900">{ins.title}:</strong> {ins.detail}</span>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {/* Reason codes */}
              {detail.reason_codes.length > 0 && (
                <div className="mt-4 flex flex-wrap gap-1.5 border-t border-slate-800/70 pt-3">
                  {detail.reason_codes.map((r, i) => (
                    <span
                      key={i}
                      title={r.detail}
                      className={`rounded-md border px-2 py-1 text-[11px] font-medium ${
                        r.severity === 'high'
                          ? 'border-rose-500/35 bg-rose-500/10 text-rose-300'
                          : r.severity === 'info'
                            ? 'border-emerald-500/35 bg-emerald-500/10 text-emerald-300'
                            : 'border-amber-500/35 bg-amber-500/10 text-amber-300'
                      }`}
                    >
                      {r.code}
                      {r.weight > 0 ? ` (+${r.weight})` : ''}
                    </span>
                  ))}
                </div>
              )}
            </div>

            {/* Section Tabs */}
            <div className="flex flex-wrap gap-2">
              {[
                { id: 'activity', label: 'Behaviour Timeline', icon: CalendarDays },
                { id: 'delayed', label: 'Delayed Transfers', icon: AlertTriangle },
                { id: 'counterparties', label: 'New Counterparties', icon: UserCheck },
                { id: 'baseline', label: 'Baseline (7/30/90d)', icon: Building2 },
                { id: 'transactions', label: `Transactions (${detail.transactions.length})`, icon: ArrowUpDown },
                { id: 'connected', label: `Connected (${detail.connected_accounts.length})`, icon: Building2 },
                { id: 'trace', label: 'Money Flow Trace', icon: GitBranch },
              ].map((t) => {
                const Icon = t.icon;
                return (
                  <button
                    key={t.id}
                    onClick={() => setActiveTab(t.id as typeof activeTab)}
                    className={`inline-flex items-center gap-2 rounded-xl border px-4 py-2 text-xs font-semibold transition ${
                      activeTab === t.id
                        ? 'border-cyan-500/40 bg-cyan-500/15 text-cyan-200'
                        : 'border-slate-800 bg-navy-900/70 text-slate-400 hover:text-white'
                    }`}
                  >
                    <Icon className="h-3.5 w-3.5" />
                    {t.label}
                  </button>
                );
              })}
            </div>

            {/* C. Weekly Activity Tab */}
            {activeTab === 'activity' && (
              <div className="fg-panel p-5 space-y-5">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div className="flex flex-wrap gap-1.5">
                    {DATE_PRESETS.map((p) => (
                      <button
                        key={p.id}
                        onClick={() => setDatePreset(p.id)}
                        className={`rounded-lg border px-2.5 py-1 text-xs font-medium transition ${
                          datePreset === p.id
                            ? 'border-cyan-500/50 bg-cyan-500/20 text-cyan-200'
                            : 'border-slate-800 bg-navy-950 text-slate-400 hover:text-white'
                        }`}
                      >
                        {p.label}
                      </button>
                    ))}
                  </div>
                  <span className="font-mono text-[10px] text-slate-400">
                    Timezone: Asia/Kolkata (IST)
                  </span>
                </div>

                {datePreset === 'custom' && (
                  <div className="flex flex-wrap items-center gap-3 text-xs">
                    <input
                      type="date"
                      value={customStart}
                      onChange={(e) => setCustomStart(e.target.value)}
                      className="fg-input py-1.5 text-xs"
                    />
                    <span className="text-slate-500">to</span>
                    <input
                      type="date"
                      value={customEnd}
                      onChange={(e) => setCustomEnd(e.target.value)}
                      className="fg-input py-1.5 text-xs"
                    />
                  </div>
                )}

                {activity && (
                  <>
                    <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
                      {[
                        { l: 'Received', v: formatCurrency(activity.summary.money_received, true), c: 'text-emerald-300' },
                        { l: 'Sent', v: formatCurrency(activity.summary.money_sent, true), c: 'text-rose-300' },
                        { l: 'In Count', v: activity.summary.incoming_count, c: 'text-white' },
                        { l: 'Out Count', v: activity.summary.outgoing_count, c: 'text-white' },
                        { l: 'Largest In', v: formatCurrency(activity.summary.largest_incoming, true), c: 'text-emerald-200' },
                        { l: 'Largest Out', v: formatCurrency(activity.summary.largest_outgoing, true), c: 'text-rose-200' },
                      ].map((k) => (
                        <div key={k.l} className="rounded-lg border border-slate-800 bg-navy-950/70 p-2.5 text-center">
                          <p className="text-[10px] uppercase text-slate-500">{k.l}</p>
                          <p className={`mt-0.5 font-mono text-sm font-bold ${k.c}`}>{k.v}</p>
                        </div>
                      ))}
                    </div>

                    <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
                      <div className="rounded-xl border border-slate-800/80 bg-navy-950/50 p-3.5">
                        <p className="mb-2 text-xs font-semibold text-white">Daily Money In vs Out</p>
                        <div className="h-52">
                          <ResponsiveContainer width="100%" height="100%">
                            <BarChart data={activity.daily_series.map((d) => ({ ...d, label: formatShortDate(d.date) }))}>
                              <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                              <XAxis dataKey="label" tick={{ fill: '#94a3b8', fontSize: 10 }} />
                              <YAxis tick={{ fill: '#94a3b8', fontSize: 10 }} tickFormatter={(v) => formatCurrency(v, true)} />
                              <Tooltip contentStyle={TOOLTIP_STYLE} formatter={(v: number) => formatCurrency(v)} />
                              <Legend wrapperStyle={{ fontSize: '11px' }} />
                              <Bar dataKey="money_in" name="Money In" fill="#10b981" radius={[3, 3, 0, 0]} />
                              <Bar dataKey="money_out" name="Money Out" fill="#f43f5e" radius={[3, 3, 0, 0]} />
                            </BarChart>
                          </ResponsiveContainer>
                        </div>
                      </div>
                      <div className="rounded-xl border border-slate-800/80 bg-navy-950/50 p-3.5">
                        <p className="mb-2 text-xs font-semibold text-white">Daily Transaction Volume</p>
                        <div className="h-52">
                          <ResponsiveContainer width="100%" height="100%">
                            <BarChart data={activity.daily_series.map((d) => ({ ...d, label: formatShortDate(d.date) }))}>
                              <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                              <XAxis dataKey="label" tick={{ fill: '#94a3b8', fontSize: 10 }} />
                              <YAxis tick={{ fill: '#94a3b8', fontSize: 10 }} />
                              <Tooltip contentStyle={TOOLTIP_STYLE} />
                              <Bar dataKey="tx_count" name="Tx Count" fill="#38bdf8" radius={[3, 3, 0, 0]} />
                            </BarChart>
                          </ResponsiveContainer>
                        </div>
                      </div>
                    </div>

                    {/* Behaviour Comparison: Current vs Previous Comparable Period */}
                    {(activity as any).comparison && (
                      <div className="rounded-lg border border-slate-200 bg-slate-50 p-4 space-y-2.5">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <h4 className="text-xs font-semibold text-slate-900">
                            Behaviour Comparison (Current vs Previous Comparable Period)
                          </h4>
                          <span className="text-[10px] font-medium text-slate-500">
                            Volume alone does not trigger a risk flag
                          </span>
                        </div>
                        <div className="grid grid-cols-1 gap-3 sm:grid-cols-3 text-xs">
                          {[
                            {
                              label: 'Avg Transaction Value',
                              cur: formatCurrency((activity as any).comparison.current.avg_tx_value),
                              prev: formatCurrency((activity as any).comparison.previous.avg_tx_value),
                              delta: (activity as any).comparison.deltas.avg_tx_value_pct,
                            },
                            {
                              label: 'Transaction Frequency',
                              cur: `${(activity as any).comparison.current.tx_per_day}/day`,
                              prev: `${(activity as any).comparison.previous.tx_per_day}/day`,
                              delta: (activity as any).comparison.deltas.tx_per_day_pct,
                            },
                            {
                              label: 'Counterparty Diversity',
                              cur: `${(activity as any).comparison.current.counterparty_diversity} CPs`,
                              prev: `${(activity as any).comparison.previous.counterparty_diversity} CPs`,
                              delta: (activity as any).comparison.deltas.counterparty_diversity_pct,
                            },
                          ].map((m) => (
                            <div key={m.label} className="rounded-md border border-slate-200 bg-white p-3">
                              <p className="text-[11px] text-slate-500">{m.label}</p>
                              <div className="mt-1 flex items-baseline justify-between gap-2">
                                <span className="font-mono text-sm font-bold text-slate-900">{m.cur}</span>
                                {m.delta !== null && m.delta !== undefined && (
                                  <span className={`font-mono text-[11px] font-semibold ${m.delta > 50 ? 'text-amber-700' : 'text-slate-500'}`}>
                                    {m.delta >= 0 ? '+' : ''}{m.delta}%
                                  </span>
                                )}
                              </div>
                              <p className="mt-0.5 text-[10px] text-slate-400">Prev: {m.prev}</p>
                            </div>
                          ))}
                        </div>
                        {(activity as any).comparison.unusual_changes?.length > 0 && (
                          <ul className="space-y-1 text-xs text-amber-800">
                            {(activity as any).comparison.unusual_changes.map((msg: string, i: number) => (
                              <li key={i}>• {msg}</li>
                            ))}
                          </ul>
                        )}
                      </div>
                    )}

                    {/* Chronological Transaction Timeline */}
                    <div>
                      <h4 className="mb-2 text-xs font-semibold uppercase tracking-wider text-slate-500">
                        Account Behaviour Timeline (Chronological)
                      </h4>
                      <div className="max-h-72 space-y-2 overflow-y-auto pr-1">
                        {detail.transactions.slice(0, 15).map((tx) => {
                          const isOut = tx.sender_account === detail.account_id;
                          return (
                            <div
                              key={tx.transaction_id}
                              onClick={() => setSelectedTx(tx)}
                              className="cursor-pointer flex items-start justify-between gap-3 rounded-md border border-slate-200 bg-white px-3.5 py-2.5 text-xs hover:border-blue-300 hover:bg-blue-50/30 transition"
                            >
                              <div className="flex items-start gap-2.5">
                                <span className={`mt-1 h-2.5 w-2.5 shrink-0 rounded-full ${tx.status === 'flagged' ? 'bg-red-600' : isOut ? 'bg-slate-400' : 'bg-emerald-600'}`} />
                                <div>
                                  <p className="font-medium text-slate-900">
                                    {isOut ? 'Outgoing to' : 'Incoming from'}{' '}
                                    <button
                                      onClick={() => navigate(`/accounts/${isOut ? tx.receiver_account : tx.sender_account}`)}
                                      className="font-mono font-semibold text-blue-700 hover:underline"
                                    >
                                      {isOut ? tx.receiver_account : tx.sender_account}
                                    </button>{' '}
                                    <span className="text-slate-500">
                                      ({isOut ? tx.receiver_bank : tx.sender_bank})
                                    </span>
                                  </p>
                                  <p className="text-[11px] text-slate-500">
                                    {formatDateTime(tx.timestamp)} · <span className="font-mono">{tx.transaction_id}</span>
                                  </p>
                                </div>
                              </div>
                              <div className="text-right shrink-0">
                                <p className={`font-mono font-bold ${isOut ? 'text-slate-900' : 'text-emerald-700'}`}>
                                  {isOut ? '-' : '+'}{formatCurrency(tx.amount)}
                                </p>
                                <StatusBadge status={tx.status} />
                              </div>
                            </div>
                          );
                        })}
                      </div>
                    </div>

                    {/* Counterparty Breakdown */}
                    <div>
                      <h4 className="mb-2 text-xs font-semibold uppercase tracking-wider text-slate-400">
                        Period Counterparty Breakdown
                      </h4>
                      <div className="overflow-x-auto rounded-lg border border-slate-800 bg-navy-950/50">
                        <table className="w-full text-left text-xs">
                          <thead className="bg-navy-850 text-[10px] uppercase text-slate-400">
                            <tr>
                              <th className="px-3 py-2">Counterparty</th>
                              <th className="px-3 py-2">Bank</th>
                              <th className="px-3 py-2 text-right">Txns</th>
                              <th className="px-3 py-2 text-right">Inflow</th>
                              <th className="px-3 py-2 text-right">Outflow</th>
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-slate-800/60">
                            {activity.counterparty_breakdown.length === 0 ? (
                              <tr>
                                <td colSpan={5} className="px-3 py-6 text-center text-slate-500">
                                  No transactions inside this date window.
                                </td>
                              </tr>
                            ) : (
                              activity.counterparty_breakdown.map((cp) => (
                                <tr
                                  key={cp.account_id}
                                  onClick={() => navigate(`/accounts/${cp.account_id}`)}
                                  className="cursor-pointer hover:bg-navy-800/50"
                                >
                                  <td className="px-3 py-2 font-mono font-bold text-cyan-300">
                                    {cp.account_id}
                                  </td>
                                  <td className="px-3 py-2 font-mono text-slate-400">{cp.bank_code}</td>
                                  <td className="px-3 py-2 text-right font-mono text-white">{cp.tx_count}</td>
                                  <td className="px-3 py-2 text-right font-mono text-emerald-300">
                                    {formatCurrency(cp.money_in)}
                                  </td>
                                  <td className="px-3 py-2 text-right font-mono text-rose-300">
                                    {formatCurrency(cp.money_out)}
                                  </td>
                                </tr>
                              ))
                            )}
                          </tbody>
                        </table>
                      </div>
                    </div>
                  </>
                )}
              </div>
            )}

            {/* B. Transaction History Tab */}
            {activeTab === 'transactions' && (
              <div className="fg-panel overflow-hidden">
                <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 p-4">
                  <div className="relative flex-1 min-w-[200px]">
                    <Search className="pointer-events-none absolute left-3 top-2.5 h-3.5 w-3.5 text-slate-500" />
                    <input
                      value={txSearch}
                      onChange={(e) => setTxSearch(e.target.value)}
                      placeholder="Filter history by TXN ID, account, memo..."
                      className="fg-input w-full py-1.5 pl-8 text-xs"
                    />
                  </div>
                  <div className="flex gap-1.5 text-xs">
                    <button
                      onClick={() =>
                        setTxSort((s) => ({ col: 'timestamp', dir: s.col === 'timestamp' && s.dir === 'desc' ? 'asc' : 'desc' }))
                      }
                      className="fg-btn-secondary py-1.5 text-xs"
                    >
                      Sort Date
                    </button>
                    <button
                      onClick={() =>
                        setTxSort((s) => ({ col: 'amount', dir: s.col === 'amount' && s.dir === 'desc' ? 'asc' : 'desc' }))
                      }
                      className="fg-btn-secondary py-1.5 text-xs"
                    >
                      Sort Amount
                    </button>
                  </div>
                </div>
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead className="bg-navy-850 text-[10px] uppercase text-slate-400">
                      <tr>
                        <th className="px-3 py-2.5">Date / TXN</th>
                        <th className="px-3 py-2.5">Route</th>
                        <th className="px-3 py-2.5">Type</th>
                        <th className="px-3 py-2.5 text-right">Amount</th>
                        <th className="px-3 py-2.5">Status</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-800/60">
                      {sortedTxs.map((tx) => {
                        const isOut = tx.sender_account === detail.account_id;
                        return (
                          <tr
                            key={tx.transaction_id}
                            onClick={() => setSelectedTx(tx)}
                            className="cursor-pointer hover:bg-blue-50/40"
                          >
                            <td className="px-3 py-2.5 whitespace-nowrap">
                              <p className="font-mono text-cyan-300">{tx.transaction_id}</p>
                              <p className="text-[10px] text-slate-400">{formatDateTime(tx.timestamp)}</p>
                            </td>
                            <td className="px-3 py-2.5 whitespace-nowrap">
                              <span className="font-mono text-slate-200">{tx.sender_account}</span> ({tx.sender_bank}) →{' '}
                              <span className="font-mono text-slate-200">{tx.receiver_account}</span> ({tx.receiver_bank})
                            </td>
                            <td className="px-3 py-2.5 capitalize text-slate-400">
                              {tx.tx_type || tx.channel}
                            </td>
                            <td className={`px-3 py-2.5 text-right font-mono font-bold ${isOut ? 'text-rose-300' : 'text-emerald-300'}`}>
                              {isOut ? '-' : '+'}
                              {formatCurrency(tx.amount)}
                            </td>
                            <td className="px-3 py-2.5">
                              <StatusBadge status={tx.status} />
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              </div>
            )}

            {/* D. Connected Accounts Tab */}
            {activeTab === 'connected' && (
              <div className="fg-panel overflow-hidden">
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead className="bg-navy-850 text-[10px] uppercase text-slate-400">
                      <tr>
                        <th className="px-4 py-2.5">Connected Account</th>
                        <th className="px-4 py-2.5">Direction</th>
                        <th className="px-4 py-2.5">Bank</th>
                        <th className="px-4 py-2.5 text-right">Txns</th>
                        <th className="px-4 py-2.5 text-right">Total</th>
                        <th className="px-4 py-2.5">First → Latest</th>
                        <th className="px-4 py-2.5">Risk</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-800/60">
                      {detail.connected_accounts.map((c, idx) => (
                        <tr
                          key={`${c.account_id}-${c.direction}-${idx}`}
                          onClick={() => navigate(`/accounts/${c.account_id}`)}
                          className="cursor-pointer transition hover:bg-navy-800/50"
                        >
                          <td className="px-4 py-2.5 font-mono font-bold text-cyan-300">
                            {c.account_id}
                            <p className="font-sans font-normal text-[11px] text-slate-400">{c.account_name}</p>
                          </td>
                          <td className="px-4 py-2.5">
                            {c.direction === 'outbound' ? (
                              <span className="inline-flex items-center gap-1 text-rose-300">
                                <ArrowUpRight className="h-3.5 w-3.5" /> Sent to
                              </span>
                            ) : (
                              <span className="inline-flex items-center gap-1 text-emerald-300">
                                <ArrowDownLeft className="h-3.5 w-3.5" /> Received
                              </span>
                            )}
                          </td>
                          <td className="px-4 py-2.5 font-mono text-slate-300">{c.bank_code}</td>
                          <td className="px-4 py-2.5 text-right font-mono text-white">{c.tx_count}</td>
                          <td className="px-4 py-2.5 text-right font-mono font-semibold text-white">
                            {formatCurrency(c.total_amount)}
                          </td>
                          <td className="px-4 py-2.5 text-[11px] text-slate-400 whitespace-nowrap">
                            {formatDateTime(c.first_tx_date)} → {formatDateTime(c.latest_tx_date)}
                          </td>
                          <td className="px-4 py-2.5">
                            <RiskBadge category={c.risk_category} score={c.risk_score} />
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}

            {/* Delayed Transfer Analysis Tab (Part B) */}
            {activeTab === 'delayed' && intel?.delayed_transfers && (
              <div className="fg-panel p-5 space-y-4">
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div>
                    <h3 className="text-sm font-bold text-slate-900">Delayed Onward Transfer Analysis (FIFO Pooled Attribution)</h3>
                    <p className="text-xs text-slate-500">{intel.delayed_transfers.attribution_disclaimer}</p>
                  </div>
                  <span className={`rounded-full border px-2.5 py-0.5 text-[11px] font-medium ${intel.delayed_transfers.delayed_settlement_normal ? 'border-emerald-200 bg-emerald-50 text-emerald-700' : 'border-blue-200 bg-blue-50 text-blue-700'}`}>
                    {intel.delayed_transfers.delayed_settlement_normal ? 'Delayed settlements normal for type' : 'Multi-day relay monitored'}
                  </span>
                </div>
                <div className="grid grid-cols-3 gap-2 sm:grid-cols-6">
                  {intel.delayed_transfers.buckets.map((b: any) => (
                    <div key={b.bucket} className="rounded-md border border-slate-200 bg-slate-50 p-2.5 text-center">
                      <p className="font-mono text-[10px] font-semibold text-slate-500">{b.bucket}</p>
                      <p className="mt-0.5 font-mono text-base font-bold text-slate-900">{b.count}</p>
                      <p className="font-mono text-[10px] text-blue-700">{formatCurrency(b.value, true)}</p>
                    </div>
                  ))}
                </div>
                <div className="overflow-x-auto rounded-md border border-slate-200">
                  <table className="w-full text-left text-xs">
                    <thead className="bg-slate-50 text-[10px] uppercase text-slate-500">
                      <tr>
                        <th className="px-3 py-2">Incoming Tx</th>
                        <th className="px-3 py-2">Outgoing Tx → Next</th>
                        <th className="px-3 py-2 text-right">Elapsed</th>
                        <th className="px-3 py-2 text-right">In → Out (% match)</th>
                        <th className="px-3 py-2">Attribution</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {intel.delayed_transfers.flows.length === 0 ? (
                        <tr><td colSpan={5} className="px-3 py-6 text-center text-slate-500">No paired incoming→outgoing flows found.</td></tr>
                      ) : (
                        intel.delayed_transfers.flows.slice(0, 18).map((fl: any, i: number) => (
                          <tr key={i} className="hover:bg-slate-50">
                            <td className="px-3 py-2 whitespace-nowrap">
                              <span className="font-mono font-medium text-blue-700">{fl.incoming_tx_id}</span>
                              <p className="text-[10px] text-slate-500">{formatCurrency(fl.amount_received)} · {formatDateTime(fl.incoming_timestamp)}</p>
                            </td>
                            <td className="px-3 py-2 whitespace-nowrap">
                              <span className="font-mono font-medium text-slate-800">{fl.outgoing_tx_id}</span> →{' '}
                              <button onClick={() => navigate(`/accounts/${fl.next_account}`)} className="font-mono text-blue-700 hover:underline">{fl.next_account}</button>
                              <p className="text-[10px] text-slate-500">{formatCurrency(fl.amount_sent)} · {formatDateTime(fl.outgoing_timestamp)}</p>
                            </td>
                            <td className="px-3 py-2 text-right font-mono whitespace-nowrap">
                              {fl.elapsed_hours >= 24 ? `${fl.elapsed_days.toFixed(1)}d` : `${fl.elapsed_hours.toFixed(1)}h`}
                            </td>
                            <td className="px-3 py-2 text-right font-mono">{fl.pct_of_incoming}%</td>
                            <td className="px-3 py-2">
                              <span className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-[9px] text-slate-700">
                                {fl.attribution_type === 'possible_flow_relationship' ? 'possible flow' : 'direct match'}
                              </span>
                            </td>
                          </tr>
                        ))
                      )}
                    </tbody>
                  </table>
                </div>
              </div>
            )}

            {/* New Counterparty Analysis Tab (Part C) */}
            {activeTab === 'counterparties' && intel?.new_counterparties && (
              <div className="fg-panel p-5 space-y-4">
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div>
                    <h3 className="text-sm font-bold text-slate-900">New Counterparty Intelligence ({intel.new_counterparties.profile_label})</h3>
                    <p className="mt-0.5 text-xs text-slate-600">{intel.new_counterparties.explanation}</p>
                  </div>
                  <span className={`rounded-full border px-2.5 py-0.5 text-[11px] font-medium capitalize ${intel.new_counterparties.insufficient_data ? 'border-amber-200 bg-amber-50 text-amber-700' : 'border-emerald-200 bg-emerald-50 text-emerald-700'}`}>
                    Confidence: {intel.new_counterparties.confidence}
                  </span>
                </div>
                <div className="grid grid-cols-2 gap-3 sm:grid-cols-4 text-center">
                  <div className="rounded-md border border-slate-200 bg-slate-50 p-3"><p className="text-[10px] uppercase text-slate-500">First-Time</p><p className="font-mono text-lg font-bold text-slate-900">{intel.new_counterparties.first_time_count}</p></div>
                  <div className="rounded-md border border-slate-200 bg-slate-50 p-3"><p className="text-[10px] uppercase text-slate-500">Returning</p><p className="font-mono text-lg font-bold text-emerald-700">{intel.new_counterparties.returning_count}</p></div>
                  <div className="rounded-md border border-slate-200 bg-slate-50 p-3"><p className="text-[10px] uppercase text-slate-500">New (30d)</p><p className="font-mono text-lg font-bold text-blue-700">{intel.new_counterparties.new_counterparties_recent}</p></div>
                  <div className="rounded-md border border-slate-200 bg-slate-50 p-3"><p className="text-[10px] uppercase text-slate-500">In Flagged Net</p><p className="font-mono text-lg font-bold text-red-700">{intel.new_counterparties.flagged_counterparties.length}</p></div>
                </div>
                <p className="text-[11px] text-slate-500">{intel.new_counterparties.profile_note}</p>
              </div>
            )}

            {/* Historical Baselines Tab (Part D: 7/30/90 days) */}
            {activeTab === 'baseline' && intel?.historical_baselines && (
              <div className="fg-panel p-5 space-y-3">
                <h3 className="text-sm font-bold text-slate-900">Historical Account Baseline ({intel.historical_baselines.profile_label})</h3>
                <div className="overflow-x-auto rounded-md border border-slate-200">
                  <table className="w-full text-left text-xs">
                    <thead className="bg-slate-50 text-[10px] uppercase text-slate-500">
                      <tr>
                        <th className="px-3 py-2">Window</th>
                        <th className="px-3 py-2 text-right">Txns (In / Out)</th>
                        <th className="px-3 py-2 text-right">Mean / Median</th>
                        <th className="px-3 py-2 text-right">Avg Daily Value</th>
                        <th className="px-3 py-2 text-right">Counterparties</th>
                        <th className="px-3 py-2 text-right">Out/In Ratio</th>
                        <th className="px-3 py-2">Peak Hours</th>
                        <th className="px-3 py-2">Data Quality</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {['7d', '30d', '90d'].map((wk) => {
                        const w = intel.historical_baselines.windows[wk];
                        return (
                          <tr key={wk}>
                            <td className="px-3 py-2.5 font-mono font-bold text-blue-700">Last {wk}</td>
                            <td className="px-3 py-2.5 text-right font-mono">{w.tx_count} ({w.incoming_count}/{w.outgoing_count})</td>
                            <td className="px-3 py-2.5 text-right font-mono">{formatCurrency(w.avg_amount, true)} / {formatCurrency(w.median_amount, true)}</td>
                            <td className="px-3 py-2.5 text-right font-mono">{formatCurrency(w.avg_daily_value, true)}</td>
                            <td className="px-3 py-2.5 text-right font-mono">{w.counterparty_diversity}</td>
                            <td className="px-3 py-2.5 text-right font-mono">{w.in_out_ratio}</td>
                            <td className="px-3 py-2.5 font-mono text-[11px] text-slate-600">{(w.typical_hours || []).join(', ') || '—'}</td>
                            <td className="px-3 py-2.5 text-[11px]">{w.sufficient_data ? <span className="text-emerald-700 font-medium">Sufficient</span> : <span className="text-amber-700 font-medium">{w.confidence_note}</span>}</td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              </div>
            )}

            {/* E. 3-Hop Money Flow Trace Tab */}
            {activeTab === 'trace' && (
              <div className="fg-panel overflow-hidden">
                <div className="flex items-start gap-2 border-b border-slate-800 bg-sky-500/10 px-4 py-2.5 text-xs text-sky-200">
                  <Info className="mt-0.5 h-4 w-4 shrink-0 text-sky-400" />
                  <span>
                    Tracing <strong>Sender → {detail.account_id} → Receiver → Next Receiver</strong>{' '}
                    (up to 3 hops). Red animated arrows indicate flagged paths — not every connected
                    account is guilty.
                  </span>
                </div>
                <div className="h-[460px] bg-navy-950">
                  {traceNodes.length <= 1 ? (
                    <div className="flex h-full items-center justify-center text-xs text-slate-400">
                      No downstream multi-hop edges available for this account.
                    </div>
                  ) : (
                    <ReactFlow
                      nodes={traceNodes}
                      edges={traceEdges}
                      nodeTypes={TRACE_NODE_TYPES}
                      fitView
                      fitViewOptions={{ padding: 0.25 }}
                      onNodeClick={(_, node) => navigate(`/accounts/${node.id}`)}
                    >
                      <Background color="#1e293b" gap={24} size={1} />
                      <Controls />
                    </ReactFlow>
                  )}
                </div>
              </div>
            )}
          </>
        )}
      </div>

      {/* Create Case Modal */}
      {showCaseModal && detail && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
          <div
            className="absolute inset-0 bg-slate-950/75 backdrop-blur-sm"
            onClick={() => setShowCaseModal(false)}
          />
          <div className="fg-panel relative z-10 w-full max-w-md bg-navy-900 p-6 space-y-4">
            <div className="flex items-start justify-between">
              <div>
                <h3 className="text-base font-bold text-white">Open Investigation Case</h3>
                <p className="text-xs text-slate-400">Account {detail.account_id} ({detail.bank_code})</p>
              </div>
              <button onClick={() => setShowCaseModal(false)} className="text-slate-400 hover:text-white">
                <X className="h-5 w-5" />
              </button>
            </div>
            <div>
              <label className="mb-1 block text-xs text-slate-300">Assigned Investigator (Fictional)</label>
              <input value={caseInvestigator} onChange={(e) => setCaseInvestigator(e.target.value)} className="fg-input w-full" />
            </div>
            <div>
              <label className="mb-1 block text-xs text-slate-300">Amount Under Review (INR)</label>
              <input type="number" value={caseAmount} onChange={(e) => setCaseAmount(e.target.value)} className="fg-input w-full" />
            </div>
            <div>
              <label className="mb-1 block text-xs text-slate-300">Investigation Notes</label>
              <textarea
                rows={3}
                value={caseNotes}
                onChange={(e) => setCaseNotes(e.target.value)}
                placeholder="Document graph observations..."
                className="fg-input w-full"
              />
            </div>
            <p className="text-[11px] text-amber-300/90">
              Note: Simulated frozen &amp; recovered amounts default to ₹0 and must be entered explicitly in the Investigations workflow.
            </p>
            <div className="flex justify-end gap-2">
              <button onClick={() => setShowCaseModal(false)} className="fg-btn-secondary">Cancel</button>
              <button onClick={handleCreateCase} className="fg-btn-primary">Create Case</button>
            </div>
          </div>
        </div>
      )}
      <ExplainAlertModal
        accountId={showExplain && detail ? detail.account_id : null}
        onClose={() => setShowExplain(false)}
      />
      {selectedTx && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
          <div className="absolute inset-0 bg-slate-900/40" onClick={() => setSelectedTx(null)} />
          <div className="relative z-10 w-full max-w-md rounded-lg border border-slate-200 bg-white p-5 shadow-xl space-y-3 text-xs">
            <div className="flex items-start justify-between">
              <div>
                <p className="text-[10px] font-semibold uppercase text-blue-700">Transaction Detail</p>
                <p className="font-mono text-sm font-bold text-slate-900">{selectedTx.transaction_id}</p>
              </div>
              <button onClick={() => setSelectedTx(null)} className="text-slate-400 hover:text-slate-700"><X className="h-4 w-4" /></button>
            </div>
            <div className="grid grid-cols-2 gap-2.5 rounded-md border border-slate-200 bg-slate-50 p-3">
              <div><p className="text-[10px] text-slate-500">Sender</p><p className="font-mono font-semibold text-slate-900">{selectedTx.sender_account} ({selectedTx.sender_bank})</p></div>
              <div><p className="text-[10px] text-slate-500">Receiver</p><p className="font-mono font-semibold text-slate-900">{selectedTx.receiver_account} ({selectedTx.receiver_bank})</p></div>
              <div><p className="text-[10px] text-slate-500">Amount (INR)</p><p className="font-mono font-bold text-slate-900">{formatCurrency(selectedTx.amount)}</p></div>
              <div><p className="text-[10px] text-slate-500">Timestamp (IST)</p><p className="font-mono text-slate-800">{formatDateTime(selectedTx.timestamp)}</p></div>
              <div><p className="text-[10px] text-slate-500">Channel / Type</p><p className="text-slate-800">{selectedTx.channel} · {selectedTx.tx_type || 'transfer'}</p></div>
              <div><p className="text-[10px] text-slate-500">Status</p><StatusBadge status={selectedTx.status} /></div>
            </div>
            {selectedTx.memo && <p className="text-slate-600"><strong>Memo:</strong> {selectedTx.memo}</p>}
            <div className="flex justify-end gap-2 pt-1">
              <Link to={`/network?account=${selectedTx.sender_account}`} onClick={() => setSelectedTx(null)} className="fg-btn-secondary py-1 text-xs">Trace Network</Link>
              <button onClick={() => setSelectedTx(null)} className="fg-btn-primary py-1 text-xs">Close</button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
