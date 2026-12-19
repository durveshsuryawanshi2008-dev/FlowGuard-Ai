"""Reproducible importer for the published IBM AMLSim synthetic research dataset.

Source: IBM-Labs/AMLSim (`sample/20K_fanin200cycle200.tgz`)
URL:    https://github.com/IBM-Labs/AMLSim/blob/master/sample/20K_fanin200cycle200.tgz
Licence: Apache License 2.0 (verified directly from IBM-Labs/AMLSim LICENSE file)

NOTE: The raw AMLSim CSV (`transactions.csv`) contains columns:
  sourceNodeId, targetNodeId, value, time
It does NOT include bank codes or wall-clock timestamps. We deterministically map:
  - account_id: `IBM-<nodeid>` (preserves original IBM node ID)
  - transaction_id: `IBM-TXN-<row_index>` (deterministic ID from source row index)
  - bank_code: deterministic assignment across the 5 fictional INR demo banks so
    cross-bank graph analysis can operate cleanly (documented in import metadata)
  - timestamp: step `time` (1..149) mapped linearly across the last 28 days in UTC
  - ground_truth_labels: strictly preserves original `isFraud` column (`0`/`1`),
    segregated from the detection engine inputs.
"""

import json
import os
import sqlite3
import uuid
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Set, Tuple

import pandas as pd

from .time_utils import now_utc_iso

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DEFAULT_AMLSIM_DIR = os.path.join(REPO_ROOT, "sample_data", "ibm_amlsim", "20K_fanin200cycle200")

DATASET_NAME = "IBM AMLSim (20K_fanin200cycle200)"
DATASET_SOURCE_URL = "https://github.com/IBM-Labs/AMLSim/blob/master/sample/20K_fanin200cycle200.tgz"
DATASET_LICENCE = "Apache-2.0"

DEMO_BANK_CODES = ["DNBL", "WPBL", "UCBL", "MCBL", "HDBL"]
BANK_META = {
    "DNBL": ("Demo National Bank", "IN", "#38bdf8"),
    "WPBL": ("Western Payments Bank", "IN", "#22d3ee"),
    "UCBL": ("Unity Commercial Bank", "IN", "#60a5fa"),
    "MCBL": ("Metro Cooperative Bank", "IN", "#34d399"),
    "HDBL": ("Horizon Digital Bank", "IN", "#818cf8"),
}


def ensure_demo_banks(conn: sqlite3.Connection) -> None:
    now_iso = now_utc_iso()
    for code in DEMO_BANK_CODES:
        name, country, color = BANK_META[code]
        conn.execute(
            """
            INSERT OR IGNORE INTO banks (bank_code, bank_name, country, color, is_demo, created_at)
            VALUES (?, ?, ?, ?, 1, ?)
            """,
            (code, name, country, color, now_iso),
        )


