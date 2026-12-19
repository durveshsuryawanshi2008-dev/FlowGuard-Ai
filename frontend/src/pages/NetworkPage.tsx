import React, { useCallback, useEffect, useMemo, useState } from 'react';
import {
  ReactFlow,
  Background,
  Controls,
  MiniMap,
  Handle,
  Position,
  MarkerType,
  useNodesState,
  useEdgesState,
  type Node,
  type Edge,
  type NodeProps,
} from '@xyflow/react';
import '@xyflow/react/dist/style.css';
import { Link, useSearchParams } from 'react-router-dom';
import {
  Network as NetworkIcon,
  Store,
  ShieldAlert,
  AlertTriangle,
  CheckCircle2,
  X,
  RefreshCw,
  GitBranch,
  Info,
  Play,
  Pause,
  SkipForward,
  SkipBack,
  RotateCcw,
} from 'lucide-react';
import { api, formatCurrency, formatDateTime } from '../services/api';
import type { Bank, ClusterItem, NetworkEdgeData, NetworkNodeData } from '../types';
import { EmptyState, LoadingSpinner } from '../components/EmptyState';
import { ExplainAlertModal } from '../components/ExplainAlertModal';

interface LightNodePayload extends Record<string, unknown> {
  account_id: string;
  account_name: string;
  bank_code: string;
  account_type: string;
  risk_score: number;
  risk_category: string;
  cluster_id?: string | null;
  highlighted?: boolean;
  dimmed?: boolean;
  isFocus?: boolean;
}

const AccountNode: React.FC<NodeProps<Node<LightNodePayload>>> = ({ data }) => {
  const isMerchant = data.account_type === 'merchant';
  const isHigh = data.risk_category === 'High Risk';
  const isMed = data.risk_category === 'Medium Risk';

  const styleCls = data.isFocus
    ? 'border-blue-600 bg-blue-50 ring-2 ring-blue-300'
    : isMerchant
      ? 'border-sky-400 bg-sky-50'
      : isHigh
        ? 'border-red-500 bg-red-50'
        : isMed
          ? 'border-amber-400 bg-amber-50'
          : 'border-slate-300 bg-white';

  const Icon = isMerchant
    ? Store
    : isHigh
      ? ShieldAlert
      : isMed
        ? AlertTriangle
        : CheckCircle2;

  const iconCls = isMerchant
    ? 'text-sky-700'
    : isHigh
      ? 'text-red-600'
      : isMed
        ? 'text-amber-600'
        : 'text-emerald-600';

  return (
    <div
      className={`min-w-[158px] rounded-lg border-2 px-3 py-2 shadow-sm transition ${styleCls} ${
        data.highlighted ? 'ring-2 ring-blue-500' : ''
      } ${data.dimmed ? 'opacity-25' : 'opacity-100'}`}
    >
      <Handle type="target" position={Position.Left} className="!h-2 !w-2 !bg-blue-600" />
      <div className="flex items-center justify-between gap-2">
        <span className="flex items-center gap-1 font-mono text-[11px] font-bold text-slate-900">
          <Icon className={`h-3.5 w-3.5 ${iconCls}`} />
          {data.account_id}
        </span>
        <span className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-[9px] font-semibold text-slate-700">
          {data.bank_code}
        </span>
      </div>
      <p className="mt-0.5 truncate text-[10px] text-slate-600">{data.account_name}</p>
      <div className="mt-1 flex items-center justify-between text-[10px]">
        <span className="capitalize text-slate-500">{data.account_type}</span>
        <span className="font-mono font-semibold text-slate-800">
          {data.risk_category} ({data.risk_score.toFixed(0)})
        </span>
      </div>
      <Handle type="source" position={Position.Right} className="!h-2 !w-2 !bg-slate-600" />
    </div>
  );
};

const NODE_TYPES = { account: AccountNode };

function computeClusteredLayout(rawNodes: NetworkNodeData[]): Map<string, { x: number; y: number }> {
  const pos = new Map<string, { x: number; y: number }>();
  const groups = new Map<string, NetworkNodeData[]>();
  rawNodes.forEach((n) => {
    const key =
      n.cluster_id ||
      (n.account_type === 'merchant' ? '__MERCHANTS__' : n.is_flagged ? '__ISOLATED__' : '__NORMAL__');
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key)!.push(n);
  });
  const sortedKeys = Array.from(groups.keys()).sort();
  const cols = Math.max(2, Math.ceil(Math.sqrt(sortedKeys.length)));
  sortedKeys.forEach((key, gIdx) => {
    const members = groups.get(key) || [];
    const cx = (gIdx % cols) * 520 + 260;
    const cy = Math.floor(gIdx / cols) * 400 + 200;
    if (members.length === 1) {
      pos.set(members[0].account_id, { x: cx - 80, y: cy - 35 });
    } else {
      const r = Math.min(175, 95 + members.length * 14);
      members.forEach((m, idx) => {
        const ang = (2 * Math.PI * idx) / members.length - Math.PI / 2;
        pos.set(m.account_id, { x: cx + Math.cos(ang) * r - 80, y: cy + Math.sin(ang) * r - 35 });
      });
    }
  });
  return pos;
}

