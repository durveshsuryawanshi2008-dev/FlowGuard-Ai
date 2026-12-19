import type {
  AccountActivityData,
  AccountDetail,
  AccountSummary,
  AlertItem,
  AnalyticsData,
  Bank,
  ClusterItem,
  DashboardData,
  DataSourceSummary,
  DatasetImportRecord,
  FlowTraceData,
  InvestigationCase,
  MetricsData,
  MovementAnalyticsData,
  NetworkEdgeData,
  NetworkNodeData,
  ReportSummary,
  ScenarioCatalogItem,
  Transaction,
} from '../types';

const API_BASE = import.meta.env.VITE_API_BASE_URL || '/api';

async function request<T>(path: string, options?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: options?.body instanceof FormData ? undefined : { 'Content-Type': 'application/json' },
    ...options,
  });
  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const err = await res.json();
      detail = err.detail || err.message || detail;
    } catch {
      // ignore json parse failure
    }
    throw new Error(detail);
  }
  return res.json() as Promise<T>;
}

function buildQuery(params: Record<string, string | number | boolean | undefined>): string {
  const qs = new URLSearchParams();
  Object.entries(params).forEach(([k, v]) => {
    if (v !== undefined && v !== '' && v !== null) qs.append(k, String(v));
  });
  const str = qs.toString();
  return str ? `?${str}` : '';
}

