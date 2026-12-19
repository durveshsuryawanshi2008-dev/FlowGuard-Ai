export interface ReasonCode {
  code: string;
  label: string;
  detail: string;
  weight: number;
  severity: 'high' | 'medium' | 'low' | 'info';
}

export interface Bank {
  bank_code: string;
  bank_name: string;
  country: string;
  color: string;
}

export interface DataSourceSummary {
  source: string;
  label: string;
  tx_count: number;
  account_count: number;
  total_volume: number;
}

export interface InvestigationCase {
  case_id: string;
  account_id: string;
  account_name?: string;
  bank_code?: string;
  risk_score?: number;
  risk_category?: string;
  dataset_source?: string;
  related_transactions: string[];
  assigned_investigator: string;
  notes: string;
  status: 'open' | 'under_review' | 'escalated' | 'resolved' | 'dismissed';
  amount_under_review: number;
  amount_traced: number;
  simulated_amount_frozen: number;
  simulated_amount_recovered: number;
  created_at: string;
  updated_at: string;
}

export interface DashboardData {
  currency: string;
  timezone: string;
  date_filter: { preset: string; start_ist: string | null; end_ist: string | null };
  kpis: {
    total_accounts: number;
    total_transactions: number;
    suspicious_accounts: number;
    high_risk_accounts: number;
    medium_risk_accounts: number;
    low_risk_accounts: number;
    suspicious_clusters: number;
    total_volume: number;
    cross_bank_transactions: number;
    cross_bank_ratio: number;
    flagged_transactions: number;
    merchants_monitored: number;
    merchants_flagged: number;
    open_investigations: number;
    resolved_investigations: number;
    amount_under_investigation: number;
    amount_traced: number;
    simulated_amount_frozen: number;
    simulated_amount_recovered: number;
  };
  risk_distribution: Array<{ name: string; value: number; color: string }>;
  activity_trend: Array<{
    date: string;
    tx_count: number;
    volume: number;
    flagged_count: number;
    cross_bank_count: number;
  }>;
  highest_value_accounts: Array<{
    account_id: string;
    account_name: string;
    bank_code: string;
    account_type: string;
    risk_score: number;
    risk_category: string;
    dataset_source: string;
    received: number;
    sent: number;
    total_value: number;
  }>;
  most_active_accounts: Array<{
    account_id: string;
    account_name: string;
    bank_code: string;
    account_type: string;
    risk_score: number;
    risk_category: string;
    dataset_source: string;
    tx_count: number;
  }>;
  bank_stats: Array<{
    bank_code: string;
    bank_name: string;
    color: string;
    country: string;
    account_count: number;
    flagged_accounts: number;
    tx_count: number;
    outbound_volume: number;
    inbound_volume: number;
  }>;
  recent_alerts: AlertItem[];
  recent_investigations: InvestigationCase[];
  data_sources: DataSourceSummary[];
  latest_run: DetectionRun | null;
  disclaimer: string;
}

export interface Transaction {
  transaction_id: string;
  sender_account: string;
  receiver_account: string;
  sender_bank: string;
  receiver_bank: string;
  sender_name?: string;
  receiver_name?: string;
  sender_risk?: string;
  receiver_risk?: string;
  amount: number;
  currency: string;
  timestamp: string;
  status: string;
  channel: string;
  tx_type?: string;
  memo: string;
  dataset_source?: string;
  scenario_tag?: string | null;
  source_label?: string | null;
}

export interface AccountSummary {
  account_id: string;
  account_name: string;
  bank_code: string;
  bank_name?: string;
  bank_color?: string;
  account_type: string;
  kyc_verified: number;
  opened_date: string;
  country: string;
  opening_balance: number;
  current_balance: number;
  currency: string;
  dataset_source: string;
  scenario_tag?: string | null;
  investigation_status: string;
  risk_score: number;
  rule_score: number;
  anomaly_score: number;
  risk_category: 'Low Risk' | 'Medium Risk' | 'High Risk';
  reason_codes: ReasonCode[];
  cluster_id: string | null;
  is_flagged: number;
  tx_count: number;
  suspicious_tx_count?: number;
  counterparties?: number;
  latest_suspicious_activity?: string | null;
  total_in: number;
  total_out: number;
  net_flow: number;
}