def import_ibm_amlsim_sample(
    conn: sqlite3.Connection,
    data_dir: str = DEFAULT_AMLSIM_DIR,
    max_transactions: int = 800,
    target_fraud_accounts: int = 35,
    scale_to_inr: float = 85.0,
) -> Dict[str, Any]:
    """Import a balanced, manageable, reproducible subgraph sample of IBM AMLSim.

    Returns an audit summary including original row counts, imported counts,
    rejected counts, duplicate skips, and rejection reasons.
    """
    nodes_path = os.path.join(data_dir, "nodes.csv")
    tx_path = os.path.join(data_dir, "transactions.csv")
    if not (os.path.exists(nodes_path) and os.path.exists(tx_path)):
        raise FileNotFoundError(
            f"IBM AMLSim CSV files not found at {data_dir}. Download 20K_fanin200cycle200.tgz first."
        )

    nodes_df = pd.read_csv(nodes_path)
    tx_df = pd.read_csv(tx_path)

    original_node_count = int(len(nodes_df))
    original_tx_count = int(len(tx_df))
    rejection_reasons: Dict[str, int] = defaultdict(int)

    # Validate node columns
    req_nodes = {"nodeid", "isFraud", "init_balance"}
    if not req_nodes.issubset(set(nodes_df.columns)):
        raise ValueError(f"nodes.csv missing required columns: {sorted(req_nodes - set(nodes_df.columns))}")

    req_tx = {"sourceNodeId", "targetNodeId", "value", "time"}
    if not req_tx.issubset(set(tx_df.columns)):
        raise ValueError(f"transactions.csv missing required columns: {sorted(req_tx - set(tx_df.columns))}")

    # Clean nodes
    nodes_df["nodeid"] = pd.to_numeric(nodes_df["nodeid"], errors="coerce")
    nodes_df["isFraud"] = pd.to_numeric(nodes_df["isFraud"], errors="coerce").fillna(0).astype(int)
    nodes_df["init_balance"] = pd.to_numeric(nodes_df["init_balance"], errors="coerce").fillna(0.0)
    nodes_df = nodes_df.dropna(subset=["nodeid"])
    nodes_df["nodeid"] = nodes_df["nodeid"].astype(int)
    node_map = {
        int(r.nodeid): (int(r.isFraud), float(r.init_balance))
        for r in nodes_df.itertuples(index=False)
    }

    # Build a deterministic CLOSED induced subgraph centered on real fraud clusters (cycles/fan-ins)
    # so imported accounts don't become dangling 1-edge leaves missing their true laundering edges.
    tx_df = tx_df.reset_index().rename(columns={"index": "orig_idx"})
    tx_df["sourceNodeId"] = pd.to_numeric(tx_df["sourceNodeId"], errors="coerce")
    tx_df["targetNodeId"] = pd.to_numeric(tx_df["targetNodeId"], errors="coerce")
    tx_df["value"] = pd.to_numeric(tx_df["value"], errors="coerce")
    tx_df["time"] = pd.to_numeric(tx_df["time"], errors="coerce")

    fraud_ids_set = {nid for nid, (isf, _) in node_map.items() if isf == 1}
    tx_valid_preview = tx_df.dropna(subset=["sourceNodeId", "targetNodeId", "value", "time"])

    # 1. Pick connected fraud nodes forming dense fraud-to-fraud laundering motifs
    tx_fraud_edges = tx_valid_preview[
        tx_valid_preview["sourceNodeId"].isin(fraud_ids_set)
        & tx_valid_preview["targetNodeId"].isin(fraud_ids_set)
    ]
    chosen_fraud: Set[int] = set()
    for row in tx_fraud_edges.itertuples(index=False):
        if len(chosen_fraud) >= target_fraud_accounts:
            break
        chosen_fraud.add(int(row.sourceNodeId))
        chosen_fraud.add(int(row.targetNodeId))

    # 2. Pick a compact set of non-fraud background nodes with active normal edges
    normal_edges = tx_valid_preview[
        (~tx_valid_preview["sourceNodeId"].isin(fraud_ids_set))
        & (~tx_valid_preview["targetNodeId"].isin(fraud_ids_set))
    ]
    chosen_normal: Set[int] = set()
    target_normal = max(60, min(140, target_fraud_accounts * 3))
    for row in normal_edges.itertuples(index=False):
        if len(chosen_normal) >= target_normal:
            break
        chosen_normal.add(int(row.sourceNodeId))
        chosen_normal.add(int(row.targetNodeId))

    selected_nodes = chosen_fraud | chosen_normal
    # 3. Extract the closed induced subgraph (ALL transactions between selected_nodes)
    sample_df = tx_df[
        tx_df["sourceNodeId"].isin(selected_nodes) & tx_df["targetNodeId"].isin(selected_nodes)
    ].head(max_transactions)

    # Strict validation & transparent rejection tracking
    valid_rows: List[Dict[str, Any]] = []
    rejected_count = 0
    accounts_needed: Set[int] = set()

    max_step = max(1, int(sample_df["time"].dropna().max() or 149))
    min_step = int(sample_df["time"].dropna().min() or 1)
    step_span = max(1, max_step - min_step)
    now = datetime.now(timezone.utc).replace(microsecond=0)
    base_time = now - timedelta(days=27)

    for row in sample_df.itertuples(index=False):
        if pd.isna(row.sourceNodeId) or pd.isna(row.targetNodeId) or pd.isna(row.value) or pd.isna(row.time):
            rejected_count += 1
            rejection_reasons["missing_required_value"] += 1
            continue
        src = int(row.sourceNodeId)
        dst = int(row.targetNodeId)
        val = float(row.value)
        step = int(row.time)
        if src == dst:
            rejected_count += 1
            rejection_reasons["self_transfer"] += 1
            continue
        if val <= 0:
            rejected_count += 1
            rejection_reasons["non_positive_amount"] += 1
            continue
        if src not in node_map or dst not in node_map:
            rejected_count += 1
            rejection_reasons["unknown_account_node"] += 1
            continue

        # Map step (1..149) linearly across last 27 days (UTC ISO)
        progress = (step - min_step) / float(step_span)
        ts = base_time + timedelta(seconds=int(progress * 27 * 86400) + (int(row.orig_idx) % 3600))
        src_fraud = node_map[src][0]
        dst_fraud = node_map[dst][0]
        tx_id = f"IBM-TXN-{int(row.orig_idx):06d}"

        valid_rows.append({
            "transaction_id": tx_id,
            "sender_account": f"IBM-{src}",
            "receiver_account": f"IBM-{dst}",
            "sender_bank": DEMO_BANK_CODES[src % len(DEMO_BANK_CODES)],
            "receiver_bank": DEMO_BANK_CODES[dst % len(DEMO_BANK_CODES)],
            "amount": round(val * scale_to_inr, 2),
            "timestamp": ts.replace(tzinfo=None).isoformat(),
            "source_label": "isFraud=1" if (src_fraud == 1 and dst_fraud == 1) else "isFraud=0",
        })
        accounts_needed.add(src)
        accounts_needed.add(dst)

    ensure_demo_banks(conn)

    # Insert accounts preserving original IBM IDs and init_balance (scaled to INR)
    now_iso = now.replace(tzinfo=None).isoformat()
    accounts_imported = 0
    for nid in sorted(accounts_needed):
        is_fraud, init_bal = node_map[nid]
        aid = f"IBM-{nid}"
        bcode = DEMO_BANK_CODES[nid % len(DEMO_BANK_CODES)]
        opened = (now - timedelta(days=180 + (nid % 600))).replace(tzinfo=None).isoformat()
        cur = conn.execute(
            """
            INSERT OR IGNORE INTO accounts (
                account_id, account_name, bank_code, account_type, kyc_verified,
                opened_date, country, opening_balance, currency, dataset_source
            ) VALUES (?, ?, ?, 'individual', 1, ?, 'IN', ?, 'INR', 'ibm_amlsim')
            """,
            (aid, f"AMLSim Entity #{nid}", bcode, opened, round(max(1000.0, init_bal * scale_to_inr * 15), 2)),
        )
        if cur.rowcount == 1:
            accounts_imported += 1

        # Segregated ground-truth label preserving original IBM `isFraud`
        conn.execute(
            """
            INSERT OR REPLACE INTO ground_truth_labels (account_id, is_suspicious, pattern_type, pattern_group, dataset_source)
            VALUES (?, ?, ?, ?, 'ibm_amlsim')
            """,
            (
                aid,
                is_fraud,
                "ibm_amlsim_fraud" if is_fraud == 1 else "ibm_amlsim_normal",
                "IBM-AMLSIM-SAMPLE",
            ),
        )

    # Insert transactions with duplicate detection
    tx_inserted = 0
    duplicates = 0
    for item in valid_rows:
        cur = conn.execute(
            """
            INSERT OR IGNORE INTO transactions (
                transaction_id, sender_account, receiver_account, sender_bank, receiver_bank,
                amount, currency, timestamp, status, channel, tx_type, memo, dataset_source, source_label
            ) VALUES (?, ?, ?, ?, ?, ?, 'INR', ?, 'completed', 'NEFT', 'transfer', ?, 'ibm_amlsim', ?)
            """,
            (
                item["transaction_id"],
                item["sender_account"],
                item["receiver_account"],
                item["sender_bank"],
                item["receiver_bank"],
                item["amount"],
                item["timestamp"],
                "IBM AMLSim imported transaction",
                item["source_label"],
            ),
        )
        if cur.rowcount == 1:
            tx_inserted += 1
        else:
            duplicates += 1

    import_id = f"IMP-{uuid.uuid4().hex[:8].upper()}"
    notes = (
        f"Imported connected subgraph sample ({len(accounts_needed)} accounts, {tx_inserted} txns) "
        f"from full {original_node_count:,}-node / {original_tx_count:,}-txn IBM AMLSim dataset. "
        f"Amounts scaled x{scale_to_inr:.0f} to INR; synthetic bank codes mapped deterministically across 5 INR demo banks; "
        f"original `isFraud` labels stored strictly in segregated `ground_truth_labels`."
    )
    conn.execute(
        """
        INSERT INTO dataset_imports (
            import_id, dataset_name, source_url, licence, dataset_source, imported_at,
            original_row_count, imported_row_count, rejected_row_count, duplicate_count,
            accounts_imported, rejection_reasons, notes
        ) VALUES (?, ?, ?, ?, 'ibm_amlsim', ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            import_id,
            DATASET_NAME,
            DATASET_SOURCE_URL,
            DATASET_LICENCE,
            now_utc_iso(),
            original_tx_count,
            tx_inserted,
            rejected_count,
            duplicates,
            accounts_imported,
            json.dumps(dict(rejection_reasons)),
            notes,
        ),
    )

    return {
        "import_id": import_id,
        "dataset_name": DATASET_NAME,
        "source_url": DATASET_SOURCE_URL,
        "licence": DATASET_LICENCE,
        "original_row_count": original_tx_count,
        "original_node_count": original_node_count,
        "sample_rows_examined": int(len(sample_df)),
        "imported_row_count": tx_inserted,
        "rejected_row_count": rejected_count,
        "duplicate_count": duplicates,
        "accounts_imported": accounts_imported,
        "rejection_reasons": dict(rejection_reasons),
        "notes": notes,
    }


if __name__ == "__main__":
    from .database import db_session, init_db
    from .detector import run_detection

    init_db()
    with db_session() as conn:
        summary = import_ibm_amlsim_sample(conn)
        print(json.dumps(summary, indent=2))
        det = run_detection(conn)
        print("Detection:", json.dumps(det, indent=2))
