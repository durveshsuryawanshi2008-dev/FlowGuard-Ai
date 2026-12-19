"""SQLite database setup, non-destructive migrations, and helper utilities for FlowGuard AI."""

import os
import sqlite3
from contextlib import contextmanager
from typing import Iterator, List

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(BASE_DIR, "data")
DB_PATH = os.environ.get("FLOWGUARD_DB_PATH", os.path.join(DATA_DIR, "flowguard.db"))


def ensure_data_dir() -> None:
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)


def get_connection() -> sqlite3.Connection:
    ensure_data_dir()
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA journal_mode = WAL;")
    return conn


@contextmanager
def db_session() -> Iterator[sqlite3.Connection]:
    conn = get_connection()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS banks (
    bank_code TEXT PRIMARY KEY,
    bank_name TEXT NOT NULL,
    country TEXT NOT NULL DEFAULT 'IN',
    color TEXT NOT NULL DEFAULT '#38bdf8',
    is_demo INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS accounts (
    account_id TEXT PRIMARY KEY,
    account_name TEXT NOT NULL,
    bank_code TEXT NOT NULL,
    account_type TEXT NOT NULL DEFAULT 'individual',  -- individual | salary | business | merchant | corporate
    kyc_verified INTEGER NOT NULL DEFAULT 1,
    opened_date TEXT NOT NULL,
    country TEXT NOT NULL DEFAULT 'IN',
    opening_balance REAL NOT NULL DEFAULT 0.0,
    currency TEXT NOT NULL DEFAULT 'INR',
    dataset_source TEXT NOT NULL DEFAULT 'demo_generated',  -- demo_generated | ibm_amlsim | scenario_lab | csv_upload
    scenario_tag TEXT,
    investigation_status TEXT NOT NULL DEFAULT 'none',      -- none | open | under_review | escalated | resolved | dismissed
    risk_score REAL NOT NULL DEFAULT 0.0,
    rule_score REAL NOT NULL DEFAULT 0.0,
    anomaly_score REAL NOT NULL DEFAULT 0.0,
    risk_category TEXT NOT NULL DEFAULT 'Low Risk',
    reason_codes TEXT NOT NULL DEFAULT '[]',
    cluster_id TEXT,
    is_flagged INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY (bank_code) REFERENCES banks(bank_code)
);

CREATE TABLE IF NOT EXISTS transactions (
    transaction_id TEXT PRIMARY KEY,
    sender_account TEXT NOT NULL,
    receiver_account TEXT NOT NULL,
    sender_bank TEXT NOT NULL,
    receiver_bank TEXT NOT NULL,
    amount REAL NOT NULL CHECK(amount > 0),
    currency TEXT NOT NULL DEFAULT 'INR',
    timestamp TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'completed',         -- completed | flagged | pending | blocked
    channel TEXT NOT NULL DEFAULT 'UPI',              -- UPI | IMPS | NEFT | RTGS | WIRE | ACH | CARD | P2P | INSTANT
    tx_type TEXT NOT NULL DEFAULT 'transfer',         -- salary | merchant_payment | business_payout | transfer | layering | collection | circular
    memo TEXT NOT NULL DEFAULT '',
    dataset_source TEXT NOT NULL DEFAULT 'demo_generated',
    scenario_tag TEXT,
    source_label TEXT,
    FOREIGN KEY (sender_account) REFERENCES accounts(account_id),
    FOREIGN KEY (receiver_account) REFERENCES accounts(account_id),
    FOREIGN KEY (sender_bank) REFERENCES banks(bank_code),
    FOREIGN KEY (receiver_bank) REFERENCES banks(bank_code)
);

-- Strictly segregated ground-truth table for model evaluation only (never read by detector features)
CREATE TABLE IF NOT EXISTS ground_truth_labels (
    account_id TEXT PRIMARY KEY,
    is_suspicious INTEGER NOT NULL DEFAULT 0,
    pattern_type TEXT NOT NULL DEFAULT 'normal',
    pattern_group TEXT,
    dataset_source TEXT NOT NULL DEFAULT 'demo_generated',
    FOREIGN KEY (account_id) REFERENCES accounts(account_id)
);

CREATE TABLE IF NOT EXISTS clusters (
    cluster_id TEXT PRIMARY KEY,
    cluster_name TEXT NOT NULL,
    cluster_type TEXT NOT NULL,
    risk_level TEXT NOT NULL,
    avg_risk_score REAL NOT NULL DEFAULT 0.0,
    account_count INTEGER NOT NULL DEFAULT 0,
    transaction_count INTEGER NOT NULL DEFAULT 0,
    total_volume REAL NOT NULL DEFAULT 0.0,
    banks_involved TEXT NOT NULL DEFAULT '[]',
    member_accounts TEXT NOT NULL DEFAULT '[]',
    summary TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS alerts (
    alert_id TEXT PRIMARY KEY,
    account_id TEXT NOT NULL,
    cluster_id TEXT,
    risk_score REAL NOT NULL,
    risk_category TEXT NOT NULL,
    primary_reason TEXT NOT NULL,
    reason_codes TEXT NOT NULL DEFAULT '[]',
    status TEXT NOT NULL DEFAULT 'open',              -- open | reviewing | dismissed | escalated
    created_at TEXT NOT NULL,
    FOREIGN KEY (account_id) REFERENCES accounts(account_id)
);

CREATE TABLE IF NOT EXISTS detection_runs (
    run_id TEXT PRIMARY KEY,
    executed_at TEXT NOT NULL,
    accounts_analyzed INTEGER NOT NULL,
    transactions_analyzed INTEGER NOT NULL,
    flagged_accounts INTEGER NOT NULL,
    high_risk_count INTEGER NOT NULL,
    medium_risk_count INTEGER NOT NULL,
    low_risk_count INTEGER NOT NULL,
    clusters_detected INTEGER NOT NULL,
    isolation_forest_enabled INTEGER NOT NULL DEFAULT 1,
    has_ground_truth INTEGER NOT NULL DEFAULT 0,
    precision_score REAL,
    recall_score REAL,
    f1_score REAL,
    false_positives INTEGER,
    true_positives INTEGER,
    true_negatives INTEGER,
    false_negatives INTEGER,
    duration_ms REAL NOT NULL DEFAULT 0.0,
    notes TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS dataset_imports (
    import_id TEXT PRIMARY KEY,
    dataset_name TEXT NOT NULL,
    source_url TEXT NOT NULL,
    licence TEXT NOT NULL,
    dataset_source TEXT NOT NULL,
    imported_at TEXT NOT NULL,
    original_row_count INTEGER NOT NULL DEFAULT 0,
    imported_row_count INTEGER NOT NULL DEFAULT 0,
    rejected_row_count INTEGER NOT NULL DEFAULT 0,
    duplicate_count INTEGER NOT NULL DEFAULT 0,
    accounts_imported INTEGER NOT NULL DEFAULT 0,
    rejection_reasons TEXT NOT NULL DEFAULT '{}',
    notes TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS investigation_cases (
    case_id TEXT PRIMARY KEY,
    account_id TEXT NOT NULL,
    related_transactions TEXT NOT NULL DEFAULT '[]',
    assigned_investigator TEXT NOT NULL DEFAULT 'Unassigned',
    notes TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'open',              -- open | under_review | escalated | resolved | dismissed
    amount_under_review REAL NOT NULL DEFAULT 0.0,
    amount_traced REAL NOT NULL DEFAULT 0.0,
    simulated_amount_frozen REAL NOT NULL DEFAULT 0.0,
    simulated_amount_recovered REAL NOT NULL DEFAULT 0.0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY (account_id) REFERENCES accounts(account_id)
);

CREATE TABLE IF NOT EXISTS scenario_runs (
    scenario_run_id TEXT PRIMARY KEY,
    scenario_key TEXT NOT NULL,
    scenario_name TEXT NOT NULL,
    scenario_tag TEXT NOT NULL UNIQUE,
    description TEXT NOT NULL DEFAULT '',
    accounts_created INTEGER NOT NULL DEFAULT 0,
    transactions_created INTEGER NOT NULL DEFAULT 0,
    detected_summary TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS investigation_notes (
    note_id TEXT PRIMARY KEY,
    case_id TEXT NOT NULL,
    author TEXT NOT NULL DEFAULT 'Investigator Demo-1',
    note_text TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (case_id) REFERENCES investigation_cases(case_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS case_activity_log (
    activity_id TEXT PRIMARY KEY,
    case_id TEXT NOT NULL,
    actor TEXT NOT NULL DEFAULT 'Investigator Demo-1',
    action TEXT NOT NULL,
    details TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    FOREIGN KEY (case_id) REFERENCES investigation_cases(case_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS model_runs (
    model_id TEXT PRIMARY KEY,
    model_version TEXT NOT NULL,
    model_type TEXT NOT NULL,
    dataset_source TEXT NOT NULL,
    trained_at TEXT NOT NULL,
    train_count INTEGER NOT NULL DEFAULT 0,
    val_count INTEGER NOT NULL DEFAULT 0,
    test_count INTEGER NOT NULL DEFAULT 0,
    positive_label_def TEXT NOT NULL DEFAULT '',
    split_strategy TEXT NOT NULL DEFAULT '',
    features_used TEXT NOT NULL DEFAULT '[]',
    precision_score REAL,
    recall_score REAL,
    f1_score REAL,
    false_positive_rate REAL,
    roc_auc REAL,
    pr_auc REAL,
    confusion_matrix TEXT NOT NULL DEFAULT '{}',
    feature_importance TEXT NOT NULL DEFAULT '[]',
    comparison_json TEXT NOT NULL DEFAULT '{}',
    model_path TEXT,
    notes TEXT NOT NULL DEFAULT ''
);

CREATE INDEX IF NOT EXISTS idx_tx_sender ON transactions(sender_account);
CREATE INDEX IF NOT EXISTS idx_tx_receiver ON transactions(receiver_account);
CREATE INDEX IF NOT EXISTS idx_tx_timestamp ON transactions(timestamp);
CREATE INDEX IF NOT EXISTS idx_tx_status ON transactions(status);
CREATE INDEX IF NOT EXISTS idx_tx_banks ON transactions(sender_bank, receiver_bank);
CREATE INDEX IF NOT EXISTS idx_tx_source ON transactions(dataset_source);
CREATE INDEX IF NOT EXISTS idx_tx_scenario ON transactions(scenario_tag);
CREATE INDEX IF NOT EXISTS idx_accounts_risk ON accounts(risk_category, risk_score DESC);
CREATE INDEX IF NOT EXISTS idx_accounts_bank ON accounts(bank_code);
CREATE INDEX IF NOT EXISTS idx_accounts_source ON accounts(dataset_source);
CREATE INDEX IF NOT EXISTS idx_accounts_scenario ON accounts(scenario_tag);
CREATE INDEX IF NOT EXISTS idx_cases_status ON investigation_cases(status);
CREATE INDEX IF NOT EXISTS idx_cases_account ON investigation_cases(account_id);
CREATE INDEX IF NOT EXISTS idx_alerts_risk ON alerts(risk_score DESC);
"""


def _existing_columns(conn: sqlite3.Connection, table: str) -> List[str]:
    return [row["name"] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()]


def _ensure_column(conn: sqlite3.Connection, table: str, column: str, definition: str) -> None:
    if column not in _existing_columns(conn, table):
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition};")


def migrate_schema(conn: sqlite3.Connection) -> None:
    """Safely add new columns to pre-existing SQLite databases without losing data."""
    _ensure_column(conn, "banks", "is_demo", "INTEGER NOT NULL DEFAULT 1")

    _ensure_column(conn, "accounts", "opening_balance", "REAL NOT NULL DEFAULT 0.0")
    _ensure_column(conn, "accounts", "currency", "TEXT NOT NULL DEFAULT 'INR'")
    _ensure_column(conn, "accounts", "dataset_source", "TEXT NOT NULL DEFAULT 'demo_generated'")
    _ensure_column(conn, "accounts", "scenario_tag", "TEXT")
    _ensure_column(conn, "accounts", "investigation_status", "TEXT NOT NULL DEFAULT 'none'")

    _ensure_column(conn, "transactions", "tx_type", "TEXT NOT NULL DEFAULT 'transfer'")
    _ensure_column(conn, "transactions", "dataset_source", "TEXT NOT NULL DEFAULT 'demo_generated'")
    _ensure_column(conn, "transactions", "scenario_tag", "TEXT")
    _ensure_column(conn, "transactions", "source_label", "TEXT")

    _ensure_column(conn, "ground_truth_labels", "dataset_source", "TEXT NOT NULL DEFAULT 'demo_generated'")
    _ensure_column(conn, "alerts", "evidence_tx_ids", "TEXT NOT NULL DEFAULT '[]'")
    _ensure_column(conn, "alerts", "engine_version", "TEXT NOT NULL DEFAULT 'v2.1.0'")
    _ensure_column(conn, "detection_runs", "engine_version", "TEXT NOT NULL DEFAULT 'v4.1.0'")
    _ensure_column(conn, "detection_runs", "false_positive_rate", "REAL")
    _ensure_column(conn, "detection_runs", "medium_threshold", "REAL DEFAULT 38.0")
    _ensure_column(conn, "detection_runs", "high_threshold", "REAL DEFAULT 68.0")
    _ensure_column(conn, "detection_runs", "evaluation_unit", "TEXT NOT NULL DEFAULT 'accounts'")
    _ensure_column(conn, "detection_runs", "dataset_scope", "TEXT NOT NULL DEFAULT 'combined'")
    _ensure_column(conn, "detection_runs", "evaluation_breakdown", "TEXT NOT NULL DEFAULT '{}'")
    _ensure_column(conn, "model_runs", "evaluation_unit", "TEXT NOT NULL DEFAULT 'accounts'")
    _ensure_column(conn, "model_runs", "val_threshold", "REAL DEFAULT 50.0")
    # v5.0 append-only audit trail before/after values
    _ensure_column(conn, "case_activity_log", "previous_value", "TEXT NOT NULL DEFAULT ''")
    _ensure_column(conn, "case_activity_log", "new_value", "TEXT NOT NULL DEFAULT ''")
    _ensure_column(conn, "investigation_cases", "related_alert_id", "TEXT")
    # v3.0 composite identity (BANK_ID::ACCOUNT_ID) & ML scoring columns
    _ensure_column(conn, "accounts", "account_key", "TEXT")
    _ensure_column(conn, "accounts", "ml_score", "REAL NOT NULL DEFAULT 0.0")
    _ensure_column(conn, "transactions", "source_account_key", "TEXT")
    _ensure_column(conn, "transactions", "dest_account_key", "TEXT")
    _ensure_column(conn, "transactions", "amount_paid", "REAL")
    _ensure_column(conn, "transactions", "amount_received", "REAL")
    # Backfill composite keys cleanly where missing
    conn.execute("UPDATE accounts SET account_key = bank_code || '::' || account_id WHERE account_key IS NULL OR account_key = '';")
    conn.execute("UPDATE transactions SET source_account_key = sender_bank || '::' || sender_account WHERE source_account_key IS NULL OR source_account_key = '';")
    conn.execute("UPDATE transactions SET dest_account_key = receiver_bank || '::' || receiver_account WHERE dest_account_key IS NULL OR dest_account_key = '';")
    conn.execute("UPDATE transactions SET amount_paid = amount WHERE amount_paid IS NULL;")
    conn.execute("UPDATE transactions SET amount_received = amount WHERE amount_received IS NULL;")


def init_db() -> None:
    with db_session() as conn:
        conn.executescript(SCHEMA_SQL)
        migrate_schema(conn)


def clear_all_data(conn: sqlite3.Connection) -> None:
    """Delete all rows across operational, case, import, and evaluation tables."""
    conn.execute("PRAGMA foreign_keys = OFF;")
    for table in (
        "case_activity_log",
        "investigation_notes",
        "alerts",
        "clusters",
        "detection_runs",
        "model_runs",
        "investigation_cases",
        "scenario_runs",
        "dataset_imports",
        "ground_truth_labels",
        "transactions",
        "accounts",
        "banks",
    ):
        conn.execute(f"DELETE FROM {table};")
    conn.execute("PRAGMA foreign_keys = ON;")


def clear_demo_data(conn: sqlite3.Connection) -> dict:
    """Delete ONLY demo_generated and scenario_lab records; preserve ibm_amlsim & csv_upload."""
    conn.execute("PRAGMA foreign_keys = OFF;")
    demo_sources = ("demo_generated", "scenario_lab")
    ph = ",".join("?" for _ in demo_sources)

    tx_del = conn.execute(
        f"DELETE FROM transactions WHERE dataset_source IN ({ph})", demo_sources
    ).rowcount
    # Also delete accounts belonging to demo/scenario that no longer have non-demo transactions
    demo_accts = [
        r["account_id"]
        for r in conn.execute(
            f"SELECT account_id FROM accounts WHERE dataset_source IN ({ph})", demo_sources
        ).fetchall()
    ]
    acct_del = 0
    if demo_accts:
        aph = ",".join("?" for _ in demo_accts)
        case_ids = [
            r["case_id"]
            for r in conn.execute(
                f"SELECT case_id FROM investigation_cases WHERE account_id IN ({aph})", tuple(demo_accts)
            ).fetchall()
        ]
        if case_ids:
            cph = ",".join("?" for _ in case_ids)
            conn.execute(f"DELETE FROM investigation_notes WHERE case_id IN ({cph})", tuple(case_ids))
            conn.execute(f"DELETE FROM case_activity_log WHERE case_id IN ({cph})", tuple(case_ids))
        conn.execute(f"DELETE FROM investigation_cases WHERE account_id IN ({aph})", tuple(demo_accts))
        conn.execute(f"DELETE FROM alerts WHERE account_id IN ({aph})", tuple(demo_accts))
        conn.execute(f"DELETE FROM ground_truth_labels WHERE account_id IN ({aph})", tuple(demo_accts))
        acct_del = conn.execute(
            f"DELETE FROM accounts WHERE account_id IN ({aph})", tuple(demo_accts)
        ).rowcount
    conn.execute("DELETE FROM scenario_runs;")
    conn.execute("PRAGMA foreign_keys = ON;")
    return {"transactions_deleted": tx_del, "accounts_deleted": acct_del}


def delete_scenario_records(conn: sqlite3.Connection, scenario_tag: str) -> dict:
    """Remove ONLY records belonging to a specific Scenario Lab tag."""
    conn.execute("PRAGMA foreign_keys = OFF;")
    tx_del = conn.execute(
        "DELETE FROM transactions WHERE scenario_tag = ?", (scenario_tag,)
    ).rowcount
    sc_accts = [
        r["account_id"]
        for r in conn.execute(
            "SELECT account_id FROM accounts WHERE scenario_tag = ?", (scenario_tag,)
        ).fetchall()
    ]
    acct_del = 0
    if sc_accts:
        aph = ",".join("?" for _ in sc_accts)
        conn.execute(f"DELETE FROM investigation_cases WHERE account_id IN ({aph})", tuple(sc_accts))
        conn.execute(f"DELETE FROM alerts WHERE account_id IN ({aph})", tuple(sc_accts))
        conn.execute(f"DELETE FROM ground_truth_labels WHERE account_id IN ({aph})", tuple(sc_accts))
        acct_del = conn.execute(
            f"DELETE FROM accounts WHERE account_id IN ({aph})", tuple(sc_accts)
        ).rowcount
    conn.execute("DELETE FROM scenario_runs WHERE scenario_tag = ?", (scenario_tag,))
    conn.execute("PRAGMA foreign_keys = ON;")
    return {"transactions_deleted": tx_del, "accounts_deleted": acct_del}