export interface AccountDetail extends AccountSummary {
  stats: {
    opening_balance: number;
    total_in: number;
    total_out: number;
    in_count: number;
    out_count: number;
    tx_count: number;
    net_flow: number;
    current_balance: number;
  };
  cluster: ClusterItem | null;
  connected_accounts: Array<{
    account_id: string;
    account_name: string;
    bank_code: string;
    account_type: string;
    risk_score: number;
    risk_category: string;
    cluster_id: string | null;
    dataset_source: string;
    direction: 'inbound' | 'outbound';
    total_amount: number;
    tx_count: number;
    first_tx_date: string;
    latest_tx_date: string;
  }>;
  transactions: Transaction[];
  cases: InvestigationCase[];
  disclaimer: string;
}

export interface AccountActivityData {
  account_id: string;
  timezone: string;
  preset: string;
  start_ist: string | null;
  end_ist: string | null;
  summary: {
    money_received: number;
    money_sent: number;
    net_flow: number;
    incoming_count: number;
    outgoing_count: number;
    largest_incoming: number;
    largest_outgoing: number;
  };
  daily_series: Array<{
    date: string;
    money_in: number;
    money_out: number;
    tx_count: number;
    volume: number;
  }>;
  counterparty_breakdown: Array<{
    account_id: string;
    bank_code: string;
    money_in: number;
    money_out: number;
    tx_count: number;
  }>;
}

export interface FlowTraceData {
  focus_account: string;
  hops: number;
  nodes: Array<{
    account_id: string;
    account_name: string;
    bank_code: string;
    bank_color: string;
    account_type: string;
    risk_score: number;
    risk_category: string;
    is_flagged: number;
    cluster_id: string | null;
    hop_level: number;
  }>;
  edges: Array<{
    id: string;
    sender_account: string;
    receiver_account: string;
    sender_bank: string;
    receiver_bank: string;
    total_amount: number;
    tx_count: number;
    latest_timestamp: string;
    is_flagged: boolean;
  }>;
  disclaimer: string;
}

export interface ClusterItem {
  cluster_id: string;
  cluster_name: string;
  cluster_type: string;
  risk_level: string;
  avg_risk_score: number;
  account_count: number;
  transaction_count: number;
  total_volume: number;
  banks_involved: string[];
  member_accounts: string[];
  summary: string;
  created_at: string;
}

export interface AlertItem {
  alert_id: string;
  account_id: string;
  account_name?: string;
  bank_code?: string;
  dataset_source?: string;
  cluster_id: string | null;
  risk_score: number;
  risk_category: string;
  primary_reason: string;
  reason_codes?: ReasonCode[];
  status: 'open' | 'reviewing' | 'dismissed' | 'escalated';
  created_at: string;
}

export interface NetworkNodeData {
  account_id: string;
  account_name: string;
  bank_code: string;
  bank_name: string;
  bank_color: string;
  account_type: string;
  dataset_source?: string;
  risk_score: number;
  risk_category: 'Low Risk' | 'Medium Risk' | 'High Risk';
  cluster_id: string | null;
  is_flagged: number;
  reason_codes: ReasonCode[];
  tx_count: number;
  total_in: number;
  total_out: number;
}

export interface NetworkEdgeData {
  id: string;
  sender_account: string;
  receiver_account: string;
  sender_bank: string;
  receiver_bank: string;
  tx_count: number;
  total_amount: number;
  latest_timestamp: string;
  first_timestamp: string;
  is_cross_bank: boolean;
  is_flagged: boolean;
  channels: string;
}

export interface DetectionRun {
  run_id: string;
  executed_at: string;
  accounts_analyzed: number;
  transactions_analyzed: number;
  flagged_accounts: number;
  high_risk_count: number;
  medium_risk_count: number;
  low_risk_count: number;
  clusters_detected: number;
  isolation_forest_enabled: number;
  has_ground_truth: number;
  precision_score: number | null;
  recall_score: number | null;
  f1_score: number | null;
  false_positives: number | null;
  true_positives: number | null;
  true_negatives: number | null;
  false_negatives: number | null;
  duration_ms: number;
  notes: string;
}