export const NetworkPage: React.FC = () => {
  const [searchParams, setSearchParams] = useSearchParams();
  const urlCluster = searchParams.get('cluster') || '';
  const urlAccount = searchParams.get('account') || '';
  const urlPlayback = searchParams.get('playback') === '1';

  const [viewMode, setViewMode] = useState<'cluster' | 'tracer' | 'coordination' | 'playback'>(
    urlPlayback ? 'playback' : urlAccount ? 'tracer' : 'cluster'
  );
  const [coordData, setCoordData] = useState<any | null>(null);
  const [explainGroup, setExplainGroup] = useState<any | null>(null);

  // Network Playback state (v5.0)
  const [pbClusterId, setPbClusterId] = useState(urlCluster || '');
  const [pbAccountId, setPbAccountId] = useState(urlAccount || '');
  const [pbDateFilter, setPbDateFilter] = useState('all');
  const [pbSpeed, setPbSpeed] = useState(1100);
  const [pbData, setPbData] = useState<any | null>(null);
  const [pbStep, setPbStep] = useState(0); // 1-based active step index (0 = before start)
  const [pbPlaying, setPbPlaying] = useState(false);

  // Cluster Graph state
  const [graphMode, setGraphMode] = useState<'suspicious' | 'cluster'>(urlCluster ? 'cluster' : 'suspicious');
  const [clusterId, setClusterId] = useState(urlCluster);
  const [bankFilter, setBankFilter] = useState('ALL');
  const [rawNodes, setRawNodes] = useState<NetworkNodeData[]>([]);
  const [rawEdges, setRawEdges] = useState<NetworkEdgeData[]>([]);
  const [banks, setBanks] = useState<Bank[]>([]);
  const [clusters, setClusters] = useState<ClusterItem[]>([]);

  // Money Flow Tracer state (Feature 2: up to 5 hops)
  const [traceAccount, setTraceAccount] = useState(urlAccount || '');
  const [traceTxId, setTraceTxId] = useState('');
  const [traceDateFilter, setTraceDateFilter] = useState('all');
  const [traceMinAmount, setTraceMinAmount] = useState('0');
  const [traceHops, setTraceHops] = useState(3);
  const [traceInfo, setTraceInfo] = useState<string>('');

  const [nodes, setNodes, onNodesChange] = useNodesState<Node<LightNodePayload>>([]);
  const [edges, setEdges, onEdgesChange] = useEdgesState<Edge>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [selectedNode, setSelectedNode] = useState<LightNodePayload | null>(null);
  const [selectedEdge, setSelectedEdge] = useState<any | null>(null);
  const [explainAccountId, setExplainAccountId] = useState<string | null>(null);

  const loadClusterGraph = useCallback(() => {
    setLoading(true);
    setError(null);
    setSelectedEdge(null);
    setSelectedNode(null);
    api
      .getNetwork({
        mode: graphMode === 'cluster' && clusterId ? 'cluster' : 'suspicious',
        cluster_id: graphMode === 'cluster' ? clusterId : undefined,
        bank: bankFilter !== 'ALL' ? bankFilter : undefined,
        include_merchants: true,
        limit_nodes: 65,
      })
      .then((res) => {
        setRawNodes(res.nodes);
        setRawEdges(res.edges);
        setBanks(res.banks);
        setClusters(res.clusters);
        if (!traceAccount && res.nodes.length > 0) {
          setTraceAccount(res.nodes[0].account_id);
        }
        const pos = computeClusteredLayout(res.nodes);
        setNodes(
          res.nodes.map((n) => ({
            id: n.account_id,
            type: 'account',
            position: pos.get(n.account_id) || { x: 0, y: 0 },
            data: {
              account_id: n.account_id,
              account_name: n.account_name,
              bank_code: n.bank_code,
              account_type: n.account_type,
              risk_score: n.risk_score,
              risk_category: n.risk_category,
              cluster_id: n.cluster_id,
            },
          }))
        );
        setEdges(
          res.edges.map((e) => {
            const color = e.is_flagged ? '#dc2626' : e.is_cross_bank ? '#2563eb' : '#94a3b8';
            return {
              id: e.id,
              source: e.sender_account,
              target: e.receiver_account,
              animated: e.is_flagged,
              label: e.is_flagged ? formatCurrency(e.total_amount, true) : undefined,
              labelStyle: { fill: '#0f172a', fontSize: 10, fontFamily: 'JetBrains Mono, monospace', fontWeight: 600 },
              labelBgStyle: { fill: '#ffffff', stroke: color, strokeWidth: 1 },
              labelBgPadding: [4, 2] as [number, number],
              labelBgBorderRadius: 4,
              style: { stroke: color, strokeWidth: e.is_flagged ? 2.2 : 1.4 },
              markerEnd: { type: MarkerType.ArrowClosed, color },
              data: {
                ...e,
                path_reason: e.is_flagged
                  ? 'Flagged transfer linking elevated-risk accounts'
                  : e.is_cross_bank
                    ? 'Inter-bank transfer'
                    : 'Intra-bank transfer',
              },
            };
          })
        );
      })
      .catch((err) => setError(err.message))
      .finally(() => setLoading(false));
  }, [graphMode, clusterId, bankFilter, setNodes, setEdges]);

  const runFlowTrace = useCallback(
    (acctOverride?: string) => {
      const target = (acctOverride || traceAccount || '').trim();
      if (!target) return;
      setLoading(true);
      setError(null);
      setSelectedEdge(null);
      setSelectedNode(null);
      api
        .getAccountFlowTrace(target, {
          hops: traceHops,
          tx_id: traceTxId.trim() || undefined,
          date_filter: traceDateFilter,
          min_amount: Number(traceMinAmount) || 0,
        })
        .then((res) => {
          setTraceInfo(res.disclaimer);
          const byLvl = new Map<number, typeof res.nodes>();
          res.nodes.forEach((n) => {
            if (!byLvl.has(n.hop_level)) byLvl.set(n.hop_level, []);
            byLvl.get(n.hop_level)!.push(n);
          });
          const rfNodes: Node<LightNodePayload>[] = [];
          Array.from(byLvl.keys())
            .sort((a, b) => a - b)
            .forEach((lvl) => {
              const list = byLvl.get(lvl) || [];
              list.forEach((n, idx) => {
                rfNodes.push({
                  id: n.account_id,
                  type: 'account',
                  position: { x: (lvl + 1) * 280 + 40, y: idx * 110 + 100 },
                  data: {
                    account_id: n.account_id,
                    account_name: n.account_name,
                    bank_code: n.bank_code,
                    account_type: n.account_type,
                    risk_score: n.risk_score,
                    risk_category: n.risk_category,
                    cluster_id: n.cluster_id,
                    isFocus: n.account_id === res.focus_account,
                  },
                });
              });
            });
          const rfEdges: Edge[] = res.edges.map((e: any) => {
            const color = e.is_flagged ? '#dc2626' : '#2563eb';
            return {
              id: e.id,
              source: e.sender_account,
              target: e.receiver_account,
              animated: e.is_flagged,
              label: `${e.transaction_id || ''} · ${formatCurrency(e.total_amount, true)}`,
              labelStyle: { fill: '#0f172a', fontSize: 9, fontFamily: 'JetBrains Mono, monospace' },
              labelBgStyle: { fill: '#ffffff', stroke: color, strokeWidth: 1 },
              labelBgPadding: [4, 2] as [number, number],
              labelBgBorderRadius: 4,
              style: { stroke: color, strokeWidth: e.is_flagged ? 2.4 : 1.5 },
              markerEnd: { type: MarkerType.ArrowClosed, color },
              data: e,
            };
          });
          setNodes(rfNodes);
          setEdges(rfEdges);
        })
        .catch((err) => setError(err.message))
        .finally(() => setLoading(false));
    },
    [traceAccount, traceHops, traceTxId, traceDateFilter, traceMinAmount, setNodes, setEdges]
  );

  const loadPlayback = useCallback(
    (targetCluster?: string, targetAccount?: string, dateOverride?: string) => {
      setLoading(true);
      setError(null);
      setPbPlaying(false);
      const acctVal = (targetAccount ?? pbAccountId).trim();
      const cluVal = acctVal ? undefined : ((targetCluster ?? pbClusterId) || undefined);
      api
        .getNetworkPlayback({
          cluster_id: cluVal,
          account_id: acctVal || undefined,
          date_filter: dateOverride ?? pbDateFilter,
          limit: 80,
        })
        .then((res) => {
          setPbData(res);
          if (res.cluster_id && !acctVal && !targetCluster) setPbClusterId(res.cluster_id);
          setPbStep(res.steps?.length > 0 ? 1 : 0);
        })
        .catch((err) => setError(err.message))
        .finally(() => setLoading(false));
    },
    [pbClusterId, pbAccountId, pbDateFilter]
  );

  useEffect(() => {
    if (viewMode === 'cluster') {
      loadClusterGraph();
    } else if (viewMode === 'playback') {
      api.getClusters().then((r) => setClusters(r.items)).catch(() => {});
      loadPlayback();
    } else if (viewMode === 'coordination') {
      setLoading(true);
      api
        .getNetworkCoordination()
        .then(setCoordData)
        .catch((err) => setError(err.message))
        .finally(() => setLoading(false));
    } else if (traceAccount) {
      runFlowTrace(traceAccount);
    } else {
      api.getAccounts({ flagged_only: true, limit: 1 }).then((r) => {
        if (r.items.length > 0) {
          setTraceAccount(r.items[0].account_id);
          runFlowTrace(r.items[0].account_id);
        }
      });
    }
  }, [viewMode, graphMode, clusterId, bankFilter]);

  // Playback timer loop
  useEffect(() => {
    if (!pbPlaying || !pbData?.steps?.length) return;
    const timer = window.setInterval(() => {
      setPbStep((prev) => {
        if (prev >= pbData.steps.length) {
          setPbPlaying(false);
          return prev;
        }
        return prev + 1;
      });
    }, pbSpeed);
    return () => window.clearInterval(timer);
  }, [pbPlaying, pbData, pbSpeed]);

  // Render Network Playback graph dynamically as step advances
  useEffect(() => {
    if (viewMode !== 'playback' || !pbData) return;
    const pbNodes: any[] = pbData.nodes || [];
    const pbSteps: any[] = pbData.steps || [];
    const activeStep = pbStep > 0 ? pbSteps[pbStep - 1] : null;
    const revealedSteps = pbSteps.slice(0, pbStep);

    const cx = 340;
    const cy = 220;
    const r = Math.min(200, Math.max(120, pbNodes.length * 24));
    const rfNodes: Node<LightNodePayload>[] = pbNodes.map((n, idx) => {
      const ang = (2 * Math.PI * idx) / Math.max(1, pbNodes.length) - Math.PI / 2;
      const isEndpoint = activeStep && (activeStep.sender_account === n.account_id || activeStep.receiver_account === n.account_id);
      return {
        id: n.account_id,
        type: 'account',
        position: { x: cx + Math.cos(ang) * r - 80, y: cy + Math.sin(ang) * r - 35 },
        data: {
          account_id: n.account_id,
          account_name: n.account_name,
          bank_code: n.bank_code,
          account_type: n.account_type,
          risk_score: n.risk_score,
          risk_category: n.risk_category,
          cluster_id: n.cluster_id,
          highlighted: Boolean(isEndpoint),
          dimmed: Boolean(activeStep && !isEndpoint),
        },
      };
    });

    const rfEdges: Edge[] = revealedSteps.map((s) => {
      const isCur = activeStep && s.step === activeStep.step;
      const color = isCur
        ? '#dc2626'
        : s.attribution_type === 'possible_flow_relationship'
          ? '#d97706'
          : '#2563eb';
      return {
        id: `PB-${s.step}-${s.transaction_id}`,
        source: s.sender_account,
        target: s.receiver_account,
        animated: Boolean(isCur),
        label: isCur ? `#${s.step} · ${formatCurrency(s.amount, true)}` : undefined,
        labelStyle: { fill: '#0f172a', fontSize: 10, fontFamily: 'JetBrains Mono, monospace', fontWeight: 700 },
        labelBgStyle: { fill: '#ffffff', stroke: color, strokeWidth: 1.2 },
        labelBgPadding: [4, 2] as [number, number],
        labelBgBorderRadius: 4,
        style: { stroke: color, strokeWidth: isCur ? 3 : 1.5, opacity: isCur ? 1 : 0.45 },
        markerEnd: { type: MarkerType.ArrowClosed, color },
        data: {
          ...s,
          total_amount: s.amount,
          latest_timestamp: s.timestamp,
          path_reason: s.attribution_note,
        },
      };
    });
    setNodes(rfNodes);
    setEdges(rfEdges);
  }, [viewMode, pbData, pbStep, setNodes, setEdges]);

  const edgeMap = useMemo(() => new Map(edges.map((e) => [e.id, e.data])), [edges]);

  return (
    <div className="space-y-4">
      {/* Mode Switch & Controls */}
      <div className="fg-panel p-4 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="inline-flex rounded-md border border-slate-200 bg-slate-100 p-0.5 text-xs">
            <button
              onClick={() => {
                setViewMode('cluster');
                setSearchParams({});
              }}
              className={`inline-flex items-center gap-1.5 rounded px-3 py-1.5 font-medium transition ${
                viewMode === 'cluster' ? 'bg-white text-blue-700 shadow-sm' : 'text-slate-600'
              }`}
            >
              <NetworkIcon className="h-3.5 w-3.5" /> Suspicious Clusters
            </button>
            <button
              onClick={() => setViewMode('tracer')}
              className={`inline-flex items-center gap-1.5 rounded px-3 py-1.5 font-medium transition ${
                viewMode === 'tracer' ? 'bg-white text-blue-700 shadow-sm' : 'text-slate-600'
              }`}
            >
              <GitBranch className="h-3.5 w-3.5" /> Money Flow Tracer (5 Hops)
            </button>
            <button
              onClick={() => setViewMode('coordination')}
              className={`inline-flex items-center gap-1.5 rounded px-3 py-1.5 font-medium transition ${
                viewMode === 'coordination' ? 'bg-white text-blue-700 shadow-sm' : 'text-slate-600'
              }`}
            >
              <ShieldAlert className="h-3.5 w-3.5" /> Coordinated Groups
            </button>
            <button
              onClick={() => setViewMode('playback')}
              className={`inline-flex items-center gap-1.5 rounded px-3 py-1.5 font-medium transition ${
                viewMode === 'playback' ? 'bg-white text-blue-700 shadow-sm' : 'text-slate-600'
              }`}
            >
              <Play className="h-3.5 w-3.5" /> Network Playback
            </button>
          </div>
          <span className="font-mono text-xs text-slate-500">
            {nodes.length} nodes · {edges.length} directed paths
          </span>
        </div>

        {viewMode === 'playback' ? (
          <div className="flex flex-wrap items-center gap-2 text-xs">
            <select
              value={pbClusterId}
              onChange={(e) => {
                setPbAccountId('');
                setPbClusterId(e.target.value);
                loadPlayback(e.target.value, '');
              }}
              className="fg-select py-1.5 text-xs"
            >
              {clusters.map((c) => (
                <option key={c.cluster_id} value={c.cluster_id}>
                  {c.cluster_id} — {c.cluster_name} ({c.account_count})
                </option>
              ))}
            </select>
            <input
              value={pbAccountId}
              onChange={(e) => setPbAccountId(e.target.value)}
              placeholder="or Account ID"
              className="fg-input w-28 py-1.5 text-xs font-mono"
            />
            <select
              value={pbDateFilter}
              onChange={(e) => {
                setPbDateFilter(e.target.value);
                loadPlayback(undefined, undefined, e.target.value);
              }}
              className="fg-select py-1.5 text-xs"
            >
              <option value="all">All Time</option>
              <option value="last_7_days">Last 7d</option>
              <option value="last_30_days">Last 30d</option>
              <option value="last_90_days">Last 90d</option>
            </select>
            <select
              value={pbSpeed}
              onChange={(e) => setPbSpeed(Number(e.target.value))}
              className="fg-select py-1.5 text-xs"
              title="Playback speed"
            >
              <option value={2000}>0.5×</option>
              <option value={1100}>1×</option>
              <option value={550}>2×</option>
            </select>
            <button
              onClick={() => loadPlayback()}
              className="fg-btn-secondary py-1.5 text-xs"
            >
              Load
            </button>
            <button
              onClick={() => {
                setPbPlaying(false);
                setPbStep((s) => Math.max(1, s - 1));
              }}
              className="fg-btn-secondary py-1.5 text-xs"
              disabled={!pbData?.steps?.length || pbStep <= 1}
              title="Step backward"
            >
              <SkipBack className="h-3.5 w-3.5" />
            </button>
            <button
              onClick={() => {
                if (pbData?.steps?.length && pbStep >= pbData.steps.length) setPbStep(1);
                setPbPlaying((p) => !p);
              }}
              className="fg-btn-primary py-1.5 text-xs"
              disabled={!pbData?.steps?.length}
            >
              {pbPlaying ? <Pause className="h-3.5 w-3.5" /> : <Play className="h-3.5 w-3.5" />}
              {pbPlaying ? 'Pause' : pbStep > 0 && pbStep < (pbData?.steps?.length || 0) ? 'Resume' : 'Play'}
            </button>
            <button
              onClick={() => {
                setPbPlaying(false);
                setPbStep((s) => Math.min(pbData?.steps?.length || 0, s + 1));
              }}
              className="fg-btn-secondary py-1.5 text-xs"
              disabled={!pbData?.steps?.length || pbStep >= (pbData?.steps?.length || 0)}
              title="Step forward"
            >
              <SkipForward className="h-3.5 w-3.5" />
            </button>
            <button
              onClick={() => {
                setPbPlaying(false);
                setPbStep(pbData?.steps?.length ? 1 : 0);
              }}
              className="fg-btn-secondary py-1.5 text-xs"
              title="Reset playback"
            >
              <RotateCcw className="h-3.5 w-3.5" />
            </button>
            <span className="ml-auto font-mono text-[11px] text-slate-600">
              {pbStep} / {pbData?.steps?.length || 0}
            </span>
          </div>
        ) : viewMode === 'cluster' ? (
          <div className="flex flex-wrap items-center gap-2">
            <select
              value={bankFilter}
              onChange={(e) => setBankFilter(e.target.value)}
              className="fg-select py-1.5 text-xs"
            >
              <option value="ALL">All Banks</option>
              {banks.map((b) => (
                <option key={b.bank_code} value={b.bank_code}>
                  {b.bank_code} — {b.bank_name}
                </option>
              ))}
            </select>
            <button
              onClick={() => {
                setGraphMode('suspicious');
                setClusterId('');
              }}
              className={`rounded-full border px-3 py-1 text-xs font-medium ${
                graphMode === 'suspicious'
                  ? 'border-blue-300 bg-blue-50 text-blue-700'
                  : 'border-slate-200 bg-white text-slate-600 hover:bg-slate-50'
              }`}
            >
              All Flagged Clusters
            </button>
            {clusters.slice(0, 6).map((c) => (
              <button
                key={c.cluster_id}
                onClick={() => {
                  setClusterId(c.cluster_id);
                  setGraphMode('cluster');
                }}
                className={`rounded-full border px-3 py-1 text-xs font-medium ${
                  graphMode === 'cluster' && clusterId === c.cluster_id
                    ? 'border-red-300 bg-red-50 text-red-700'
                    : 'border-slate-200 bg-white text-slate-600 hover:bg-slate-50'
                }`}
              >
                {c.cluster_name} ({c.account_count})
              </button>
            ))}
            <button onClick={loadClusterGraph} className="fg-btn-secondary py-1.5 text-xs ml-auto">
              <RefreshCw className="h-3.5 w-3.5" />
            </button>
          </div>
        ) : (
          <div className="flex flex-wrap items-end gap-2.5 text-xs">
            <div>
              <label className="mb-1 block text-[10px] font-semibold uppercase text-slate-500">
                Focus Account
              </label>
              <input
                value={traceAccount}
                onChange={(e) => setTraceAccount(e.target.value)}
                placeholder="ACC-10001"
                className="fg-input w-36 py-1.5 text-xs font-mono"
              />
            </div>
            <div>
              <label className="mb-1 block text-[10px] font-semibold uppercase text-slate-500">
                Transaction Ref (opt)
              </label>
              <input
                value={traceTxId}
                onChange={(e) => setTraceTxId(e.target.value)}
                placeholder="TXN-..."
                className="fg-input w-36 py-1.5 text-xs font-mono"
              />
            </div>
            <div>
              <label className="mb-1 block text-[10px] font-semibold uppercase text-slate-500">
                Date Range (IST)
              </label>
              <select
                value={traceDateFilter}
                onChange={(e) => setTraceDateFilter(e.target.value)}
                className="fg-select py-1.5 text-xs"
              >
                <option value="all">All Time</option>
                <option value="last_7_days">Last 7 days</option>
                <option value="this_week">This week</option>
                <option value="last_30_days">Last 30 days</option>
              </select>
            </div>
            <div>
              <label className="mb-1 block text-[10px] font-semibold uppercase text-slate-500">
                Min Amount (₹)
              </label>
              <input
                type="number"
                value={traceMinAmount}
                onChange={(e) => setTraceMinAmount(e.target.value)}
                className="fg-input w-28 py-1.5 text-xs font-mono"
              />
            </div>
            <div>
              <label className="mb-1 block text-[10px] font-semibold uppercase text-slate-500">
                Max Depth: {traceHops} hop(s)
              </label>
              <input
                type="range"
                min={1}
                max={5}
                value={traceHops}
                onChange={(e) => setTraceHops(Number(e.target.value))}
                className="w-28 accent-blue-600"
              />
            </div>
            <button onClick={() => runFlowTrace()} className="fg-btn-primary py-1.5 text-xs">
              Trace Funds
            </button>
          </div>
        )}
      </div>

      {/* Playback Active Step Readout */}
      {viewMode === 'playback' && pbData?.steps && pbStep > 0 && pbData.steps[pbStep - 1] && (() => {
        const s = pbData.steps[pbStep - 1];
        const pooled = s.attribution_type === 'possible_flow_relationship';
        return (
          <div className={`fg-panel p-3.5 flex flex-wrap items-center justify-between gap-3 text-xs border-l-4 ${pooled ? 'border-l-amber-500' : 'border-l-blue-600'}`}>
            <div className="space-y-0.5">
              <p className="font-mono text-[11px] text-slate-500">
                Tx #{s.step} of {pbData.steps.length} · {s.transaction_id} · {s.timestamp_ist || formatDateTime(s.timestamp)} · Hop {s.hop_distance ?? 0} from start
              </p>
              <p className="text-sm font-semibold text-slate-900">
                <span className="font-mono text-blue-700">{s.sender_account}</span> ({s.sender_bank}) →{' '}
                <span className="font-mono text-blue-700">{s.receiver_account}</span> ({s.receiver_bank}){' '}
                · <span className="font-mono">{formatCurrency(s.amount)}</span>
              </p>
              <p className="text-[11px] text-slate-600">{s.attribution_note}</p>
            </div>
            <span className={`rounded-full border px-2.5 py-1 text-[10px] font-semibold ${pooled ? 'border-amber-300 bg-amber-50 text-amber-800' : 'border-blue-200 bg-blue-50 text-blue-700'}`}>
              {pooled ? 'Pooled / Uncertain Attribution' : 'Direct Transfer Edge'}
            </span>
          </div>
        );
      })()}

      {/* Notice */}
      <div className="flex items-start gap-2 rounded-md border border-blue-200 bg-blue-50 px-3.5 py-2 text-xs text-blue-900">
        <Info className="mt-0.5 h-3.5 w-3.5 shrink-0 text-blue-600" />
        <span>
          {traceInfo ||
            'A connected account is not automatically suspicious. Click any node to inspect or expand connected paths, and click any arrow edge to inspect amount, timestamp, and reason.'}
        </span>
      </div>

      {/* Canvas or Coordination View */}
      {error ? (
        <EmptyState error={error} />
      ) : loading ? (
        <LoadingSpinner label="Analyzing cross-bank network..." />
      ) : viewMode === 'coordination' && coordData ? (
        <div className="space-y-5">
          <div className="rounded-md border border-blue-200 bg-blue-50 px-4 py-2.5 text-xs text-blue-900">
            <strong>Mandatory Distinction:</strong> {coordData.distinction_notice}
          </div>

          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            {coordData.groups.map((g: any) => (
              <div key={g.group_id} className="fg-panel p-4 space-y-2.5 text-xs">
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <p className="font-mono font-bold text-blue-700">{g.group_id}</p>
                    <p className="text-slate-600">{g.account_count} accounts · {g.banks_represented} banks · {g.transaction_count} internal txns</p>
                  </div>
                  <span className="rounded-full border border-red-200 bg-red-50 px-2 py-0.5 font-mono text-[10px] font-bold text-red-700">
                    Risk {g.group_risk_score}
                  </span>
                </div>
                <div className="flex flex-wrap gap-1.5 text-[10px]">
                  <span className="rounded border border-slate-200 bg-slate-50 px-1.5 py-0.5">A. Connected: {g.classification.connected_accounts}</span>
                  <span className="rounded border border-amber-200 bg-amber-50 px-1.5 py-0.5 text-amber-800">B. Potentially Coordinated: {g.classification.potentially_coordinated_network ? 'Yes' : 'No'}</span>
                  <span className="rounded border border-slate-200 bg-white px-1.5 py-0.5 text-slate-500">C. Verified Ownership: No</span>
                </div>
                <p className="text-[11px] text-slate-600">
                  In: <strong>{formatCurrency(g.total_incoming_value, true)}</strong> · Out: <strong>{formatCurrency(g.total_outgoing_value, true)}</strong> · Common Dest: {g.common_destinations} · Repeated Paths: {g.repeated_relationships}
                </p>
                <div className="flex flex-wrap gap-1">
                  {g.suspicious_flow_patterns.map((p: string) => (
                    <span key={p} className="rounded bg-red-50 border border-red-200 px-1.5 py-0.5 font-mono text-[9px] text-red-700">{p}</span>
                  ))}
                </div>
                <div className="flex items-center justify-between border-t border-slate-100 pt-2">
                  <span className="font-mono text-[10px] text-slate-500">{g.banks.join(', ')}</span>
                  <button onClick={() => setExplainGroup(g)} className="rounded border border-blue-200 bg-blue-50 px-2.5 py-1 text-[11px] font-semibold text-blue-700 hover:bg-blue-100">
                    View Network Explanation
                  </button>
                </div>
              </div>
            ))}
          </div>

          <div className="fg-panel overflow-hidden">
            <div className="border-b border-slate-200 px-4 py-3 text-sm font-bold text-slate-900">
              Common Destinations ({coordData.common_destinations.length})
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="bg-slate-50 text-[10px] uppercase text-slate-500">
                  <tr><th className="px-3 py-2">Destination</th><th className="px-3 py-2">Bank</th><th className="px-3 py-2 text-right">Senders (Flagged)</th><th className="px-3 py-2 text-right">Total Value</th><th className="px-3 py-2">Explanation</th></tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {coordData.common_destinations.slice(0, 10).map((cd: any) => (
                    <tr key={cd.destination_account}>
                      <td className="px-3 py-2 font-mono font-bold text-blue-700"><Link to={`/accounts/${cd.destination_account}`}>{cd.destination_account}</Link></td>
                      <td className="px-3 py-2 font-mono">{cd.bank_code}</td>
                      <td className="px-3 py-2 text-right font-mono">{cd.sender_count} ({cd.flagged_sender_count})</td>
                      <td className="px-3 py-2 text-right font-mono font-semibold">{formatCurrency(cd.total_value, true)}</td>
                      <td className="px-3 py-2 text-[11px] text-slate-600 max-w-md">{cd.explanation}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          <div className="fg-panel overflow-hidden">
            <div className="border-b border-slate-200 px-4 py-3 text-sm font-bold text-slate-900">
              Delayed Money Movement (1–7 Days, Possible Pooled Flows)
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="bg-slate-50 text-[10px] uppercase text-slate-500">
                  <tr><th className="px-3 py-2">Account</th><th className="px-3 py-2">Incoming → Outgoing</th><th className="px-3 py-2 text-right">Elapsed</th><th className="px-3 py-2 text-right">Received → Sent</th><th className="px-3 py-2">Attribution</th></tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {coordData.delayed_network_links.slice(0, 12).map((dl: any, i: number) => (
                    <tr key={i}>
                      <td className="px-3 py-2 font-mono font-bold text-blue-700"><Link to={`/accounts/${dl.receiving_account}`}>{dl.receiving_account}</Link></td>
                      <td className="px-3 py-2 font-mono text-[11px]">{dl.incoming_tx_id} → {dl.outgoing_tx_id}</td>
                      <td className="px-3 py-2 text-right font-mono">{dl.elapsed_days.toFixed(1)}d</td>
                      <td className="px-3 py-2 text-right font-mono">{formatCurrency(dl.amount_received, true)} → {formatCurrency(dl.amount_sent, true)} ({dl.pct_of_incoming}%)</td>
                      <td className="px-3 py-2 text-[10px] font-mono text-slate-600">{dl.attribution_type}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          {explainGroup && (
            <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
              <div className="absolute inset-0 bg-slate-900/40" onClick={() => setExplainGroup(null)} />
              <div className="relative z-10 w-full max-w-lg rounded-lg border border-slate-200 bg-white p-5 shadow-xl space-y-3 text-xs">
                <div className="flex items-start justify-between">
                  <h3 className="text-base font-bold text-slate-900">Network Explanation — {explainGroup.group_id}</h3>
                  <button onClick={() => setExplainGroup(null)} className="text-slate-400 hover:text-slate-700"><X className="h-5 w-5" /></button>
                </div>
                <p className="text-slate-700 leading-relaxed">{explainGroup.explanation}</p>
                <div className="rounded border border-amber-200 bg-amber-50 p-3 text-amber-900">
                  <strong>Ownership Note:</strong> {explainGroup.classification.ownership_note}
                </div>
                <div className="flex flex-wrap gap-1.5">
                  {explainGroup.member_accounts.map((m: string) => (
                    <Link key={m} to={`/accounts/${m}`} onClick={() => setExplainGroup(null)} className="rounded bg-slate-100 px-2 py-0.5 font-mono text-[11px] text-blue-700 hover:underline">{m}</Link>
                  ))}
                </div>
              </div>
            </div>
          )}
        </div>
      ) : (
        <div className="fg-panel relative h-[560px] overflow-hidden bg-slate-50">
          <ReactFlow
            key={`${viewMode}-${clusterId || pbClusterId || 'all'}-${pbAccountId || 'none'}-${pbData?.steps?.length || 0}`}
            nodes={nodes}
            edges={edges}
            onNodesChange={onNodesChange}
            onEdgesChange={onEdgesChange}
            nodeTypes={NODE_TYPES}
            fitView
            fitViewOptions={{ padding: 0.25 }}
            onNodeClick={(_, node) => {
              setSelectedNode(node.data);
              setSelectedEdge(null);
            }}
            onEdgeClick={(_, edge) => {
              setSelectedEdge(edgeMap.get(edge.id) || null);
              setSelectedNode(null);
            }}
            onPaneClick={() => {
              setSelectedNode(null);
              setSelectedEdge(null);
            }}
          >
            <Background color="#cbd5e1" gap={24} size={1} />
            <Controls />
            <MiniMap maskColor="rgba(241, 245, 249, 0.72)" />
          </ReactFlow>

          {/* Clean Light Legend + Reset View */}
          <div className="absolute left-3 top-3 z-10 flex flex-wrap items-center gap-3 rounded-md border border-slate-200 bg-white/95 px-3 py-1.5 text-[11px] text-slate-700 shadow-sm">
            <span className="flex items-center gap-1"><span className="h-2 w-2 rounded-full bg-red-600" /> High Risk</span>
            <span className="flex items-center gap-1"><span className="h-2 w-2 rounded-full bg-amber-500" /> Medium Risk</span>
            <span className="flex items-center gap-1"><span className="h-2 w-2 rounded-full bg-emerald-600" /> Low Risk</span>
            <span className="flex items-center gap-1"><span className="h-2 w-2 rounded-full bg-sky-600" /> Merchant</span>
            <button
              onClick={() => (viewMode === 'cluster' ? loadClusterGraph() : runFlowTrace())}
              className="ml-1 rounded border border-slate-200 bg-slate-50 px-2 py-0.5 text-[10px] font-medium text-slate-700 hover:bg-slate-100"
            >
              Reset View
            </button>
          </div>

          {/* Selected Node Popover */}
          {selectedNode && (
            <div className="absolute right-4 top-4 z-20 w-72 rounded-lg border border-slate-200 bg-white p-4 shadow-lg space-y-2.5 text-xs">
              <div className="flex items-start justify-between">
                <div>
                  <p className="font-mono text-sm font-bold text-slate-900">
                    {selectedNode.account_id}
                  </p>
                  <p className="text-slate-600">{selectedNode.account_name}</p>
                </div>
                <button onClick={() => setSelectedNode(null)} className="text-slate-400 hover:text-slate-700">
                  <X className="h-4 w-4" />
                </button>
              </div>
              <p className="text-slate-600">
                Bank: <strong>{selectedNode.bank_code}</strong> · Type:{' '}
                <span className="capitalize">{selectedNode.account_type}</span> ·{' '}
                <strong>{selectedNode.risk_category}</strong> ({selectedNode.risk_score.toFixed(0)})
              </p>
              <div className="flex flex-wrap gap-2 pt-1">
                <Link to={`/accounts/${selectedNode.account_id}`} className="fg-btn-primary py-1 text-[11px]">
                  Account Details
                </Link>
                <button
                  onClick={() => {
                    setViewMode('tracer');
                    setTraceAccount(selectedNode.account_id);
                    runFlowTrace(selectedNode.account_id);
                  }}
                  className="fg-btn-secondary py-1 text-[11px]"
                >
                  Expand Paths
                </button>
                <button
                  onClick={() => setExplainAccountId(selectedNode.account_id)}
                  className="fg-btn-secondary py-1 text-[11px]"
                >
                  Explain Risk
                </button>
              </div>
            </div>
          )}

          {/* Selected Edge Popover */}
          {selectedEdge && (
            <div className="absolute right-4 top-4 z-20 w-72 rounded-lg border border-slate-200 bg-white p-4 shadow-lg space-y-1.5 text-xs">
              <div className="flex items-start justify-between">
                <div>
                  <p className="text-[10px] font-semibold uppercase text-blue-700">Transfer Path</p>
                  <p className="font-mono text-lg font-bold text-slate-900">
                    {formatCurrency(selectedEdge.total_amount)}
                  </p>
                </div>
                <button onClick={() => setSelectedEdge(null)} className="text-slate-400 hover:text-slate-700">
                  <X className="h-4 w-4" />
                </button>
              </div>
              {selectedEdge.transaction_id && (
                <p className="font-mono text-[11px] text-slate-600">Ref: {selectedEdge.transaction_id}</p>
              )}
              <p className="text-slate-700">
                <span className="font-mono font-semibold">{selectedEdge.sender_account}</span> ({selectedEdge.sender_bank}) →{' '}
                <span className="font-mono font-semibold">{selectedEdge.receiver_account}</span> ({selectedEdge.receiver_bank})
              </p>
              <p className="text-slate-500">Latest: {formatDateTime(selectedEdge.latest_timestamp)}</p>
              <p className="rounded bg-slate-50 p-2 text-[11px] text-slate-700 border border-slate-200">
                <strong>Reason:</strong> {selectedEdge.path_reason || 'Recorded transaction link'}
              </p>
            </div>
          )}
        </div>
      )}

      <ExplainAlertModal accountId={explainAccountId} onClose={() => setExplainAccountId(null)} />
    </div>
  );
};