export const api = {
  health: () =>
    request<{ status: string; version: string; counts: Record<string, number> }>('/health'),

  getDashboard: (params: Record<string, string | number | boolean | undefined> = {}) =>
    request<DashboardData>(`/dashboard${buildQuery(params)}`),

  getTransactions: (params: Record<string, string | number | boolean | undefined>) =>
    request<{
      items: Transaction[];
      total: number;
      page: number;
      page_size: number;
      total_pages: number;
      banks: string[];
    }>(`/transactions${buildQuery(params)}`),

  getAccounts: (params: Record<string, string | number | boolean | undefined> = {}) =>
    request<{ items: AccountSummary[]; total: number }>(`/accounts${buildQuery(params)}`),

  getAccountDetail: (accountId: string) =>
    request<AccountDetail>(`/accounts/${encodeURIComponent(accountId)}`),

  getAccountActivity: (
    accountId: string,
    params: { date_filter: string; start_date?: string; end_date?: string }
  ) =>
    request<AccountActivityData>(
      `/accounts/${encodeURIComponent(accountId)}/activity${buildQuery(params)}`
    ),

  getAccountFlowTrace: (
    accountId: string,
    params: {
      hops?: number;
      tx_id?: string;
      date_filter?: string;
      start_date?: string;
      end_date?: string;
      min_amount?: number;
    } = {}
  ) =>
    request<FlowTraceData>(
      `/accounts/${encodeURIComponent(accountId)}/flow-trace${buildQuery(params)}`
    ),

  explainAlert: (alertId: string) =>
    request<any>(`/alerts/${encodeURIComponent(alertId)}/explain`),

  explainAccount: (accountId: string) =>
    request<any>(`/accounts/${encodeURIComponent(accountId)}/explain`),

  getBankComparison: (params: Record<string, string | undefined> = {}) =>
    request<any>(`/analytics/banks${buildQuery(params)}`),

  getModelPerformance: () => request<any>('/model/performance'),

  trainModel: (datasetSource = 'demo_generated') =>
    request<any>(`/model/train?dataset_source=${encodeURIComponent(datasetSource)}`, {
      method: 'POST',
    }),

  getBankRelationships: (datasetSource = 'all') =>
    request<any>(`/analytics/bank-relationships?dataset_source=${encodeURIComponent(datasetSource)}`),

  getDataDictionary: () => request<any>('/data/dictionary'),

  getAccountIntelligence: (accountId: string) =>
    request<any>(`/accounts/${encodeURIComponent(accountId)}/intelligence`),

  getNetworkCoordination: () => request<any>('/network/coordination'),

  getNetworkPlayback: (
    params: {
      cluster_id?: string;
      account_id?: string;
      date_filter?: string;
      start_date?: string;
      end_date?: string;
      limit?: number;
    } = {}
  ) => request<any>(`/network/playback${buildQuery(params)}`),

  getGuidedDemo: () => request<any>('/demo/guided'),

  downloadCasePdfUrl: (caseId: string) =>
    `${API_BASE}/cases/${encodeURIComponent(caseId)}/report/pdf`,

  downloadCaseEvidenceCsvUrl: (caseId: string) =>
    `${API_BASE}/cases/${encodeURIComponent(caseId)}/evidence/csv`,

  // v5.0 Intelligence APIs
  getAccountInsights: (accountId: string) =>
    request<any>(`/accounts/${encodeURIComponent(accountId)}/insights`),

  simulateThreshold: (params: {
    threshold: number;
    dataset_scope?: string;
    score_mode?: string;
  }) => request<any>(`/simulator/threshold${buildQuery(params)}`),

  getCorridors: (params: {
    date_filter?: string;
    start_date?: string;
    end_date?: string;
    bank?: string;
  } = {}) => request<any>(`/analytics/corridors${buildQuery(params)}`),

  getAlertQueue: (params: {
    priority?: string;
    status?: string;
    sort_by?: string;
    sort_dir?: string;
    search?: string;
  } = {}) => request<any>(`/alerts/queue${buildQuery(params)}`),

  bulkUpdateAlerts: (alertIds: string[], status: string) =>
    request<any>('/alerts/bulk-status', {
      method: 'POST',
      body: JSON.stringify({ alert_ids: alertIds, status }),
    }),

  getDriftMonitoring: () => request<any>('/monitoring/drift'),

  getBehaviourComparison: () => request<any>('/comparison/behaviour'),

  getDetailedEvaluation: () => request<any>('/evaluation/detailed'),

  getCaseDetail: (caseId: string) =>
    request<any>(`/cases/${encodeURIComponent(caseId)}`),

  addCaseNote: (caseId: string, payload: { author: string; note_text: string }) =>
    request<any>(`/cases/${encodeURIComponent(caseId)}/notes`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  getNetwork: (params: {
    mode: 'suspicious' | 'all' | 'cluster';
    cluster_id?: string;
    bank?: string;
    min_risk?: number;
    include_merchants?: boolean;
    limit_nodes?: number;
  }) =>
    request<{
      nodes: NetworkNodeData[];
      edges: NetworkEdgeData[];
      banks: Bank[];
      clusters: ClusterItem[];
    }>(`/network${buildQuery(params)}`),

  getAlerts: (status?: string, riskCategory?: string) =>
    request<{ items: AlertItem[]; total: number }>(
      `/alerts${buildQuery({
        status: status && status !== 'all' ? status : undefined,
        risk_category: riskCategory && riskCategory !== 'all' ? riskCategory : undefined,
      })}`
    ),

  updateAlertStatus: (alertId: string, status: AlertItem['status']) =>
    request<{ alert_id: string; status: string }>(`/alerts/${alertId}`, {
      method: 'PATCH',
      body: JSON.stringify({ status }),
    }),

  getClusters: () => request<{ items: ClusterItem[]; total: number }>('/clusters'),

  getAnalytics: () => request<AnalyticsData>('/analytics'),

  getMovementAnalytics: (params: Record<string, string | undefined> = {}) =>
    request<MovementAnalyticsData>(`/analytics/movement${buildQuery(params)}`),

  getMetrics: () => request<MetricsData>('/metrics'),

  // Investigation Cases & Simulated Recovery
  getCases: (status = 'all') =>
    request<{
      items: InvestigationCase[];
      summary: {
        total_cases: number;
        open_cases: number;
        resolved_cases: number;
        total_under_investigation: number;
        total_traced: number;
        total_simulated_frozen: number;
        total_simulated_recovered: number;
      };
      disclaimer: string;
    }>(`/cases${buildQuery({ status })}`),

  createCase: (payload: Partial<InvestigationCase> & { account_id: string }) =>
    request<InvestigationCase>('/cases', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  updateCase: (caseId: string, payload: Partial<InvestigationCase>) =>
    request<InvestigationCase>(`/cases/${encodeURIComponent(caseId)}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),

  deleteCase: (caseId: string) =>
    request<{ deleted: string }>(`/cases/${encodeURIComponent(caseId)}`, {
      method: 'DELETE',
    }),

  // Scenario Lab
  getScenarios: () => request<{ items: ScenarioCatalogItem[] }>('/scenarios'),

  runScenario: (key: string, allowDuplicate = false) =>
    request<any>(`/scenarios/${encodeURIComponent(key)}/run`, {
      method: 'POST',
      body: JSON.stringify({ allow_duplicate: allowDuplicate }),
    }),

  resetScenario: (tag: string) =>
    request<any>(`/scenarios/${encodeURIComponent(tag)}`, {
      method: 'DELETE',
    }),

  // Dataset Imports
  getImports: () =>
    request<{ items: DatasetImportRecord[]; data_sources: DataSourceSummary[] }>('/imports'),

  importIbmAmlSim: (payload?: {
    max_transactions?: number;
    target_fraud_accounts?: number;
    scale_to_inr?: number;
    auto_detect?: boolean;
  }) =>
    request<any>('/imports/ibm-amlsim', {
      method: 'POST',
      body: JSON.stringify(payload || {}),
    }),

  getReportSummary: () => request<ReportSummary>('/reports/summary'),
  downloadReportUrl: (format: 'csv' | 'pdf') => `${API_BASE}/reports/export/${format}`,
  sampleCsvUrl: () => `${API_BASE}/data/sample-csv`,

  runDetection: (payload?: {
    use_isolation_forest?: boolean;
    medium_threshold?: number;
    high_threshold?: number;
  }) =>
    request<any>('/detect', {
      method: 'POST',
      body: JSON.stringify(payload || {}),
    }),

  generateData: (payload: {
    num_accounts: number;
    num_transactions: number;
    seed?: number;
    auto_detect: boolean;
    preserve_imported?: boolean;
  }) =>
    request<any>('/generate-data', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  clearDemoOnly: () => request<any>('/data/clear-demo', { method: 'POST' }),
  clearData: () => request<any>('/data/clear', { method: 'POST' }),
  reloadSample: () => request<any>('/data/reload-sample', { method: 'POST' }),

  uploadCsv: (file: File, mode: 'append' | 'replace', autoDetect: boolean) => {
    const form = new FormData();
    form.append('file', file);
    return request<any>(`/upload?mode=${mode}&auto_detect=${autoDetect}`, {
      method: 'POST',
      body: form,
    });
  },
};

export function formatCurrency(value: number, compact = false): string {
  const num = Number(value || 0);
  if (compact) {
    const abs = Math.abs(num);
    if (abs >= 10_000_000) return `₹${(num / 10_000_000).toFixed(2)} Cr`;
    if (abs >= 100_000) return `₹${(num / 100_000).toFixed(2)} L`;
    if (abs >= 1_000) return `₹${(num / 1_000).toFixed(1)}K`;
  }
  return new Intl.NumberFormat('en-IN', {
    style: 'currency',
    currency: 'INR',
    maximumFractionDigits: Math.abs(num) >= 1000 ? 0 : 2,
  }).format(num);
}

export function formatDateTime(iso: string): string {
  if (!iso) return '—';
  const d = new Date(iso.endsWith('Z') ? iso : `${iso}Z`);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString('en-IN', {
    timeZone: 'Asia/Kolkata',
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  });
}

export function formatShortDate(dateStr: string): string {
  if (!dateStr) return '';
  const d = new Date(`${dateStr}T00:00:00Z`);
  if (Number.isNaN(d.getTime())) return dateStr;
  return d.toLocaleDateString('en-IN', { month: 'short', day: 'numeric' });
}

export function datasetSourceLabel(src?: string): { text: string; cls: string } {
  switch (src) {
    case 'ibm_amlsim':
      return {
        text: 'IBM AMLSim',
        cls: 'border-violet-200 bg-violet-50 text-violet-700',
      };
    case 'scenario_lab':
      return {
        text: 'Scenario Lab',
        cls: 'border-amber-200 bg-amber-50 text-amber-700',
      };
    case 'csv_upload':
      return {
        text: 'CSV Import',
        cls: 'border-emerald-200 bg-emerald-50 text-emerald-700',
      };
    default:
      return {
        text: 'DEMO/SYNTHETIC',
        cls: 'border-blue-200 bg-blue-50 text-blue-700',
      };
  }
}