export interface AnalyticsData {
  score_distribution: Array<{ range: string; normal: number; suspicious: number; merchants: number }>;
  volume_trends: Array<{
    date: string;
    tx_count: number;
    total_volume: number;
    flagged_volume: number;
    cross_bank_count: number;
  }>;
  bank_activity: Array<{
    bank_code: string;
    bank_name: string;
    color: string;
    accounts: number;
    flagged: number;
    sent_count: number;
    received_count: number;
    sent_volume: number;
    received_volume: number;
  }>;
  reason_breakdown: Array<{ reason: string; count: number }>;
  cluster_stats: Array<{
    cluster_type: string;
    cluster_count: number;
    total_accounts: number;
    total_volume: number;
    avg_score: number;
  }>;
  cross_bank_corridors: Array<{
    sender_bank: string;
    receiver_bank: string;
    tx_count: number;
    total_volume: number;
    flagged_count: number;
  }>;
  merchant_check: Array<{
    account_id: string;
    account_name: string;
    bank_code: string;
    risk_score: number;
    risk_category: string;
    is_flagged: number;
    tx_count: number;
    inflow: number;
  }>;
}

export interface MovementAnalyticsData {
  timezone: string;
  currency: string;
  preset: string;
  summary: {
    total_money_transferred: number;
    total_money_received: number;
    total_money_sent: number;
    interbank_volume: number;
    interbank_count: number;
    filtered_transactions: number;
  };
  highest_value_transactions: Transaction[];
  most_active_accounts: any[];
  highest_received_accounts: any[];
  highest_sent_accounts: any[];
  highest_counterparty_accounts: any[];
  most_rapid_activity_accounts: any[];
  highest_risk_accounts: any[];
  daily_trends: Array<{ date: string; volume: number; tx_count: number; interbank_volume: number }>;
  weekly_trends: Array<{ week: string; volume: number; tx_count: number }>;
  note: string;
}

export interface MetricsData {
  has_ground_truth: boolean;
  latest_run: DetectionRun | null;
  precision: number | null;
  recall: number | null;
  f1_score: number | null;
  confusion_matrix: {
    true_positives: number;
    false_positives: number;
    false_negatives: number;
    true_negatives: number;
  };
  pattern_recall: Array<{
    pattern_type: string;
    dataset_source?: string;
    total: number;
    detected: number;
    avg_score: number;
  }>;
  run_history: DetectionRun[];
  leakage_note: string;
}

export interface DatasetImportRecord {
  import_id: string;
  dataset_name: string;
  source_url: string;
  licence: string;
  dataset_source: string;
  imported_at: string;
  original_row_count: number;
  imported_row_count: number;
  rejected_row_count: number;
  duplicate_count: number;
  accounts_imported: number;
  rejection_reasons: Record<string, number>;
  notes: string;
}

export interface ScenarioCatalogItem {
  key: string;
  name: string;
  category: 'legitimate' | 'suspicious' | 'mixed';
  description: string;
  active_runs: Array<{
    scenario_run_id: string;
    scenario_key: string;
    scenario_name: string;
    scenario_tag: string;
    accounts_created: number;
    transactions_created: number;
    created_at: string;
    detected_summary: {
      flagged_count: number;
      detected_reason_codes: string[];
      flagged_accounts: Array<{
        account_id: string;
        account_name: string;
        account_type: string;
        risk_score: number;
        risk_category: string;
        reason_codes: string[];
      }>;
      all_accounts: Array<{
        account_id: string;
        account_type: string;
        risk_score: number;
        risk_category: string;
      }>;
    };
  }>;
}

export interface ReportSummary {
  generated_at: string;
  total_accounts: number;
  total_transactions: number;
  total_volume: number;
  flagged_count: number;
  cluster_count: number;
  latest_run: DetectionRun | null;
  flagged_accounts: Array<{
    account_id: string;
    account_name: string;
    bank_code: string;
    account_type: string;
    risk_score: number;
    rule_score: number;
    anomaly_score: number;
    risk_category: string;
    cluster_id: string;
    reasons: string;
    reason_details: ReasonCode[];
  }>;
  clusters: Array<{
    cluster_id: string;
    cluster_name: string;
    cluster_type: string;
    risk_level: string;
    avg_risk_score: number;
    account_count: number;
    transaction_count: number;
    total_volume: number;
    banks_involved: string;
    summary: string;
  }>;
}
