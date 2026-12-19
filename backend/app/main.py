"""FastAPI server for FlowGuard AI — Cross-Bank Mule Network Detection (FIN06)."""

import io
import json
import os
import sqlite3
import uuid
from collections import defaultdict
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Set

import pandas as pd
from fastapi import FastAPI, File, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response

from .database import clear_all_data, clear_demo_data, db_session, init_db
from .detector import ENGINE_VERSION, run_detection
from .generator import FICTIONAL_BANKS, export_sample_csv, generate_synthetic_dataset
from .generator_v4 import generate_v4_dataset
from .importer import DEFAULT_AMLSIM_DIR, ensure_demo_banks, import_ibm_amlsim_sample
from .intelligence import (
    analyze_delayed_transfers_for_account,
    analyze_new_counterparties,
    compute_historical_baselines,
    detect_coordinated_networks,
)
from .ml_pipeline import ML_FEATURES, train_and_evaluate_model
from .reports import build_case_evidence_csv, build_case_pdf_report, build_csv_report, build_pdf_report, gather_report_data
from .risk_config import DEFAULT_THRESHOLDS, DISCLAIMER_TEXT, FEATURE_WEIGHTS, OWNERSHIP_DISTINCTION_NOTICE, RULE_FORMULAS, SCORE_BLEND
from .v5_intelligence import (
    compute_account_insights,
    compute_alert_priority_queue,
    compute_behaviour_comparison,
    compute_corridor_intelligence,
    compute_drift_and_data_quality,
    compute_threshold_simulation,
)
from .scenarios import execute_scenario, list_scenarios_with_status, reset_scenario
from .schemas import (
    AlertStatusUpdate,
    CaseCreateRequest,
    CaseNoteRequest,
    CaseUpdateRequest,
    DetectRequest,
    GenerateDataRequest,
    HealthResponse,
    ImportIbmRequest,
    ScenarioRunRequest,
)
from .time_utils import IST, now_utc_iso, parse_to_ist, previous_comparable_period, resolve_date_range, to_utc_iso_bound

APP_VERSION = "5.0.0"
REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SAMPLE_CSV_PATH = os.path.join(REPO_ROOT, "sample_data", "sample_transactions.csv")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Initialize SQLite schema, migrate non-destructively, and seed INR demo + IBM AMLSim sample if empty."""
    init_db()
    with db_session() as conn:
        tx_count = int(conn.execute("SELECT COUNT(*) FROM transactions").fetchone()[0])
        if tx_count == 0:
            generate_synthetic_dataset(conn, num_accounts=200, num_transactions=5000, seed=2026, preserve_imported=False)
            if os.path.exists(os.path.join(DEFAULT_AMLSIM_DIR, "transactions.csv")):
                try:
                    import_ibm_amlsim_sample(conn, max_transactions=600, target_fraud_accounts=28)
                except Exception:
                    pass
            run_detection(conn, use_isolation_forest=True)
            export_sample_csv(conn, SAMPLE_CSV_PATH)
    yield


app = FastAPI(
    title="FlowGuard AI API",
    description="Cross-Bank Mule Network Detection & Account 360 Intelligence Platform (FIN06 Educational Simulation)",
    version=APP_VERSION,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ],
    allow_origin_regex=r"http://(localhost|127\.0\.0\.1):\d+",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _table_counts(conn: sqlite3.Connection) -> Dict[str, int]:
    counts: Dict[str, int] = {}
    for table in (
        "banks",
        "accounts",
        "transactions",
        "clusters",
        "alerts",
        "detection_runs",
        "ground_truth_labels",
        "dataset_imports",
        "investigation_cases",
        "scenario_runs",
    ):
        counts[table] = int(conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])
    return counts


def _parse_json_list(val: Optional[str]) -> List[Any]:
    if not val:
        return []
    try:
        parsed = json.loads(val)
        return parsed if isinstance(parsed, list) else []
    except Exception:
        return []


def _parse_json_dict(val: Optional[str]) -> Dict[str, Any]:
    if not val:
        return {}
    try:
        parsed = json.loads(val)
        return parsed if isinstance(parsed, dict) else {}
    except Exception:
        return {}


def _build_tx_time_clauses(
    date_filter: Optional[str],
    start_date: Optional[str],
    end_date: Optional[str],
    alias: str = "t",
) -> tuple:
    s_ist, e_ist, resolved = resolve_date_range(date_filter, start_date, end_date)
    clauses: List[str] = []
    params: List[Any] = []
    if s_ist is not None:
        clauses.append(f"{alias}.timestamp >= ?")
        params.append(to_utc_iso_bound(s_ist))
    if e_ist is not None:
        clauses.append(f"{alias}.timestamp <= ?")
        params.append(to_utc_iso_bound(e_ist))
    return clauses, params, resolved, s_ist, e_ist


def _data_source_summary(conn: sqlite3.Connection) -> List[Dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT dataset_source,
               COUNT(*) AS tx_count,
               ROUND(COALESCE(SUM(amount), 0), 2) AS total_volume
        FROM transactions
        GROUP BY dataset_source
        ORDER BY tx_count DESC
        """
    ).fetchall()
    acct_map = {
        r["dataset_source"]: int(r["cnt"])
        for r in conn.execute("SELECT dataset_source, COUNT(*) AS cnt FROM accounts GROUP BY dataset_source").fetchall()
    }
    labels = {
        "ibm_amlsim": "IBM AMLSim Research Dataset",
        "demo_generated": "FlowGuard Generated Demo Data",
        "scenario_lab": "Scenario Lab Records",
        "csv_upload": "Imported CSV",
    }
    return [
        {
            "source": r["dataset_source"],
            "label": labels.get(r["dataset_source"], r["dataset_source"]),
            "tx_count": int(r["tx_count"]),
            "account_count": acct_map.get(r["dataset_source"], 0),
            "total_volume": float(r["total_volume"]),
        }
        for r in rows
    ]


def _calculate_account_financials(conn: sqlite3.Connection, account_id: str, opening_balance: float) -> Dict[str, Any]:
    in_row = conn.execute(
        "SELECT COUNT(*) AS cnt, COALESCE(SUM(amount), 0) AS total FROM transactions WHERE receiver_account = ?",
        (account_id,),
    ).fetchone()
    out_row = conn.execute(
        "SELECT COUNT(*) AS cnt, COALESCE(SUM(amount), 0) AS total FROM transactions WHERE sender_account = ?",
        (account_id,),
    ).fetchone()
    total_in = round(float(in_row["total"] or 0.0), 2)
    total_out = round(float(out_row["total"] or 0.0), 2)
    in_count = int(in_row["cnt"] or 0)
    out_count = int(out_row["cnt"] or 0)
    net_flow = round(total_in - total_out, 2)
    calculated_balance = round(float(opening_balance or 0.0) + total_in - total_out, 2)
    return {
        "opening_balance": round(float(opening_balance or 0.0), 2),
        "total_in": total_in,
        "total_out": total_out,
        "in_count": in_count,
        "out_count": out_count,
        "tx_count": in_count + out_count,
        "net_flow": net_flow,
        "current_balance": calculated_balance,
    }


@app.get("/api/health", response_model=HealthResponse)
def health_check() -> Dict[str, Any]:
    with db_session() as conn:
        counts = _table_counts(conn)
    return {
        "status": "ok",
        "service": "FlowGuard AI API",
        "version": APP_VERSION,
        "database_ready": True,
        "counts": counts,
        "timestamp": now_utc_iso(),
    }


@app.get("/api/dashboard")
def get_dashboard(
    date_filter: Optional[str] = Query(default="all"),
    start_date: Optional[str] = Query(default=None),
    end_date: Optional[str] = Query(default=None),
    dataset_source: Optional[str] = Query(default="all"),
) -> Dict[str, Any]:
    tx_clauses, tx_params, resolved, s_ist, e_ist = _build_tx_time_clauses(date_filter, start_date, end_date, "t")
    if dataset_source and dataset_source != "all":
        tx_clauses.append("t.dataset_source = ?")
        tx_params.append(dataset_source)
    tx_where = f"WHERE {' AND '.join(tx_clauses)}" if tx_clauses else ""

    acct_clauses: List[str] = []
    acct_params: List[Any] = []
    if dataset_source and dataset_source != "all":
        acct_clauses.append("a.dataset_source = ?")
        acct_params.append(dataset_source)
    acct_where = f"WHERE {' AND '.join(acct_clauses)}" if acct_clauses else ""

    with db_session() as conn:
        counts = _table_counts(conn)
        total_accounts = int(conn.execute(f"SELECT COUNT(*) FROM accounts a {acct_where}", acct_params).fetchone()[0])
        tx_agg = conn.execute(
            f"""
            SELECT COUNT(*) AS cnt,
                   COALESCE(SUM(t.amount), 0) AS vol,
                   SUM(CASE WHEN t.sender_bank != t.receiver_bank THEN 1 ELSE 0 END) AS xb,
                   SUM(CASE WHEN t.status = 'flagged' THEN 1 ELSE 0 END) AS flg
            FROM transactions t {tx_where}
            """,
            tx_params,
        ).fetchone()
        total_tx = int(tx_agg["cnt"] or 0)
        total_volume = round(float(tx_agg["vol"] or 0.0), 2)
        cross_bank_tx = int(tx_agg["xb"] or 0)
        flagged_tx = int(tx_agg["flg"] or 0)

        risk_counts = {
            r["risk_category"]: int(r["cnt"])
            for r in conn.execute(
                f"SELECT a.risk_category, COUNT(*) AS cnt FROM accounts a {acct_where} GROUP BY a.risk_category",
                acct_params,
            ).fetchall()
        }
        high_risk = risk_counts.get("High Risk", 0)
        medium_risk = risk_counts.get("Medium Risk", 0)
        low_risk = risk_counts.get("Low Risk", 0)

        merchant_stats = conn.execute(
            f"""
            SELECT COUNT(*) AS total,
                   SUM(CASE WHEN a.is_flagged = 1 THEN 1 ELSE 0 END) AS flagged
            FROM accounts a
            {acct_where + ' AND ' if acct_where else 'WHERE '} a.account_type = 'merchant'
            """,
            acct_params,
        ).fetchone()
        merchant_count = int(merchant_stats["total"] or 0)
        merchant_flagged = int(merchant_stats["flagged"] or 0)

        # Investigation KPIs (strictly explicit simulated outcomes — never fabricated)
        case_agg = conn.execute(
            """
            SELECT
                SUM(CASE WHEN status IN ('open','under_review','escalated') THEN 1 ELSE 0 END) AS open_cases,
                SUM(CASE WHEN status = 'resolved' THEN 1 ELSE 0 END) AS resolved_cases,
                ROUND(COALESCE(SUM(CASE WHEN status IN ('open','under_review','escalated') THEN amount_under_review ELSE 0 END), 0), 2) AS amt_under_inv,
                ROUND(COALESCE(SUM(amount_traced), 0), 2) AS amt_traced,
                ROUND(COALESCE(SUM(simulated_amount_frozen), 0), 2) AS amt_frozen,
                ROUND(COALESCE(SUM(simulated_amount_recovered), 0), 2) AS amt_recovered
            FROM investigation_cases
            """
        ).fetchone()

        # Daily / Weekly trend grouped in IST
        raw_tx = conn.execute(
            f"SELECT t.timestamp, t.amount, t.status, t.sender_bank, t.receiver_bank FROM transactions t {tx_where}",
            tx_params,
        ).fetchall()
        by_day: Dict[str, Dict[str, Any]] = {}
        for r in raw_tx:
            dt_ist = parse_to_ist(r["timestamp"])
            dkey = dt_ist.strftime("%Y-%m-%d") if dt_ist else str(r["timestamp"])[:10]
            bucket = by_day.setdefault(dkey, {"date": dkey, "tx_count": 0, "volume": 0.0, "flagged_count": 0, "cross_bank_count": 0})
            bucket["tx_count"] += 1
            bucket["volume"] = round(bucket["volume"] + float(r["amount"]), 2)
            if r["status"] == "flagged":
                bucket["flagged_count"] += 1
            if r["sender_bank"] != r["receiver_bank"]:
                bucket["cross_bank_count"] += 1
        daily_rows = [by_day[k] for k in sorted(by_day.keys())]

        # Highest-value accounts (by total volume received + sent) & Most active accounts (by tx count)
        top_value_rows = conn.execute(
            f"""
            SELECT a.account_id, a.account_name, a.bank_code, a.account_type, a.risk_score, a.risk_category, a.dataset_source,
                   ROUND(COALESCE((SELECT SUM(t.amount) FROM transactions t WHERE t.receiver_account = a.account_id), 0), 2) AS received,
                   ROUND(COALESCE((SELECT SUM(t.amount) FROM transactions t WHERE t.sender_account = a.account_id), 0), 2) AS sent,
                   ROUND(COALESCE((SELECT SUM(t.amount) FROM transactions t WHERE t.sender_account = a.account_id OR t.receiver_account = a.account_id), 0), 2) AS total_value
            FROM accounts a {acct_where}
            ORDER BY total_value DESC
            LIMIT 6
            """,
            acct_params,
        ).fetchall()

        most_active_rows = conn.execute(
            f"""
            SELECT a.account_id, a.account_name, a.bank_code, a.account_type, a.risk_score, a.risk_category, a.dataset_source,
                   COALESCE((SELECT COUNT(*) FROM transactions t WHERE t.sender_account = a.account_id OR t.receiver_account = a.account_id), 0) AS tx_count
            FROM accounts a {acct_where}
            ORDER BY tx_count DESC
            LIMIT 6
            """,
            acct_params,
        ).fetchall()

        # Bank-wise statistics
        bank_rows = conn.execute(
            """
            SELECT b.bank_code, b.bank_name, b.color, b.country,
                   (SELECT COUNT(*) FROM accounts a WHERE a.bank_code = b.bank_code) AS account_count,
                   (SELECT COUNT(*) FROM accounts a WHERE a.bank_code = b.bank_code AND a.is_flagged = 1) AS flagged_accounts,
                   (SELECT COUNT(*) FROM transactions t WHERE t.sender_bank = b.bank_code OR t.receiver_bank = b.bank_code) AS tx_count,
                   (SELECT ROUND(COALESCE(SUM(t.amount), 0), 2) FROM transactions t WHERE t.sender_bank = b.bank_code) AS outbound_volume,
                   (SELECT ROUND(COALESCE(SUM(t.amount), 0), 2) FROM transactions t WHERE t.receiver_bank = b.bank_code) AS inbound_volume
            FROM banks b
            ORDER BY tx_count DESC
            """
        ).fetchall()

        # Recent alerts
        alert_rows = conn.execute(
            """
            SELECT al.alert_id, al.account_id, a.account_name, a.bank_code, a.dataset_source, al.cluster_id,
                   al.risk_score, al.risk_category, al.primary_reason, al.status, al.created_at
            FROM alerts al
            JOIN accounts a ON a.account_id = al.account_id
            ORDER BY al.risk_score DESC, al.created_at DESC
            LIMIT 8
            """
        ).fetchall()

        recent_cases = conn.execute(
            """
            SELECT c.*, a.account_name, a.bank_code, a.risk_category
            FROM investigation_cases c
            JOIN accounts a ON a.account_id = c.account_id
            ORDER BY c.updated_at DESC
            LIMIT 5
            """
        ).fetchall()

        latest_run = conn.execute("SELECT * FROM detection_runs ORDER BY executed_at DESC LIMIT 1").fetchone()
        data_sources = _data_source_summary(conn)

    return {
        "currency": "INR",
        "timezone": "Asia/Kolkata",
        "date_filter": {
            "preset": resolved,
            "start_ist": s_ist.isoformat() if s_ist else None,
            "end_ist": e_ist.isoformat() if e_ist else None,
        },
        "kpis": {
            "total_accounts": total_accounts,
            "total_transactions": total_tx,
            "suspicious_accounts": high_risk + medium_risk,
            "high_risk_accounts": high_risk,
            "medium_risk_accounts": medium_risk,
            "low_risk_accounts": low_risk,
            "suspicious_clusters": counts["clusters"],
            "total_volume": total_volume,
            "cross_bank_transactions": cross_bank_tx,
            "cross_bank_ratio": round(cross_bank_tx / total_tx, 4) if total_tx else 0.0,
            "flagged_transactions": flagged_tx,
            "merchants_monitored": merchant_count,
            "merchants_flagged": merchant_flagged,
            "open_investigations": int(case_agg["open_cases"] or 0),
            "resolved_investigations": int(case_agg["resolved_cases"] or 0),
            "amount_under_investigation": float(case_agg["amt_under_inv"] or 0.0),
            "amount_traced": float(case_agg["amt_traced"] or 0.0),
            "simulated_amount_frozen": float(case_agg["amt_frozen"] or 0.0),
            "simulated_amount_recovered": float(case_agg["amt_recovered"] or 0.0),
        },
        "risk_distribution": [
            {"name": "Low Risk", "value": low_risk, "color": "#10b981"},
            {"name": "Medium Risk", "value": medium_risk, "color": "#f59e0b"},
            {"name": "High Risk", "value": high_risk, "color": "#f43f5e"},
        ],
        "activity_trend": daily_rows,
        "highest_value_accounts": [dict(r) for r in top_value_rows],
        "most_active_accounts": [dict(r) for r in most_active_rows],
        "bank_stats": [dict(r) for r in bank_rows],
        "recent_alerts": [dict(r) for r in alert_rows],
        "recent_investigations": [
            {**dict(r), "related_transactions": _parse_json_list(r["related_transactions"])}
            for r in recent_cases
        ],
        "data_sources": data_sources,
        "latest_run": dict(latest_run) if latest_run else None,
        "disclaimer": "Simulated educational risk indicators — not proof of criminal activity.",
    }


@app.get("/api/transactions")
def list_transactions(
    search: Optional[str] = Query(default=None),
    bank: Optional[str] = Query(default=None),
    status: Optional[str] = Query(default=None),
    channel: Optional[str] = Query(default=None),
    dataset_source: Optional[str] = Query(default=None),
    cross_bank_only: bool = Query(default=False),
    date_filter: Optional[str] = Query(default="all"),
    start_date: Optional[str] = Query(default=None),
    end_date: Optional[str] = Query(default=None),
    min_amount: Optional[float] = Query(default=None, ge=0),
    max_amount: Optional[float] = Query(default=None, ge=0),
    sort_by: str = Query(default="timestamp"),
    sort_dir: str = Query(default="desc", pattern="^(asc|desc)$"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=5, le=200),
) -> Dict[str, Any]:
    allowed_sort = {
        "transaction_id": "t.transaction_id",
        "sender_account": "t.sender_account",
        "receiver_account": "t.receiver_account",
        "sender_bank": "t.sender_bank",
        "receiver_bank": "t.receiver_bank",
        "amount": "t.amount",
        "timestamp": "t.timestamp",
        "status": "t.status",
        "tx_type": "t.tx_type",
    }
    order_col = allowed_sort.get(sort_by, "t.timestamp")
    order_dir = "ASC" if sort_dir.lower() == "asc" else "DESC"

    clauses, params, _, _, _ = _build_tx_time_clauses(date_filter, start_date, end_date, "t")

    if search and search.strip():
        q = f"%{search.strip()}%"
        clauses.append("(t.transaction_id LIKE ? OR t.sender_account LIKE ? OR t.receiver_account LIKE ? OR t.memo LIKE ?)")
        params.extend([q, q, q, q])
    if bank and bank.strip() and bank.upper() != "ALL":
        clauses.append("(t.sender_bank = ? OR t.receiver_bank = ?)")
        params.extend([bank.upper(), bank.upper()])
    if status and status.strip() and status.lower() != "all":
        clauses.append("t.status = ?")
        params.append(status.lower())
    if channel and channel.strip() and channel.upper() != "ALL":
        clauses.append("t.channel = ?")
        params.append(channel.upper())
    if dataset_source and dataset_source != "all":
        clauses.append("t.dataset_source = ?")
        params.append(dataset_source)
    if cross_bank_only:
        clauses.append("t.sender_bank != t.receiver_bank")
    if min_amount is not None:
        clauses.append("t.amount >= ?")
        params.append(min_amount)
    if max_amount is not None:
        clauses.append("t.amount <= ?")
        params.append(max_amount)

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    offset = (page - 1) * page_size

    with db_session() as conn:
        total = int(conn.execute(f"SELECT COUNT(*) FROM transactions t {where_sql}", params).fetchone()[0])
        rows = conn.execute(
            f"""
            SELECT t.transaction_id, t.sender_account, t.receiver_account,
                   t.sender_bank, t.receiver_bank, t.amount, t.currency,
                   t.timestamp, t.status, t.channel, t.tx_type, t.memo,
                   t.dataset_source, t.scenario_tag, t.source_label,
                   sa.risk_category AS sender_risk,
                   ra.risk_category AS receiver_risk,
                   sa.account_name AS sender_name,
                   ra.account_name AS receiver_name
            FROM transactions t
            LEFT JOIN accounts sa ON sa.account_id = t.sender_account
            LEFT JOIN accounts ra ON ra.account_id = t.receiver_account
            {where_sql}
            ORDER BY {order_col} {order_dir}
            LIMIT ? OFFSET ?
            """,
            params + [page_size, offset],
        ).fetchall()
        banks = [r["bank_code"] for r in conn.execute("SELECT bank_code FROM banks ORDER BY bank_code").fetchall()]

    return {
        "items": [dict(r) for r in rows],
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": max(1, (total + page_size - 1) // page_size),
        "banks": banks,
    }


@app.get("/api/accounts")
def list_accounts(
    search: Optional[str] = Query(default=None),
    risk_category: Optional[str] = Query(default=None),
    bank: Optional[str] = Query(default=None),
    account_type: Optional[str] = Query(default=None),
    dataset_source: Optional[str] = Query(default=None),
    investigation_status: Optional[str] = Query(default=None),
    flagged_only: bool = Query(default=False),
    limit: int = Query(default=300, ge=1, le=2000),
) -> Dict[str, Any]:
    clauses: List[str] = []
    params: List[Any] = []

    if search and search.strip():
        q = f"%{search.strip()}%"
        clauses.append("(a.account_id LIKE ? OR a.account_name LIKE ? OR COALESCE(a.cluster_id, '') LIKE ?)")
        params.extend([q, q, q])
    if risk_category and risk_category != "all":
        clauses.append("a.risk_category = ?")
        params.append(risk_category)
    if bank and bank.upper() != "ALL":
        clauses.append("a.bank_code = ?")
        params.append(bank.upper())
    if account_type and account_type != "all":
        clauses.append("a.account_type = ?")
        params.append(account_type)
    if dataset_source and dataset_source != "all":
        clauses.append("a.dataset_source = ?")
        params.append(dataset_source)
    if investigation_status and investigation_status != "all":
        clauses.append("a.investigation_status = ?")
        params.append(investigation_status)
    if flagged_only:
        clauses.append("a.is_flagged = 1")

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""

    with db_session() as conn:
        rows = conn.execute(
            f"""
            SELECT a.account_id, a.account_name, a.bank_code, b.bank_name, b.color AS bank_color,
                   a.account_type, a.kyc_verified, a.opened_date, a.country,
                   a.opening_balance, a.currency, a.dataset_source, a.scenario_tag,
                   a.investigation_status,
                   a.risk_score, a.rule_score, a.anomaly_score, a.risk_category,
                   a.reason_codes, a.cluster_id, a.is_flagged,
                   COALESCE((SELECT COUNT(*) FROM transactions t WHERE t.sender_account = a.account_id OR t.receiver_account = a.account_id), 0) AS tx_count,
                   COALESCE((SELECT COUNT(*) FROM transactions t WHERE (t.sender_account = a.account_id OR t.receiver_account = a.account_id) AND t.status = 'flagged'), 0) AS suspicious_tx_count,
                   ROUND(COALESCE((SELECT SUM(t.amount) FROM transactions t WHERE t.receiver_account = a.account_id), 0), 2) AS total_in,
                   ROUND(COALESCE((SELECT SUM(t.amount) FROM transactions t WHERE t.sender_account = a.account_id), 0), 2) AS total_out,
                   (SELECT MAX(t.timestamp) FROM transactions t WHERE (t.sender_account = a.account_id OR t.receiver_account = a.account_id) AND t.status = 'flagged') AS latest_suspicious_activity,
                   (SELECT COUNT(DISTINCT CASE WHEN t.sender_account = a.account_id THEN t.receiver_account ELSE t.sender_account END)
                    FROM transactions t WHERE t.sender_account = a.account_id OR t.receiver_account = a.account_id) AS counterparties
            FROM accounts a
            LEFT JOIN banks b ON b.bank_code = a.bank_code
            {where_sql}
            ORDER BY a.risk_score DESC, tx_count DESC
            LIMIT ?
            """,
            params + [limit],
        ).fetchall()

    items = []
    for r in rows:
        d = dict(r)
        d["reason_codes"] = _parse_json_list(d.get("reason_codes"))
        d["net_flow"] = round(float(d["total_in"]) - float(d["total_out"]), 2)
        d["current_balance"] = round(float(d["opening_balance"] or 0.0) + float(d["total_in"]) - float(d["total_out"]), 2)
        items.append(d)

    return {"items": items, "total": len(items)}


@app.get("/api/accounts/{account_id}")
def get_account_detail(account_id: str) -> Dict[str, Any]:
    with db_session() as conn:
        acct = conn.execute(
            """
            SELECT a.*, b.bank_name, b.color AS bank_color
            FROM accounts a
            LEFT JOIN banks b ON b.bank_code = a.bank_code
            WHERE a.account_id = ?
            """,
            (account_id,),
        ).fetchone()
        if not acct:
            raise HTTPException(status_code=404, detail=f"Account {account_id} not found")

        stats = _calculate_account_financials(conn, account_id, float(acct["opening_balance"] or 0.0))

        tx_rows = conn.execute(
            """
            SELECT transaction_id, sender_account, receiver_account, sender_bank,
                   receiver_bank, amount, currency, timestamp, status, channel,
                   tx_type, memo, dataset_source, source_label
            FROM transactions
            WHERE sender_account = ? OR receiver_account = ?
            ORDER BY timestamp DESC
            LIMIT 250
            """,
            (account_id, account_id),
        ).fetchall()

        connected_rows = conn.execute(
            """
            SELECT a.account_id, a.account_name, a.bank_code, a.account_type,
                   a.risk_score, a.risk_category, a.cluster_id, a.dataset_source,
                   CASE WHEN t.sender_account = ? THEN 'outbound' ELSE 'inbound' END AS direction,
                   ROUND(SUM(t.amount), 2) AS total_amount,
                   COUNT(*) AS tx_count,
                   MIN(t.timestamp) AS first_tx_date,
                   MAX(t.timestamp) AS latest_tx_date
            FROM transactions t
            JOIN accounts a ON a.account_id = CASE WHEN t.sender_account = ? THEN t.receiver_account ELSE t.sender_account END
            WHERE t.sender_account = ? OR t.receiver_account = ?
            GROUP BY a.account_id, direction
            ORDER BY total_amount DESC
            LIMIT 60
            """,
            (account_id, account_id, account_id, account_id),
        ).fetchall()

        cases = conn.execute(
            "SELECT * FROM investigation_cases WHERE account_id = ? ORDER BY updated_at DESC",
            (account_id,),
        ).fetchall()

        cluster = None
        if acct["cluster_id"]:
            c_row = conn.execute("SELECT * FROM clusters WHERE cluster_id = ?", (acct["cluster_id"],)).fetchone()
            if c_row:
                cluster = dict(c_row)
                cluster["banks_involved"] = _parse_json_list(cluster["banks_involved"])
                cluster["member_accounts"] = _parse_json_list(cluster["member_accounts"])

    data = dict(acct)
    data["reason_codes"] = _parse_json_list(data.get("reason_codes"))
    data["current_balance"] = stats["current_balance"]
    data["stats"] = stats
    data["cluster"] = cluster
    data["connected_accounts"] = [dict(r) for r in connected_rows]
    data["transactions"] = [dict(r) for r in tx_rows]
    data["cases"] = [
        {**dict(c), "related_transactions": _parse_json_list(c["related_transactions"])}
        for c in cases
    ]
    data["disclaimer"] = "Simulated risk indicator — not proof of criminal activity."
    return data


@app.get("/api/accounts/{account_id}/activity")
def get_account_activity(
    account_id: str,
    date_filter: str = Query(default="this_week"),
    start_date: Optional[str] = Query(default=None),
    end_date: Optional[str] = Query(default=None),
) -> Dict[str, Any]:
    """Return Account 360 period activity strictly computed in Asia/Kolkata (IST)."""
    s_ist, e_ist, resolved = resolve_date_range(date_filter, start_date, end_date)

    with db_session() as conn:
        exists = conn.execute("SELECT 1 FROM accounts WHERE account_id = ?", (account_id,)).fetchone()
        if not exists:
            raise HTTPException(status_code=404, detail=f"Account {account_id} not found")

        rows = conn.execute(
            """
            SELECT transaction_id, sender_account, receiver_account, sender_bank, receiver_bank,
                   amount, timestamp, status, channel, tx_type
            FROM transactions
            WHERE sender_account = ? OR receiver_account = ?
            ORDER BY timestamp ASC
            """,
            (account_id, account_id),
        ).fetchall()

    filtered = []
    for r in rows:
        dt_ist = parse_to_ist(r["timestamp"])
        if not dt_ist:
            continue
        if s_ist and dt_ist < s_ist:
            continue
        if e_ist and dt_ist > e_ist:
            continue
        filtered.append((r, dt_ist))

    received = 0.0
    sent = 0.0
    in_cnt = 0
    out_cnt = 0
    largest_in = 0.0
    largest_out = 0.0
    daily: Dict[str, Dict[str, Any]] = {}
    cp_map: Dict[str, Dict[str, Any]] = {}

    for r, dt_ist in filtered:
        amt = float(r["amount"])
        is_out = r["sender_account"] == account_id
        dkey = dt_ist.strftime("%Y-%m-%d")
        db = daily.setdefault(dkey, {"date": dkey, "money_in": 0.0, "money_out": 0.0, "tx_count": 0, "volume": 0.0})
        db["tx_count"] += 1
        db["volume"] = round(db["volume"] + amt, 2)

        cp = r["receiver_account"] if is_out else r["sender_account"]
        cp_bank = r["receiver_bank"] if is_out else r["sender_bank"]
        cb = cp_map.setdefault(cp, {"account_id": cp, "bank_code": cp_bank, "money_in": 0.0, "money_out": 0.0, "tx_count": 0})
        cb["tx_count"] += 1

        if is_out:
            sent += amt
            out_cnt += 1
            largest_out = max(largest_out, amt)
            db["money_out"] = round(db["money_out"] + amt, 2)
            cb["money_out"] = round(cb["money_out"] + amt, 2)
        else:
            received += amt
            in_cnt += 1
            largest_in = max(largest_in, amt)
            db["money_in"] = round(db["money_in"] + amt, 2)
            cb["money_in"] = round(cb["money_in"] + amt, 2)

    # Fill daily gaps cleanly when range is small (<= 31 days)
    if s_ist and e_ist and (e_ist.date() - s_ist.date()).days <= 31:
        cur = s_ist.date()
        while cur <= e_ist.date():
            k = cur.strftime("%Y-%m-%d")
            daily.setdefault(k, {"date": k, "money_in": 0.0, "money_out": 0.0, "tx_count": 0, "volume": 0.0})
            cur += timedelta(days=1)

    counterparties = sorted(
        cp_map.values(),
        key=lambda x: x["money_in"] + x["money_out"],
        reverse=True,
    )[:15]

    # Daily & comparison helpers
    def summarize_window(items: List[tuple], w_start, w_end) -> Dict[str, Any]:
        w_in = w_out = w_in_cnt = w_out_cnt = 0.0
        cps: Set[str] = set()
        for r_item, dt_item in items:
            a = float(r_item["amount"])
            if r_item["sender_account"] == account_id:
                w_out += a
                w_out_cnt += 1
                cps.add(r_item["receiver_account"])
            else:
                w_in += a
                w_in_cnt += 1
                cps.add(r_item["sender_account"])
        tot_cnt = int(w_in_cnt + w_out_cnt)
        tot_val = w_in + w_out
        days = max(1, (w_end.date() - w_start.date()).days + 1) if (w_start and w_end) else 30
        return {
            "total_value": round(tot_val, 2),
            "money_received": round(w_in, 2),
            "money_sent": round(w_out, 2),
            "tx_count": tot_cnt,
            "avg_tx_value": round(tot_val / tot_cnt, 2) if tot_cnt else 0.0,
            "tx_per_day": round(tot_cnt / days, 2),
            "counterparty_diversity": len(cps),
        }

    p_start, p_end = previous_comparable_period(s_ist, e_ist, resolved)
    prev_filtered = []
    if p_start and p_end:
        for r in rows:
            dt_ist = parse_to_ist(r["timestamp"])
            if dt_ist and p_start <= dt_ist <= p_end:
                prev_filtered.append((r, dt_ist))

    cur_comp = summarize_window(filtered, s_ist, e_ist)
    prev_comp = summarize_window(prev_filtered, p_start, p_end)

    def pct_delta(cur_v: float, prev_v: float) -> Optional[float]:
        if prev_v == 0:
            return None if cur_v == 0 else 100.0
        return round(((cur_v - prev_v) / prev_v) * 100.0, 1)

    unusual_changes: List[str] = []
    if prev_comp["tx_count"] > 0:
        avg_d = pct_delta(cur_comp["avg_tx_value"], prev_comp["avg_tx_value"])
        freq_d = pct_delta(cur_comp["tx_per_day"], prev_comp["tx_per_day"])
        cp_d = pct_delta(float(cur_comp["counterparty_diversity"]), float(prev_comp["counterparty_diversity"]))
        if avg_d is not None and avg_d >= 75:
            unusual_changes.append(f"Average transaction value increased +{avg_d:.0f}% vs previous period.")
        if freq_d is not None and freq_d >= 100:
            unusual_changes.append(f"Transaction frequency increased +{freq_d:.0f}% vs previous period (review context, not volume alone).")
        if cp_d is not None and cp_d >= 80:
            unusual_changes.append(f"Counterparty diversity expanded +{cp_d:.0f}% vs previous period.")

    return {
        "account_id": account_id,
        "timezone": "Asia/Kolkata",
        "preset": resolved,
        "start_ist": s_ist.isoformat() if s_ist else None,
        "end_ist": e_ist.isoformat() if e_ist else None,
        "summary": {
            "money_received": round(received, 2),
            "money_sent": round(sent, 2),
            "net_flow": round(received - sent, 2),
            "incoming_count": in_cnt,
            "outgoing_count": out_cnt,
            "largest_incoming": round(largest_in, 2),
            "largest_outgoing": round(largest_out, 2),
        },
        "comparison": {
            "current": cur_comp,
            "previous": prev_comp,
            "previous_start_ist": p_start.isoformat() if p_start else None,
            "previous_end_ist": p_end.isoformat() if p_end else None,
            "deltas": {
                "avg_tx_value_pct": pct_delta(cur_comp["avg_tx_value"], prev_comp["avg_tx_value"]),
                "tx_per_day_pct": pct_delta(cur_comp["tx_per_day"], prev_comp["tx_per_day"]),
                "counterparty_diversity_pct": pct_delta(float(cur_comp["counterparty_diversity"]), float(prev_comp["counterparty_diversity"])),
                "total_value_pct": pct_delta(cur_comp["total_value"], prev_comp["total_value"]),
            },
            "unusual_changes": unusual_changes,
        },
        "daily_series": [daily[k] for k in sorted(daily.keys())],
        "counterparty_breakdown": counterparties,
    }


@app.get("/api/accounts/{account_id}/flow-trace")
def get_account_flow_trace(
    account_id: str,
    hops: int = Query(default=3, ge=1, le=5),
    tx_id: Optional[str] = Query(default=None),
    date_filter: Optional[str] = Query(default="all"),
    start_date: Optional[str] = Query(default=None),
    end_date: Optional[str] = Query(default=None),
    min_amount: float = Query(default=0.0, ge=0.0),
) -> Dict[str, Any]:
    """Trace multi-hop fund flow upstream and downstream around `account_id` (up to 5 hops)."""
    t_clauses, t_params, resolved, s_ist, e_ist = _build_tx_time_clauses(date_filter, start_date, end_date, "transactions")
    extra_sql = ""
    extra_params: List[Any] = []
    if t_clauses:
        extra_sql += " AND " + " AND ".join(t_clauses)
        extra_params.extend(t_params)
    if min_amount > 0:
        extra_sql += " AND amount >= ?"
        extra_params.append(min_amount)

    with db_session() as conn:
        acct = conn.execute("SELECT account_id FROM accounts WHERE account_id = ?", (account_id,)).fetchone()
        if not acct:
            raise HTTPException(status_code=404, detail=f"Account {account_id} not found")

        seed_tx = None
        if tx_id:
            s_row = conn.execute("SELECT * FROM transactions WHERE transaction_id = ?", (tx_id,)).fetchone()
            if s_row:
                seed_tx = dict(s_row)

        nodes_level: Dict[str, int] = {account_id: 0}
        edges_seen: Dict[tuple, Dict[str, Any]] = {}

        # Downstream BFS (Account -> Receiver -> Next Receiver, up to 5 hops)
        frontier = {account_id}
        if seed_tx and seed_tx["sender_account"] == account_id:
            frontier = {account_id}
        for depth in range(1, hops + 1):
            if not frontier:
                break
            ph = ",".join("?" for _ in frontier)
            rows = conn.execute(
                f"""
                SELECT transaction_id, sender_account, receiver_account, sender_bank, receiver_bank,
                       amount, timestamp, status, tx_type
                FROM transactions
                WHERE sender_account IN ({ph}) {extra_sql}
                ORDER BY amount DESC, timestamp DESC
                LIMIT 60
                """,
                tuple(frontier) + tuple(extra_params),
            ).fetchall()
            next_frontier: Set[str] = set()
            for r in rows:
                s, d = r["sender_account"], r["receiver_account"]
                key = (s, d)
                is_flg = r["status"] == "flagged"
                reason = "Flagged cross-bank link between elevated-risk accounts" if is_flg else (
                    "Inter-bank transfer" if r["sender_bank"] != r["receiver_bank"] else "Intra-bank transfer"
                )
                if key not in edges_seen:
                    edges_seen[key] = {
                        "transaction_id": r["transaction_id"],
                        "sender_account": s,
                        "receiver_account": d,
                        "sender_bank": r["sender_bank"],
                        "receiver_bank": r["receiver_bank"],
                        "total_amount": round(float(r["amount"]), 2),
                        "tx_count": 1,
                        "latest_timestamp": r["timestamp"],
                        "is_flagged": is_flg,
                        "path_reason": reason,
                    }
                else:
                    edges_seen[key]["total_amount"] = round(edges_seen[key]["total_amount"] + float(r["amount"]), 2)
                    edges_seen[key]["tx_count"] += 1
                    if is_flg:
                        edges_seen[key]["is_flagged"] = True
                        edges_seen[key]["path_reason"] = "Flagged cross-bank link between elevated-risk accounts"
                    if r["timestamp"] > edges_seen[key]["latest_timestamp"]:
                        edges_seen[key]["latest_timestamp"] = r["timestamp"]
                        edges_seen[key]["transaction_id"] = r["transaction_id"]
                if d not in nodes_level and len(nodes_level) < 42:
                    nodes_level[d] = depth
                    next_frontier.add(d)
            frontier = next_frontier

        # Upstream 1 hop (Sender -> Account)
        up_rows = conn.execute(
            f"""
            SELECT transaction_id, sender_account, receiver_account, sender_bank, receiver_bank,
                   amount, timestamp, status
            FROM transactions
            WHERE receiver_account = ? {extra_sql}
            ORDER BY amount DESC, timestamp DESC
            LIMIT 12
            """,
            (account_id,) + tuple(extra_params),
        ).fetchall()
        for r in up_rows:
            s, d = r["sender_account"], r["receiver_account"]
            key = (s, d)
            is_flg = r["status"] == "flagged"
            if key not in edges_seen:
                edges_seen[key] = {
                    "transaction_id": r["transaction_id"],
                    "sender_account": s,
                    "receiver_account": d,
                    "sender_bank": r["sender_bank"],
                    "receiver_bank": r["receiver_bank"],
                    "total_amount": round(float(r["amount"]), 2),
                    "tx_count": 1,
                    "latest_timestamp": r["timestamp"],
                    "is_flagged": is_flg,
                    "path_reason": "Flagged inbound link" if is_flg else "Inbound transfer",
                }
            if s not in nodes_level and len(nodes_level) < 48:
                nodes_level[s] = -1

        ph = ",".join("?" for _ in nodes_level.keys())
        node_rows = conn.execute(
            f"""
            SELECT a.account_id, a.account_name, a.bank_code, b.color AS bank_color,
                   a.account_type, a.risk_score, a.risk_category, a.is_flagged, a.cluster_id
            FROM accounts a
            LEFT JOIN banks b ON b.bank_code = a.bank_code
            WHERE a.account_id IN ({ph})
            """,
            tuple(nodes_level.keys()),
        ).fetchall()

    nodes = [{**dict(r), "hop_level": nodes_level.get(r["account_id"], 0)} for r in node_rows]
    edges = [
        {"id": f"FT-{e['sender_account']}-{e['receiver_account']}", **e}
        for e in edges_seen.values()
        if e["sender_account"] in nodes_level and e["receiver_account"] in nodes_level
    ]

    return {
        "focus_account": account_id,
        "seed_transaction": seed_tx,
        "hops": hops,
        "date_filter": resolved,
        "min_amount": min_amount,
        "nodes": nodes,
        "edges": edges,
        "disclaimer": "A connected account is not automatically suspicious. Highlighted paths reflect actual flagged transfer relationships.",
    }


@app.get("/api/network")
def get_network(
    mode: str = Query(default="suspicious", pattern="^(suspicious|all|cluster)$"),
    cluster_id: Optional[str] = Query(default=None),
    bank: Optional[str] = Query(default=None),
    min_risk: float = Query(default=0.0, ge=0.0, le=100.0),
    include_merchants: bool = Query(default=True),
    limit_nodes: int = Query(default=90, ge=10, le=280),
) -> Dict[str, Any]:
    with db_session() as conn:
        banks = [dict(r) for r in conn.execute("SELECT * FROM banks ORDER BY bank_code").fetchall()]
        clusters = [
            {
                **dict(r),
                "banks_involved": _parse_json_list(r["banks_involved"]),
                "member_accounts": _parse_json_list(r["member_accounts"]),
            }
            for r in conn.execute("SELECT * FROM clusters ORDER BY avg_risk_score DESC").fetchall()
        ]

        selected_ids: Set[str] = set()
        if mode == "cluster" and cluster_id:
            target = next((c for c in clusters if c["cluster_id"] == cluster_id), None)
            if target:
                selected_ids.update(target["member_accounts"])
                if selected_ids:
                    ph = ",".join("?" for _ in selected_ids)
                    nb_rows = conn.execute(
                        f"""
                        SELECT sender_account AS aid FROM transactions WHERE receiver_account IN ({ph})
                        UNION
                        SELECT receiver_account AS aid FROM transactions WHERE sender_account IN ({ph})
                        LIMIT 15
                        """,
                        tuple(selected_ids) + tuple(selected_ids),
                    ).fetchall()
                    for r in nb_rows:
                        selected_ids.add(r["aid"])
        elif mode == "suspicious":
            flagged = conn.execute(
                "SELECT account_id FROM accounts WHERE (is_flagged = 1 OR risk_score >= ?) ORDER BY risk_score DESC LIMIT ?",
                (max(min_risk, 1.0), limit_nodes),
            ).fetchall()
            selected_ids.update(r["account_id"] for r in flagged)
            if include_merchants:
                m_rows = conn.execute("SELECT account_id FROM accounts WHERE account_type = 'merchant' LIMIT 3").fetchall()
                selected_ids.update(r["account_id"] for r in m_rows)
            if not selected_ids:
                fallback = conn.execute("SELECT account_id FROM accounts LIMIT ?", (min(30, limit_nodes),)).fetchall()
                selected_ids.update(r["account_id"] for r in fallback)
        else:
            params: List[Any] = [min_risk]
            bank_clause = "AND bank_code = ?" if bank and bank.upper() != "ALL" else ""
            if bank_clause:
                params.append(bank.upper())
            merchant_clause = "" if include_merchants else "AND account_type != 'merchant'"
            rows = conn.execute(
                f"SELECT account_id FROM accounts WHERE risk_score >= ? {bank_clause} {merchant_clause} ORDER BY risk_score DESC, account_id ASC LIMIT ?",
                params + [limit_nodes],
            ).fetchall()
            selected_ids.update(r["account_id"] for r in rows)

        if not selected_ids:
            return {"nodes": [], "edges": [], "banks": banks, "clusters": clusters}

        ph = ",".join("?" for _ in selected_ids)
        id_tuple = tuple(selected_ids)
        node_rows = conn.execute(
            f"""
            SELECT a.account_id, a.account_name, a.bank_code, b.bank_name, b.color AS bank_color,
                   a.account_type, a.dataset_source, a.risk_score, a.risk_category, a.cluster_id, a.is_flagged,
                   a.reason_codes,
                   COALESCE((SELECT COUNT(*) FROM transactions t WHERE t.sender_account = a.account_id OR t.receiver_account = a.account_id), 0) AS tx_count,
                   ROUND(COALESCE((SELECT SUM(t.amount) FROM transactions t WHERE t.receiver_account = a.account_id), 0), 2) AS total_in,
                   ROUND(COALESCE((SELECT SUM(t.amount) FROM transactions t WHERE t.sender_account = a.account_id), 0), 2) AS total_out
            FROM accounts a
            LEFT JOIN banks b ON b.bank_code = a.bank_code
            WHERE a.account_id IN ({ph})
            """,
            id_tuple,
        ).fetchall()

        if bank and bank.upper() != "ALL" and mode == "suspicious":
            filtered_ids = {r["account_id"] for r in node_rows if r["bank_code"] == bank.upper()}
            if filtered_ids:
                node_rows = [r for r in node_rows if r["account_id"] in filtered_ids]
                selected_ids = filtered_ids
                ph = ",".join("?" for _ in selected_ids)
                id_tuple = tuple(selected_ids)

        edge_rows = conn.execute(
            f"""
            SELECT sender_account, receiver_account, sender_bank, receiver_bank,
                   COUNT(*) AS tx_count,
                   ROUND(SUM(amount), 2) AS total_amount,
                   MAX(timestamp) AS latest_timestamp,
                   MIN(timestamp) AS first_timestamp,
                   MAX(CASE WHEN status = 'flagged' THEN 1 ELSE 0 END) AS has_flagged,
                   GROUP_CONCAT(DISTINCT channel) AS channels
            FROM transactions
            WHERE sender_account IN ({ph}) AND receiver_account IN ({ph})
            GROUP BY sender_account, receiver_account, sender_bank, receiver_bank
            ORDER BY total_amount DESC
            LIMIT 280
            """,
            id_tuple + id_tuple,
        ).fetchall()

    nodes = [{**dict(r), "reason_codes": _parse_json_list(r["reason_codes"])} for r in node_rows]
    edges = [
        {
            **dict(r),
            "id": f"E-{r['sender_account']}-{r['receiver_account']}",
            "is_cross_bank": r["sender_bank"] != r["receiver_bank"],
            "is_flagged": bool(r["has_flagged"]),
        }
        for r in edge_rows
    ]
    return {"nodes": nodes, "edges": edges, "banks": banks, "clusters": clusters}


@app.get("/api/alerts")
def list_alerts(
    status: Optional[str] = Query(default=None),
    risk_category: Optional[str] = Query(default=None),
    limit: int = Query(default=150, ge=1, le=500),
) -> Dict[str, Any]:
    clauses: List[str] = []
    params: List[Any] = []
    if status and status != "all":
        clauses.append("al.status = ?")
        params.append(status)
    if risk_category and risk_category != "all":
        clauses.append("al.risk_category = ?")
        params.append(risk_category)
    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""

    with db_session() as conn:
        rows = conn.execute(
            f"""
            SELECT al.alert_id, al.account_id, a.account_name, a.bank_code, a.account_type,
                   a.dataset_source, al.cluster_id, al.risk_score, al.risk_category, al.primary_reason,
                   al.reason_codes, al.status, al.created_at
            FROM alerts al
            JOIN accounts a ON a.account_id = al.account_id
            {where_sql}
            ORDER BY al.risk_score DESC, al.created_at DESC
            LIMIT ?
            """,
            params + [limit],
        ).fetchall()
    return {"items": [{**dict(r), "reason_codes": _parse_json_list(r["reason_codes"])} for r in rows], "total": len(rows)}


@app.patch("/api/alerts/{alert_id}")
def update_alert_status(alert_id: str, payload: AlertStatusUpdate) -> Dict[str, Any]:
    with db_session() as conn:
        cur = conn.execute("UPDATE alerts SET status = ? WHERE alert_id = ?", (payload.status, alert_id))
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail=f"Alert {alert_id} not found")
    return {"alert_id": alert_id, "status": payload.status}


@app.get("/api/clusters")
def list_clusters() -> Dict[str, Any]:
    with db_session() as conn:
        rows = conn.execute("SELECT * FROM clusters ORDER BY avg_risk_score DESC, account_count DESC").fetchall()
    return {
        "items": [
            {
                **dict(r),
                "banks_involved": _parse_json_list(r["banks_involved"]),
                "member_accounts": _parse_json_list(r["member_accounts"]),
            }
            for r in rows
        ],
        "total": len(rows),
    }


@app.get("/api/analytics")
def get_analytics() -> Dict[str, Any]:
    with db_session() as conn:
        score_rows = conn.execute("SELECT risk_score, risk_category, account_type FROM accounts").fetchall()
        buckets = [{"range": f"{i}-{i+9}" if i < 90 else "90-100", "normal": 0, "suspicious": 0, "merchants": 0} for i in range(0, 100, 10)]
        for r in score_rows:
            idx = min(9, int(max(0.0, float(r["risk_score"])) // 10))
            if r["account_type"] == "merchant":
                buckets[idx]["merchants"] += 1
            elif r["risk_category"] in ("Medium Risk", "High Risk"):
                buckets[idx]["suspicious"] += 1
            else:
                buckets[idx]["normal"] += 1

        trend_rows = conn.execute(
            """
            SELECT substr(timestamp, 1, 10) AS date,
                   COUNT(*) AS tx_count,
                   ROUND(SUM(amount), 2) AS total_volume,
                   ROUND(SUM(CASE WHEN status = 'flagged' THEN amount ELSE 0 END), 2) AS flagged_volume,
                   SUM(CASE WHEN sender_bank != receiver_bank THEN 1 ELSE 0 END) AS cross_bank_count
            FROM transactions
            GROUP BY substr(timestamp, 1, 10)
            ORDER BY date ASC
            """
        ).fetchall()

        bank_rows = conn.execute(
            """
            SELECT b.bank_code, b.bank_name, b.color,
                   (SELECT COUNT(*) FROM accounts a WHERE a.bank_code = b.bank_code) AS accounts,
                   (SELECT COUNT(*) FROM accounts a WHERE a.bank_code = b.bank_code AND a.is_flagged = 1) AS flagged,
                   (SELECT COUNT(*) FROM transactions t WHERE t.sender_bank = b.bank_code) AS sent_count,
                   (SELECT COUNT(*) FROM transactions t WHERE t.receiver_bank = b.bank_code) AS received_count,
                   (SELECT ROUND(COALESCE(SUM(t.amount), 0), 2) FROM transactions t WHERE t.sender_bank = b.bank_code) AS sent_volume,
                   (SELECT ROUND(COALESCE(SUM(t.amount), 0), 2) FROM transactions t WHERE t.receiver_bank = b.bank_code) AS received_volume
            FROM banks b
            ORDER BY sent_volume DESC
            """
        ).fetchall()

        reason_counts: Dict[str, int] = {}
        for r in conn.execute("SELECT reason_codes FROM accounts WHERE is_flagged = 1").fetchall():
            for code in _parse_json_list(r["reason_codes"]):
                lbl = code.get("label", code.get("code", "Unknown"))
                reason_counts[lbl] = reason_counts.get(lbl, 0) + 1
        reason_breakdown = [{"reason": k, "count": v} for k, v in sorted(reason_counts.items(), key=lambda x: -x[1])]

        cluster_rows = conn.execute(
            """
            SELECT cluster_type,
                   COUNT(*) AS cluster_count,
                   SUM(account_count) AS total_accounts,
                   ROUND(SUM(total_volume), 2) AS total_volume,
                   ROUND(AVG(avg_risk_score), 1) AS avg_score
            FROM clusters
            GROUP BY cluster_type
            """
        ).fetchall()

        corridor_rows = conn.execute(
            """
            SELECT sender_bank, receiver_bank,
                   COUNT(*) AS tx_count,
                   ROUND(SUM(amount), 2) AS total_volume,
                   SUM(CASE WHEN status = 'flagged' THEN 1 ELSE 0 END) AS flagged_count
            FROM transactions
            WHERE sender_bank != receiver_bank
            GROUP BY sender_bank, receiver_bank
            ORDER BY flagged_count DESC, total_volume DESC
            LIMIT 12
            """
        ).fetchall()

        merchant_rows = conn.execute(
            """
            SELECT a.account_id, a.account_name, a.bank_code, a.risk_score, a.risk_category, a.is_flagged,
                   COUNT(t.transaction_id) AS tx_count,
                   ROUND(COALESCE(SUM(CASE WHEN t.receiver_account = a.account_id THEN t.amount ELSE 0 END), 0), 2) AS inflow
            FROM accounts a
            LEFT JOIN transactions t ON t.receiver_account = a.account_id OR t.sender_account = a.account_id
            WHERE a.account_type = 'merchant'
            GROUP BY a.account_id
            ORDER BY tx_count DESC
            """
        ).fetchall()

    return {
        "score_distribution": buckets,
        "volume_trends": [dict(r) for r in trend_rows],
        "bank_activity": [dict(r) for r in bank_rows],
        "reason_breakdown": reason_breakdown,
        "cluster_stats": [dict(r) for r in cluster_rows],
        "cross_bank_corridors": [dict(r) for r in corridor_rows],
        "merchant_check": [dict(r) for r in merchant_rows],
    }


@app.get("/api/analytics/movement")
def get_money_movement_analytics(
    bank: Optional[str] = Query(default="ALL"),
    account_type: Optional[str] = Query(default="all"),
    risk_category: Optional[str] = Query(default="all"),
    dataset_source: Optional[str] = Query(default="all"),
    date_filter: Optional[str] = Query(default="all"),
    start_date: Optional[str] = Query(default=None),
    end_date: Optional[str] = Query(default=None),
) -> Dict[str, Any]:
    """Comprehensive Money Movement Analytics cleanly distinguishing volume vs value vs risk."""
    tx_clauses, tx_params, resolved, s_ist, e_ist = _build_tx_time_clauses(date_filter, start_date, end_date, "t")
    if bank and bank.upper() != "ALL":
        tx_clauses.append("(t.sender_bank = ? OR t.receiver_bank = ?)")
        tx_params.extend([bank.upper(), bank.upper()])
    if dataset_source and dataset_source != "all":
        tx_clauses.append("t.dataset_source = ?")
        tx_params.append(dataset_source)
    tx_where = f"WHERE {' AND '.join(tx_clauses)}" if tx_clauses else ""

    with db_session() as conn:
        acct_rows = conn.execute(
            """
            SELECT account_id, account_name, bank_code, account_type, risk_score, risk_category, dataset_source
            FROM accounts
            """
        ).fetchall()
        acct_meta = {r["account_id"]: dict(r) for r in acct_rows}

        tx_rows = conn.execute(
            f"""
            SELECT transaction_id, sender_account, receiver_account, sender_bank, receiver_bank,
                   amount, timestamp, status, channel, tx_type, dataset_source
            FROM transactions t {tx_where}
            ORDER BY amount DESC
            """,
            tx_params,
        ).fetchall()

    def acct_matches_filter(aid: str) -> bool:
        m = acct_meta.get(aid)
        if not m:
            return False
        if account_type and account_type != "all" and m["account_type"] != account_type:
            return False
        if risk_category and risk_category != "all" and m["risk_category"] != risk_category:
            return False
        if bank and bank.upper() != "ALL" and m["bank_code"] != bank.upper():
            return False
        return True

    total_transferred = 0.0
    interbank_vol = 0.0
    interbank_cnt = 0
    per_acct: Dict[str, Dict[str, Any]] = {}
    daily: Dict[str, Dict[str, Any]] = {}
    weekly: Dict[str, Dict[str, Any]] = {}

    for r in tx_rows:
        amt = float(r["amount"])
        s, d = r["sender_account"], r["receiver_account"]
        total_transferred += amt
        if r["sender_bank"] != r["receiver_bank"]:
            interbank_vol += amt
            interbank_cnt += 1

        dt_ist = parse_to_ist(r["timestamp"])
        if dt_ist:
            dk = dt_ist.strftime("%Y-%m-%d")
            wk = f"{dt_ist.isocalendar()[0]}-W{dt_ist.isocalendar()[1]:02d}"
            d_b = daily.setdefault(dk, {"date": dk, "volume": 0.0, "tx_count": 0, "interbank_volume": 0.0})
            d_b["volume"] = round(d_b["volume"] + amt, 2)
            d_b["tx_count"] += 1
            if r["sender_bank"] != r["receiver_bank"]:
                d_b["interbank_volume"] = round(d_b["interbank_volume"] + amt, 2)
            w_b = weekly.setdefault(wk, {"week": wk, "volume": 0.0, "tx_count": 0})
            w_b["volume"] = round(w_b["volume"] + amt, 2)
            w_b["tx_count"] += 1

        for aid, is_out in ((s, True), (d, False)):
            if not acct_matches_filter(aid):
                continue
            meta = acct_meta[aid]
            st = per_acct.setdefault(aid, {
                "account_id": aid,
                "account_name": meta["account_name"],
                "bank_code": meta["bank_code"],
                "account_type": meta["account_type"],
                "risk_score": meta["risk_score"],
                "risk_category": meta["risk_category"],
                "dataset_source": meta["dataset_source"],
                "tx_count": 0,
                "received": 0.0,
                "sent": 0.0,
                "counterparties": set(),
                "rapid_events": 0,
                "timestamps": [],
            })
            st["tx_count"] += 1
            if is_out:
                st["sent"] += amt
                st["counterparties"].add(d)
            else:
                st["received"] += amt
                st["counterparties"].add(s)
            if dt_ist:
                st["timestamps"].append(dt_ist)

    acct_list = []
    for st in per_acct.values():
        ts_sorted = sorted(st["timestamps"])
        rapid_pairs = 0
        for i in range(1, len(ts_sorted)):
            if (ts_sorted[i] - ts_sorted[i - 1]).total_seconds() <= 3600:
                rapid_pairs += 1
        acct_list.append({
            "account_id": st["account_id"],
            "account_name": st["account_name"],
            "bank_code": st["bank_code"],
            "account_type": st["account_type"],
            "risk_score": st["risk_score"],
            "risk_category": st["risk_category"],
            "dataset_source": st["dataset_source"],
            "tx_count": st["tx_count"],
            "received": round(st["received"], 2),
            "sent": round(st["sent"], 2),
            "total_value": round(st["received"] + st["sent"], 2),
            "counterparty_count": len(st["counterparties"]),
            "rapid_activity_pairs": rapid_pairs,
        })

    return {
        "timezone": "Asia/Kolkata",
        "currency": "INR",
        "preset": resolved,
        "summary": {
            "total_money_transferred": round(total_transferred, 2),
            "total_money_received": round(sum(a["received"] for a in acct_list), 2),
            "total_money_sent": round(sum(a["sent"] for a in acct_list), 2),
            "interbank_volume": round(interbank_vol, 2),
            "interbank_count": interbank_cnt,
            "filtered_transactions": len(tx_rows),
        },
        "highest_value_transactions": [dict(r) for r in tx_rows[:10]],
        "most_active_accounts": sorted(acct_list, key=lambda x: -x["tx_count"])[:10],
        "highest_received_accounts": sorted(acct_list, key=lambda x: -x["received"])[:10],
        "highest_sent_accounts": sorted(acct_list, key=lambda x: -x["sent"])[:10],
        "highest_counterparty_accounts": sorted(acct_list, key=lambda x: -x["counterparty_count"])[:10],
        "most_rapid_activity_accounts": sorted(acct_list, key=lambda x: -x["rapid_activity_pairs"])[:10],
        "highest_risk_accounts": sorted(acct_list, key=lambda x: -x["risk_score"])[:10],
        "daily_trends": [daily[k] for k in sorted(daily.keys())],
        "weekly_trends": [weekly[k] for k in sorted(weekly.keys())],
        "note": "High transaction volume alone is not sufficient evidence of suspicious activity.",
    }


@app.get("/api/metrics")
def get_metrics() -> Dict[str, Any]:
    with db_session() as conn:
        runs = [dict(r) for r in conn.execute("SELECT * FROM detection_runs ORDER BY executed_at DESC LIMIT 10").fetchall()]
        gt_count = int(conn.execute("SELECT COUNT(*) FROM ground_truth_labels").fetchone()[0])
        gt_breakdown = (
            [
                dict(r)
                for r in conn.execute(
                    """
                    SELECT g.pattern_type,
                           g.dataset_source,
                           COUNT(*) AS total,
                           SUM(CASE WHEN a.is_flagged = 1 THEN 1 ELSE 0 END) AS detected,
                           ROUND(AVG(a.risk_score), 1) AS avg_score
                    FROM ground_truth_labels g
                    JOIN accounts a ON a.account_id = g.account_id
                    GROUP BY g.pattern_type, g.dataset_source
                    ORDER BY total DESC
                    """
                ).fetchall()
            ]
            if gt_count > 0
            else []
        )

    latest = runs[0] if runs else None
    has_eval = bool(latest and latest.get("has_ground_truth"))
    tp = int(latest.get("true_positives") or 0) if has_eval else None
    fp = int(latest.get("false_positives") or 0) if has_eval else None
    fn = int(latest.get("false_negatives") or 0) if has_eval else None
    tn = int(latest.get("true_negatives") or 0) if has_eval else None
    breakdown = _parse_json_dict(latest.get("evaluation_breakdown")) if latest else {}
    return {
        "has_ground_truth": has_eval,
        "evaluation_unit": (latest.get("evaluation_unit") or "accounts") if latest else "accounts",
        "dataset_scope": (latest.get("dataset_scope") or "combined") if latest else "combined",
        "engine_version": (latest.get("engine_version") or ENGINE_VERSION) if latest else ENGINE_VERSION,
        "medium_threshold": latest.get("medium_threshold") if latest else DEFAULT_THRESHOLDS["medium_min"],
        "high_threshold": latest.get("high_threshold") if latest else DEFAULT_THRESHOLDS["high_min"],
        "test_set_size": (tp + fp + fn + tn) if has_eval and tp is not None and fp is not None and fn is not None and tn is not None else None,
        "positive_count": (tp + fn) if has_eval and tp is not None and fn is not None else None,
        "negative_count": (tn + fp) if has_eval and tn is not None and fp is not None else None,
        "latest_run": latest,
        "precision": latest.get("precision_score") if has_eval else None,
        "recall": latest.get("recall_score") if has_eval else None,
        "f1_score": latest.get("f1_score") if has_eval else None,
        "false_positive_rate": latest.get("false_positive_rate") if has_eval else None,
        "confusion_matrix": {
            "true_positives": tp,
            "false_positives": fp,
            "false_negatives": fn,
            "true_negatives": tn,
        },
        "breakdown": breakdown,
        "pattern_recall": gt_breakdown,
        "run_history": runs,
        "leakage_note": (
            "Evaluation unit is ACCOUNTS (not transactions). Transactions feed graph features; ground-truth labels "
            "reside in a segregated table and are NEVER accessed by feature engineering, Isolation Forest, or scoring rules."
        ),
    }


# --- Investigation & Simulated Recovery Workflow ---

@app.get("/api/cases")
def list_cases(status: Optional[str] = Query(default="all")) -> Dict[str, Any]:
    clauses = []
    params: List[Any] = []
    if status and status != "all":
        clauses.append("c.status = ?")
        params.append(status)
    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""

    with db_session() as conn:
        rows = conn.execute(
            f"""
            SELECT c.*, a.account_name, a.bank_code, a.risk_score, a.risk_category, a.dataset_source
            FROM investigation_cases c
            JOIN accounts a ON a.account_id = c.account_id
            {where_sql}
            ORDER BY c.updated_at DESC
            """,
            params,
        ).fetchall()
        totals = conn.execute(
            """
            SELECT
                COUNT(*) AS total_cases,
                SUM(CASE WHEN status IN ('open','under_review','escalated') THEN 1 ELSE 0 END) AS open_cases,
                SUM(CASE WHEN status = 'resolved' THEN 1 ELSE 0 END) AS resolved_cases,
                ROUND(COALESCE(SUM(CASE WHEN status IN ('open','under_review','escalated') THEN amount_under_review ELSE 0 END), 0), 2) AS total_under_investigation,
                ROUND(COALESCE(SUM(amount_traced), 0), 2) AS total_traced,
                ROUND(COALESCE(SUM(simulated_amount_frozen), 0), 2) AS total_simulated_frozen,
                ROUND(COALESCE(SUM(simulated_amount_recovered), 0), 2) AS total_simulated_recovered
            FROM investigation_cases
            """
        ).fetchone()

    return {
        "items": [
            {**dict(r), "related_transactions": _parse_json_list(r["related_transactions"])}
            for r in rows
        ],
        "summary": {
            "total_cases": int(totals["total_cases"] or 0),
            "open_cases": int(totals["open_cases"] or 0),
            "resolved_cases": int(totals["resolved_cases"] or 0),
            "total_under_investigation": float(totals["total_under_investigation"] or 0.0),
            "total_traced": float(totals["total_traced"] or 0.0),
            "total_simulated_frozen": float(totals["total_simulated_frozen"] or 0.0),
            "total_simulated_recovered": float(totals["total_simulated_recovered"] or 0.0),
        },
        "disclaimer": "Simulated case outcomes only — frozen and recovered amounts are NEVER auto-claimed and reflect only explicit investigator entries.",
    }


@app.post("/api/cases")
def create_case(payload: CaseCreateRequest) -> Dict[str, Any]:
    now_iso = now_utc_iso()
    case_id = f"CASE-{uuid.uuid4().hex[:6].upper()}"
    with db_session() as conn:
        exists = conn.execute("SELECT 1 FROM accounts WHERE account_id = ?", (payload.account_id,)).fetchone()
        if not exists:
            raise HTTPException(status_code=404, detail=f"Account {payload.account_id} not found.")
        conn.execute(
            """
            INSERT INTO investigation_cases (
                case_id, account_id, related_alert_id, related_transactions, assigned_investigator, notes,
                status, amount_under_review, amount_traced, simulated_amount_frozen,
                simulated_amount_recovered, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                case_id,
                payload.account_id,
                payload.related_alert_id,
                json.dumps(payload.related_transactions),
                payload.assigned_investigator,
                payload.notes,
                payload.status,
                payload.amount_under_review,
                payload.amount_traced,
                payload.simulated_amount_frozen,
                payload.simulated_amount_recovered,
                now_iso,
                now_iso,
            ),
        )
        conn.execute(
            "INSERT INTO case_activity_log (activity_id, case_id, actor, action, details, previous_value, new_value, created_at) VALUES (?, ?, ?, 'case_created', ?, ?, ?, ?)",
            (f"ACT-{uuid.uuid4().hex[:6].upper()}", case_id, payload.assigned_investigator, f"Opened case for {payload.account_id}", "none", payload.status, now_iso),
        )
        if payload.notes.strip():
            conn.execute(
                "INSERT INTO investigation_notes (note_id, case_id, author, note_text, created_at) VALUES (?, ?, ?, ?, ?)",
                (f"NOTE-{uuid.uuid4().hex[:6].upper()}", case_id, payload.assigned_investigator, payload.notes.strip(), now_iso),
            )
        conn.execute(
            "UPDATE accounts SET investigation_status = ? WHERE account_id = ?",
            (payload.status, payload.account_id),
        )
        row = conn.execute("SELECT * FROM investigation_cases WHERE case_id = ?", (case_id,)).fetchone()
    return {**dict(row), "related_transactions": _parse_json_list(row["related_transactions"])}


WHY_IT_MATTERS = {
    "MULTIPLE_SOURCE_COLLECTION": "Multiple unrelated accounts pooling funds into one hub before a large payout is a classic money-mule aggregation pattern.",
    "PARTIAL_FUND_DISTRIBUTION": "Splitting one large credit into several partial cross-bank transfers over 1–3 days obscures the trail of the parent inflow.",
    "COMMON_DESTINATION_CONVERGENCE": "Repeated transfers from multiple unrelated senders into the same non-merchant individual account indicate possible coordination (not proven ownership).",
    "DELAYED_ONWARD_TRANSFER": "Holding funds for 1–7 days before forwarding 82%–105% across banks mimics layering designed to evade minute-level rules.",
    "RAPID_ONWARD_TRANSFER": "Forwarding received funds within minutes leaves minimal dwell time, typical of pass-through mule accounts used to obscure money trails.",
    "CIRCULAR_TRANSFER_PATTERN": "Directed money loops across banks often indicate wash-trading, artificial volume, or attempts to break audit trails.",
    "MULTI_HOP_LAYERING_CHAIN": "Multi-bank sequential hops dilute traceability across institutional silos where no single bank sees the full path.",
    "UNUSUAL_TRANSACTION_FREQUENCY": "Sharp transaction bursts in a short window can signal coordinated mule activation or automated script transfers.",
    "HIGH_COUNTERPARTY_DIVERSITY": "Broad counterparty fan-out combined with high outflow ratio separates non-merchant relay hubs from normal personal accounts.",
    "SUSPICIOUS_NETWORK_CONNECTION": "Direct qualifying transfers into identified mule hubs or rings increase propagation risk and warrant closer counterparty review.",
    "SYMMETRIC_CROSS_BANK_RELAY": "Near-equal total inflows and outflows routed mostly across external banks indicate an intermediary relay profile.",
    "STRUCTURED_AMOUNT_BAND": "Repeated transfers clustering just beneath reporting thresholds may represent split-transfer structuring.",
    "HIGH_VALUE_CROSS_BANK": "Outlier high-value inter-bank transfers merit additional source-of-funds review when paired with other signals.",
    "UNVERIFIED_KYC": "Incomplete KYC alongside elevated network risk increases compliance exposure.",
    "NEW_ACCOUNT_ACTIVITY": "Newly opened accounts immediately handling rapid cross-bank flows warrant onboarding verification.",
    "ML_ANOMALY_OUTLIER": "Unsupervised Isolation Forest detected multivariate feature deviation relative to baseline accounts.",
    "MERCHANT_PROTECTED_PROFILE": "Legitimate merchants process many retail inflows with low pass-through behavior — high volume alone is not suspicious.",
}

CORE_SIGNALS = [
    ("MULTIPLE_SOURCE_COLLECTION", "Multiple-source collection"),
    ("PARTIAL_FUND_DISTRIBUTION", "Partial fund distribution"),
    ("COMMON_DESTINATION_CONVERGENCE", "Common destination convergence"),
    ("DELAYED_ONWARD_TRANSFER", "Delayed onward transfer (1–7d)"),
    ("RAPID_ONWARD_TRANSFER", "Rapid onward transfers"),
    ("CIRCULAR_TRANSFER_PATTERN", "Circular transaction pattern"),
    ("MULTI_HOP_LAYERING_CHAIN", "Multi-hop layering chain"),
    ("UNUSUAL_TRANSACTION_FREQUENCY", "Unusual transaction frequency"),
    ("HIGH_COUNTERPARTY_DIVERSITY", "High counterparty diversity"),
    ("SUSPICIOUS_NETWORK_CONNECTION", "Suspicious network connection"),
]


def _build_explanation(conn: sqlite3.Connection, account_id: str, alert_id: Optional[str] = None) -> Dict[str, Any]:
    acct = conn.execute(
        """
        SELECT a.*, b.bank_name FROM accounts a
        LEFT JOIN banks b ON b.bank_code = a.bank_code
        WHERE a.account_id = ?
        """,
        (account_id,),
    ).fetchone()
    if not acct:
        raise HTTPException(status_code=404, detail=f"Account {account_id} not found")

    reasons = _parse_json_list(acct["reason_codes"])
    triggered_codes = {r.get("code") for r in reasons}
    latest_run = conn.execute("SELECT * FROM detection_runs ORDER BY executed_at DESC LIMIT 1").fetchone()
    med_thr = float(latest_run["medium_threshold"]) if latest_run and latest_run["medium_threshold"] else 38.0
    high_thr = float(latest_run["high_threshold"]) if latest_run and latest_run["high_threshold"] else 68.0
    engine_ver = latest_run["engine_version"] if latest_run and latest_run["engine_version"] else ENGINE_VERSION

    # Gather ACTUAL contributing transactions from SQLite (prefer alert evidence_tx_ids!)
    ev_ids_from_alert: List[str] = []
    if alert_id:
        al_row = conn.execute("SELECT evidence_tx_ids FROM alerts WHERE alert_id = ?", (alert_id,)).fetchone()
        if al_row:
            ev_ids_from_alert = [str(x) for x in _parse_json_list(al_row["evidence_tx_ids"])]
    if ev_ids_from_alert:
        ph = ",".join("?" for _ in ev_ids_from_alert)
        tx_rows = conn.execute(
            f"""
            SELECT transaction_id, sender_account, receiver_account, sender_bank, receiver_bank,
                   amount, timestamp, status, tx_type, channel
            FROM transactions
            WHERE transaction_id IN ({ph})
            ORDER BY timestamp DESC
            LIMIT 14
            """,
            tuple(ev_ids_from_alert),
        ).fetchall()
    else:
        tx_rows = conn.execute(
            """
            SELECT transaction_id, sender_account, receiver_account, sender_bank, receiver_bank,
                   amount, timestamp, status, tx_type, channel
            FROM transactions
            WHERE sender_account = ? OR receiver_account = ?
            ORDER BY CASE WHEN status = 'flagged' THEN 0 ELSE 1 END, timestamp DESC
            LIMIT 14
            """,
            (account_id, account_id),
        ).fetchall()

    evidence_txs = []
    for t in tx_rows:
        feat = "Flagged network link" if t["status"] == "flagged" else (
            "Cross-bank transfer" if t["sender_bank"] != t["receiver_bank"] else "Account transfer"
        )
        if t["tx_type"] == "circular":
            feat = "CIRCULAR_TRANSFER_PATTERN"
        elif t["tx_type"] == "collection":
            feat = "MULTIPLE_SOURCE_COLLECTION"
        elif t["tx_type"] == "layering":
            feat = "RAPID_ONWARD_TRANSFER"
        evidence_txs.append({
            "transaction_id": t["transaction_id"],
            "timestamp": t["timestamp"],
            "amount": float(t["amount"]),
            "sender_account": t["sender_account"],
            "receiver_account": t["receiver_account"],
            "sender_bank": t["sender_bank"],
            "receiver_bank": t["receiver_bank"],
            "status": t["status"],
            "relevant_feature": feat,
        })

    # Plain-English summary generated deterministically from real triggered codes
    if not acct["is_flagged"]:
        summary = f"This account ({acct['account_id']}) is currently classified as Low Risk ({acct['risk_score']:.1f}/100). No suspicious network threshold was exceeded."
    else:
        phrases = []
        if "MULTIPLE_SOURCE_COLLECTION" in triggered_codes:
            phrases.append("received funds from multiple unrelated accounts and transferred a substantial portion onward shortly afterwards")
        if "PARTIAL_FUND_DISTRIBUTION" in triggered_codes:
            phrases.append("split a large incoming credit into multiple partial cross-bank transfers within 72 hours")
        if "COMMON_DESTINATION_CONVERGENCE" in triggered_codes:
            phrases.append("received repeated cross-bank transfers from multiple distinct senders into a non-merchant account")
        if "DELAYED_ONWARD_TRANSFER" in triggered_codes:
            phrases.append("held incoming funds for 1–7 days before forwarding most of the value across banks")
        if "CIRCULAR_TRANSFER_PATTERN" in triggered_codes:
            phrases.append("participated in a directed circular money loop across connected accounts")
        if "RAPID_ONWARD_TRANSFER" in triggered_codes:
            phrases.append("rapidly forwarded incoming funds outward with minimal dwell time")
        if "MULTI_HOP_LAYERING_CHAIN" in triggered_codes:
            phrases.append("was embedded in a multi-hop cross-bank transfer chain")
        if "SUSPICIOUS_NETWORK_CONNECTION" in triggered_codes:
            phrases.append("transacted directly with identified elevated-risk hubs")
        if "UNUSUAL_TRANSACTION_FREQUENCY" in triggered_codes:
            phrases.append("showed unusual short-window transaction bursts")
        joined = "; and ".join(phrases[:3]) if phrases else "exceeded combined graph-rule and anomaly thresholds"
        summary = f"This account was flagged because it {joined}."

    signals = [
        {"code": code, "label": label, "triggered": code in triggered_codes}
        for code, label in CORE_SIGNALS
    ]
    why_matters = [
        {
            "code": r.get("code"),
            "label": r.get("label"),
            "detail": r.get("detail"),
            "weight": r.get("weight", 0.0),
            "severity": r.get("severity", "medium"),
            "why_it_matters": WHY_IT_MATTERS.get(r.get("code", ""), "Indicator contributed to the overall simulated risk score."),
            "formula": RULE_FORMULAS.get(r.get("code", ""), {}).get("formula", "Rule-based contextual weight"),
            "recommended_check": RULE_FORMULAS.get(r.get("code", ""), {}).get("recommended_check", "Review transaction history and counterparty relationship."),
        }
        for r in reasons
    ]

    ml_sc = float(acct["ml_score"]) if "ml_score" in acct.keys() and acct["ml_score"] is not None else 0.0
    combined_sc = round(SCORE_BLEND["rule_weight"] * float(acct["rule_score"]) + SCORE_BLEND["ml_weight"] * ml_sc, 2)

    return {
        "alert_id": alert_id,
        "account_id": acct["account_id"],
        "account_key": acct["account_key"] if "account_key" in acct.keys() else f"{acct['bank_code']}::{acct['account_id']}",
        "account_name": acct["account_name"],
        "bank_code": acct["bank_code"],
        "bank_name": acct["bank_name"],
        "risk_score": float(acct["risk_score"]),
        "rule_score": float(acct["rule_score"]),
        "ml_score": ml_sc,
        "combined_score": combined_sc,
        "anomaly_score": float(acct["anomaly_score"]),
        "score_formula": f"{int(SCORE_BLEND['rule_weight']*100)}% Rules + {int(SCORE_BLEND['ml_weight']*100)}% Supervised ML (display only; alert score uses rules + Isolation Forest unless combined mode is selected)",
        "risk_category": acct["risk_category"],
        "cluster_id": acct["cluster_id"],
        "engine_version": engine_ver,
        "thresholds": {"medium_risk": med_thr, "high_risk": high_thr},
        "why_flagged_summary": summary,
        "detection_signals": signals,
        "feature_contributions": why_matters,
        "evidence_transactions": evidence_txs,
        "recommended_checks": [w["recommended_check"] for w in why_matters[:4]] or ["No follow-up action required at current risk tier."],
        "limitations": f"{DISCLAIMER_TEXT} Further investigation is required.",
    }


@app.get("/api/alerts/{alert_id}/explain")
def explain_alert(alert_id: str) -> Dict[str, Any]:
    with db_session() as conn:
        al = conn.execute("SELECT alert_id, account_id FROM alerts WHERE alert_id = ?", (alert_id,)).fetchone()
        if not al:
            raise HTTPException(status_code=404, detail=f"Alert {alert_id} not found")
        return _build_explanation(conn, al["account_id"], alert_id=al["alert_id"])


@app.get("/api/accounts/{account_id}/explain")
def explain_account(account_id: str) -> Dict[str, Any]:
    with db_session() as conn:
        al = conn.execute("SELECT alert_id FROM alerts WHERE account_id = ? LIMIT 1", (account_id,)).fetchone()
        return _build_explanation(conn, account_id, alert_id=al["alert_id"] if al else None)


@app.get("/api/analytics/banks")
def get_bank_comparison(
    date_filter: Optional[str] = Query(default="all"),
    start_date: Optional[str] = Query(default=None),
    end_date: Optional[str] = Query(default=None),
    account_type: Optional[str] = Query(default="all"),
) -> Dict[str, Any]:
    """Compare all fictional banks strictly from stored records (separating volume from risk)."""
    tx_clauses, tx_params, resolved, _, _ = _build_tx_time_clauses(date_filter, start_date, end_date, "t")
    tx_where = f"WHERE {' AND '.join(tx_clauses)}" if tx_clauses else ""

    with db_session() as conn:
        banks = [dict(r) for r in conn.execute("SELECT * FROM banks ORDER BY bank_code").fetchall()]
        accts_all = [dict(r) for r in conn.execute("SELECT account_id, bank_code, account_type, risk_category, is_flagged FROM accounts").fetchall()]
        if account_type and account_type != "all":
            valid_accts = {a["account_id"] for a in accts_all if a["account_type"] == account_type}
        else:
            valid_accts = {a["account_id"] for a in accts_all}

        tx_rows = conn.execute(
            f"SELECT sender_account, receiver_account, sender_bank, receiver_bank, amount, timestamp FROM transactions t {tx_where}",
            tx_params,
        ).fetchall()
        alerts_by_bank = {
            r["bank_code"]: int(r["cnt"])
            for r in conn.execute("SELECT a.bank_code, COUNT(*) AS cnt FROM alerts al JOIN accounts a ON a.account_id = al.account_id GROUP BY a.bank_code").fetchall()
        }
        cases_by_bank = {
            r["bank_code"]: int(r["cnt"])
            for r in conn.execute("SELECT a.bank_code, COUNT(*) AS cnt FROM investigation_cases c JOIN accounts a ON a.account_id = c.account_id WHERE c.status IN ('open','under_review','escalated') GROUP BY a.bank_code").fetchall()
        }

    stats: Dict[str, Dict[str, Any]] = {}
    for b in banks:
        bc = b["bank_code"]
        b_accts = [a for a in accts_all if a["bank_code"] == bc and a["account_id"] in valid_accts]
        stats[bc] = {
            "bank_code": bc,
            "bank_name": b["bank_name"],
            "color": b["color"],
            "total_accounts": len(b_accts),
            "high_risk_accounts": sum(1 for a in b_accts if a["risk_category"] == "High Risk"),
            "alerts_count": alerts_by_bank.get(bc, 0),
            "open_cases": cases_by_bank.get(bc, 0),
            "total_transactions": 0,
            "total_transferred": 0.0,
            "incoming_value": 0.0,
            "outgoing_value": 0.0,
            "interbank_volume": 0.0,
            "avg_transaction_value": 0.0,
        }

    weekly_map: Dict[str, Dict[str, Any]] = {}
    for r in tx_rows:
        if account_type and account_type != "all":
            if r["sender_account"] not in valid_accts and r["receiver_account"] not in valid_accts:
                continue
        amt = float(r["amount"])
        sb, rb = r["sender_bank"], r["receiver_bank"]
        is_ib = sb != rb
        dt_ist = parse_to_ist(r["timestamp"])
        wk = f"{dt_ist.isocalendar()[0]}-W{dt_ist.isocalendar()[1]:02d}" if dt_ist else None

        if sb in stats:
            stats[sb]["total_transactions"] += 1
            stats[sb]["total_transferred"] += amt
            stats[sb]["outgoing_value"] += amt
            if is_ib:
                stats[sb]["interbank_volume"] += amt
        if rb in stats and rb != sb:
            stats[rb]["total_transactions"] += 1
            stats[rb]["total_transferred"] += amt
            stats[rb]["incoming_value"] += amt
            if is_ib:
                stats[rb]["interbank_volume"] += amt
        elif rb in stats:
            stats[rb]["incoming_value"] += amt

        if wk:
            wb = weekly_map.setdefault(wk, {"week": wk, **{b["bank_code"]: 0.0 for b in banks}})
            if sb in wb:
                wb[sb] = round(wb[sb] + amt, 2)
            if rb in wb and rb != sb:
                wb[rb] = round(wb[rb] + amt, 2)

    result_list = []
    for s in stats.values():
        s["total_transferred"] = round(s["total_transferred"], 2)
        s["incoming_value"] = round(s["incoming_value"], 2)
        s["outgoing_value"] = round(s["outgoing_value"], 2)
        s["interbank_volume"] = round(s["interbank_volume"], 2)
        s["avg_transaction_value"] = round(s["total_transferred"] / s["total_transactions"], 2) if s["total_transactions"] else 0.0
        result_list.append(s)

    result_list.sort(key=lambda x: -x["total_transferred"])
    return {
        "preset": resolved,
        "account_type": account_type,
        "banks": result_list,
        "weekly_by_bank": [weekly_map[k] for k in sorted(weekly_map.keys())],
        "note": "A bank with more transactions is not automatically more suspicious. Activity volume and detected alerts are reported separately.",
    }


@app.get("/api/cases/{case_id}")
def get_case_detail(case_id: str) -> Dict[str, Any]:
    with db_session() as conn:
        c = conn.execute(
            """
            SELECT c.*, a.account_name, a.bank_code, a.risk_score, a.risk_category, a.cluster_id
            FROM investigation_cases c
            JOIN accounts a ON a.account_id = c.account_id
            WHERE c.case_id = ?
            """,
            (case_id,),
        ).fetchone()
        if not c:
            raise HTTPException(status_code=404, detail=f"Case {case_id} not found")
        notes = [dict(r) for r in conn.execute("SELECT * FROM investigation_notes WHERE case_id = ? ORDER BY created_at DESC", (case_id,)).fetchall()]
        activities = [dict(r) for r in conn.execute("SELECT * FROM case_activity_log WHERE case_id = ? ORDER BY created_at DESC", (case_id,)).fetchall()]
        txs = [
            dict(r)
            for r in conn.execute(
                "SELECT * FROM transactions WHERE sender_account = ? OR receiver_account = ? ORDER BY timestamp DESC LIMIT 25",
                (c["account_id"], c["account_id"]),
            ).fetchall()
        ]
        connected = [
            dict(r)
            for r in conn.execute(
                """
                SELECT DISTINCT a.account_id, a.account_name, a.bank_code, a.risk_category, a.risk_score
                FROM transactions t
                JOIN accounts a ON a.account_id = CASE WHEN t.sender_account = ? THEN t.receiver_account ELSE t.sender_account END
                WHERE t.sender_account = ? OR t.receiver_account = ?
                LIMIT 20
                """,
                (c["account_id"], c["account_id"], c["account_id"]),
            ).fetchall()
        ]
    return {
        **dict(c),
        "related_transactions": _parse_json_list(c["related_transactions"]),
        "notes_list": notes,
        "activity_log": activities,
        "account_transactions": txs,
        "connected_accounts": connected,
    }


@app.post("/api/cases/{case_id}/notes")
def add_case_note(case_id: str, payload: CaseNoteRequest) -> Dict[str, Any]:
    now_iso = now_utc_iso()
    note_id = f"NOTE-{uuid.uuid4().hex[:6].upper()}"
    act_id = f"ACT-{uuid.uuid4().hex[:6].upper()}"
    with db_session() as conn:
        exists = conn.execute("SELECT 1 FROM investigation_cases WHERE case_id = ?", (case_id,)).fetchone()
        if not exists:
            raise HTTPException(status_code=404, detail=f"Case {case_id} not found")
        conn.execute(
            "INSERT INTO investigation_notes (note_id, case_id, author, note_text, created_at) VALUES (?, ?, ?, ?, ?)",
            (note_id, case_id, payload.author, payload.note_text.strip(), now_iso),
        )
        conn.execute(
            "INSERT INTO case_activity_log (activity_id, case_id, actor, action, details, previous_value, new_value, created_at) VALUES (?, ?, ?, 'note_added', ?, ?, ?, ?)",
            (act_id, case_id, payload.author, payload.note_text.strip()[:160], "", payload.note_text.strip()[:80], now_iso),
        )
        conn.execute("UPDATE investigation_cases SET updated_at = ? WHERE case_id = ?", (now_iso, case_id))
    return {"note_id": note_id, "case_id": case_id, "author": payload.author, "note_text": payload.note_text.strip(), "created_at": now_iso}


@app.patch("/api/cases/{case_id}")
def update_case(case_id: str, payload: CaseUpdateRequest) -> Dict[str, Any]:
    now_iso = now_utc_iso()
    with db_session() as conn:
        existing = conn.execute("SELECT * FROM investigation_cases WHERE case_id = ?", (case_id,)).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail=f"Case {case_id} not found.")

        new_status = payload.status if payload.status is not None else existing["status"]
        new_inv = payload.assigned_investigator if payload.assigned_investigator is not None else existing["assigned_investigator"]
        new_notes = payload.notes if payload.notes is not None else existing["notes"]
        new_txs = json.dumps(payload.related_transactions) if payload.related_transactions is not None else existing["related_transactions"]
        new_rev = payload.amount_under_review if payload.amount_under_review is not None else existing["amount_under_review"]
        new_traced = payload.amount_traced if payload.amount_traced is not None else existing["amount_traced"]
        new_frozen = payload.simulated_amount_frozen if payload.simulated_amount_frozen is not None else existing["simulated_amount_frozen"]
        new_rec = payload.simulated_amount_recovered if payload.simulated_amount_recovered is not None else existing["simulated_amount_recovered"]

        conn.execute(
            """
            UPDATE investigation_cases
            SET assigned_investigator = ?, notes = ?, status = ?, related_transactions = ?,
                amount_under_review = ?, amount_traced = ?, simulated_amount_frozen = ?,
                simulated_amount_recovered = ?, updated_at = ?
            WHERE case_id = ?
            """,
            (new_inv, new_notes, new_status, new_txs, new_rev, new_traced, new_frozen, new_rec, now_iso, case_id),
        )
        conn.execute(
            "UPDATE accounts SET investigation_status = ? WHERE account_id = ?",
            (new_status, existing["account_id"]),
        )
        def _log_audit(action: str, prev_v: str, new_v: str, detail: str) -> None:
            conn.execute(
                "INSERT INTO case_activity_log (activity_id, case_id, actor, action, details, previous_value, new_value, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (f"ACT-{uuid.uuid4().hex[:6].upper()}", case_id, new_inv, action, detail, prev_v, new_v, now_iso),
            )

        if new_inv != existing["assigned_investigator"]:
            _log_audit("case_assigned", str(existing["assigned_investigator"]), str(new_inv), f"Reassigned investigator to {new_inv}")
        if new_status != existing["status"]:
            act_name = (
                "case_escalated" if new_status == "escalated"
                else "case_resolved" if new_status == "resolved"
                else "case_dismissed" if new_status == "dismissed"
                else "status_changed"
            )
            _log_audit(act_name, str(existing["status"]), str(new_status), f"Status changed from {existing['status']} to {new_status}")
        if new_txs != existing["related_transactions"]:
            _log_audit("evidence_updated", f"{len(_parse_json_list(existing['related_transactions']))} txns", f"{len(_parse_json_list(new_txs))} txns", "Updated linked evidence transaction list")
        outcome_changes = []
        if float(new_frozen) != float(existing["simulated_amount_frozen"]):
            outcome_changes.append(f"sim_frozen: ₹{existing['simulated_amount_frozen']:,.0f} → ₹{float(new_frozen):,.0f}")
        if float(new_rec) != float(existing["simulated_amount_recovered"]):
            outcome_changes.append(f"sim_recovered: ₹{existing['simulated_amount_recovered']:,.0f} → ₹{float(new_rec):,.0f}")
        if float(new_traced) != float(existing["amount_traced"]):
            outcome_changes.append(f"traced: ₹{existing['amount_traced']:,.0f} → ₹{float(new_traced):,.0f}")
        if float(new_rev) != float(existing["amount_under_review"]):
            outcome_changes.append(f"under_review: ₹{existing['amount_under_review']:,.0f} → ₹{float(new_rev):,.0f}")
        if outcome_changes:
            _log_audit("simulated_outcome_recorded", f"rev={existing['amount_under_review']}, frozen={existing['simulated_amount_frozen']}, rec={existing['simulated_amount_recovered']}", f"rev={new_rev}, frozen={new_frozen}, rec={new_rec}", "; ".join(outcome_changes))
        row = conn.execute("SELECT * FROM investigation_cases WHERE case_id = ?", (case_id,)).fetchone()
    return {**dict(row), "related_transactions": _parse_json_list(row["related_transactions"])}


@app.delete("/api/cases/{case_id}")
def delete_case(case_id: str) -> Dict[str, Any]:
    with db_session() as conn:
        row = conn.execute("SELECT account_id FROM investigation_cases WHERE case_id = ?", (case_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail=f"Case {case_id} not found.")
        conn.execute("DELETE FROM investigation_cases WHERE case_id = ?", (case_id,))
        remaining = conn.execute("SELECT status FROM investigation_cases WHERE account_id = ? ORDER BY updated_at DESC LIMIT 1", (row["account_id"],)).fetchone()
        conn.execute(
            "UPDATE accounts SET investigation_status = ? WHERE account_id = ?",
            (remaining["status"] if remaining else "none", row["account_id"]),
        )
    return {"deleted": case_id}


# --- Scenario Lab ---

@app.get("/api/scenarios")
def get_scenarios() -> Dict[str, Any]:
    with db_session() as conn:
        return {"items": list_scenarios_with_status(conn)}


@app.post("/api/scenarios/{scenario_key}/run")
def run_scenario_endpoint(scenario_key: str, payload: Optional[ScenarioRunRequest] = None) -> Dict[str, Any]:
    req = payload or ScenarioRunRequest()
    with db_session() as conn:
        try:
            return execute_scenario(conn, scenario_key, allow_duplicate=req.allow_duplicate)
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc))
        except FileExistsError as exc:
            raise HTTPException(status_code=409, detail=str(exc))


@app.delete("/api/scenarios/{scenario_tag}")
def reset_scenario_endpoint(scenario_tag: str) -> Dict[str, Any]:
    with db_session() as conn:
        try:
            return reset_scenario(conn, scenario_tag)
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc))


# --- Dataset Imports & History ---

@app.get("/api/imports")
def get_import_history() -> Dict[str, Any]:
    with db_session() as conn:
        rows = conn.execute("SELECT * FROM dataset_imports ORDER BY imported_at DESC").fetchall()
        sources = _data_source_summary(conn)
    return {
        "items": [{**dict(r), "rejection_reasons": _parse_json_dict(r["rejection_reasons"])} for r in rows],
        "data_sources": sources,
    }


@app.post("/api/imports/ibm-amlsim")
def trigger_ibm_amlsim_import(payload: Optional[ImportIbmRequest] = None) -> Dict[str, Any]:
    req = payload or ImportIbmRequest()
    with db_session() as conn:
        try:
            summary = import_ibm_amlsim_sample(
                conn,
                max_transactions=req.max_transactions,
                target_fraud_accounts=req.target_fraud_accounts,
                scale_to_inr=req.scale_to_inr,
            )
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        det = run_detection(conn, use_isolation_forest=True) if req.auto_detect else None
    return {"status": "imported", "import": summary, "detection": det}


# --- Reports ---

@app.get("/api/accounts/{account_id}/intelligence")
def get_account_intelligence(account_id: str) -> Dict[str, Any]:
    """Return New Counterparty Analysis, Delayed Transfer Analysis (6 buckets), and 7/30/90d Baselines."""
    with db_session() as conn:
        acct = conn.execute(
            "SELECT account_id, account_name, bank_code, account_type, risk_score, risk_category FROM accounts WHERE account_id = ?",
            (account_id,),
        ).fetchone()
        if not acct:
            raise HTTPException(status_code=404, detail=f"Account {account_id} not found")
        tx_rows = [
            dict(r)
            for r in conn.execute(
                """
                SELECT transaction_id, sender_account, receiver_account, sender_bank, receiver_bank,
                       amount, timestamp, status, channel, tx_type
                FROM transactions
                WHERE sender_account = ? OR receiver_account = ?
                ORDER BY timestamp ASC
                """,
                (account_id, account_id),
            ).fetchall()
        ]
        flagged_set = {
            r["account_id"]
            for r in conn.execute("SELECT account_id FROM accounts WHERE is_flagged = 1").fetchall()
        }

    a_type = str(acct["account_type"])
    return {
        "account_id": account_id,
        "account_type": a_type,
        "delayed_transfers": analyze_delayed_transfers_for_account(account_id, tx_rows, account_type=a_type),
        "new_counterparties": analyze_new_counterparties(account_id, tx_rows, account_type=a_type, flagged_accounts=flagged_set),
        "historical_baselines": compute_historical_baselines(account_id, tx_rows, account_type=a_type),
    }


@app.get("/api/network/coordination")
def get_network_coordination() -> Dict[str, Any]:
    """Return coordinated groups, common destinations, and delayed multi-day network links."""
    with db_session() as conn:
        return detect_coordinated_networks(conn)


@app.get("/api/network/playback")
def get_network_playback(
    cluster_id: Optional[str] = Query(default=None),
    account_id: Optional[str] = Query(default=None),
    date_filter: Optional[str] = Query(default="all"),
    start_date: Optional[str] = Query(default=None),
    end_date: Optional[str] = Query(default=None),
    limit: int = Query(default=80, ge=5, le=160),
) -> Dict[str, Any]:
    """Return chronologically ordered transactions for Network Playback (v5.0).

    Supports date filtering, hop distance from starting account, and honest
    pooled/uncertain fund attribution labels.
    """
    t_clauses, t_params, resolved, _, _ = _build_tx_time_clauses(date_filter, start_date, end_date, "transactions")
    extra_sql = (" AND " + " AND ".join(t_clauses)) if t_clauses else ""

    with db_session() as conn:
        member_ids: Set[str] = set()
        scope_label = ""
        seed_account: Optional[str] = account_id
        if cluster_id:
            cl = conn.execute("SELECT cluster_id, cluster_name, member_accounts FROM clusters WHERE cluster_id = ?", (cluster_id,)).fetchone()
            if not cl:
                raise HTTPException(status_code=404, detail=f"Cluster {cluster_id} not found")
            member_ids = set(_parse_json_list(cl["member_accounts"]))
            seed_account = sorted(member_ids)[0] if member_ids else None
            scope_label = f"{cl['cluster_id']} — {cl['cluster_name']}"
        elif account_id:
            acct = conn.execute("SELECT account_id, account_name FROM accounts WHERE account_id = ?", (account_id,)).fetchone()
            if not acct:
                raise HTTPException(status_code=404, detail=f"Account {account_id} not found")
            member_ids.add(account_id)
            # Include 1-hop neighbors for meaningful playback
            nbs = conn.execute(
                """
                SELECT DISTINCT receiver_account AS aid FROM transactions WHERE sender_account = ?
                UNION
                SELECT DISTINCT sender_account AS aid FROM transactions WHERE receiver_account = ?
                LIMIT 18
                """,
                (account_id, account_id),
            ).fetchall()
            for r in nbs:
                member_ids.add(r["aid"])
            scope_label = f"{acct['account_id']} — {acct['account_name']} (1-hop network)"
        else:
            cl = conn.execute("SELECT cluster_id, cluster_name, member_accounts FROM clusters ORDER BY avg_risk_score DESC LIMIT 1").fetchone()
            if cl:
                cluster_id = cl["cluster_id"]
                member_ids = set(_parse_json_list(cl["member_accounts"]))
                seed_account = sorted(member_ids)[0] if member_ids else None
                scope_label = f"{cl['cluster_id']} — {cl['cluster_name']}"

        if not member_ids:
            return {"scope": "Empty", "cluster_id": cluster_id, "account_id": account_id, "date_filter": resolved, "nodes": [], "steps": [], "disclaimer": OWNERSHIP_DISTINCTION_NOTICE}

        ph = ",".join("?" for _ in member_ids)
        id_tup = tuple(member_ids)
        node_rows = conn.execute(
            f"""
            SELECT account_id, account_name, bank_code, account_type, risk_score, risk_category, cluster_id
            FROM accounts WHERE account_id IN ({ph})
            """,
            id_tup,
        ).fetchall()
        tx_rows = conn.execute(
            f"""
            SELECT transaction_id, sender_account, receiver_account, sender_bank, receiver_bank,
                   amount, timestamp, status, tx_type, channel
            FROM transactions
            WHERE sender_account IN ({ph}) AND receiver_account IN ({ph}) {extra_sql}
            ORDER BY timestamp ASC
            LIMIT ?
            """,
            id_tup + id_tup + tuple(t_params) + (limit,),
        ).fetchall()

        # BFS hop distances from seed_account
        hop_dist: Dict[str, int] = {seed_account: 0} if seed_account else {}
        adj: Dict[str, Set[str]] = defaultdict(set)
        for r in tx_rows:
            adj[r["sender_account"]].add(r["receiver_account"])
            adj[r["receiver_account"]].add(r["sender_account"])
        if seed_account:
            queue = [seed_account]
            while queue:
                cur = queue.pop(0)
                for nb in adj.get(cur, set()):
                    if nb not in hop_dist:
                        hop_dist[nb] = hop_dist[cur] + 1
                        queue.append(nb)

        in_counts_by_acct: Dict[str, int] = defaultdict(int)
        prev_ts: Optional[datetime] = None
        steps: List[Dict[str, Any]] = []
        for idx, r in enumerate(tx_rows, start=1):
            cur_dt = parse_to_ist(r["timestamp"])
            elapsed_sec = int((cur_dt - prev_ts).total_seconds()) if (cur_dt and prev_ts) else 0
            prev_ts = cur_dt
            is_pooled = in_counts_by_acct[r["sender_account"]] >= 2 or (r["tx_type"] in ("collection", "layering") and in_counts_by_acct[r["sender_account"]] >= 1)
            in_counts_by_acct[r["receiver_account"]] += 1
            h_from_seed = hop_dist.get(r["receiver_account"], hop_dist.get(r["sender_account"], 0))
            steps.append({
                "step": idx,
                "transaction_id": r["transaction_id"],
                "sender_account": r["sender_account"],
                "receiver_account": r["receiver_account"],
                "sender_bank": r["sender_bank"],
                "receiver_bank": r["receiver_bank"],
                "amount": float(r["amount"]),
                "timestamp": r["timestamp"],
                "timestamp_ist": cur_dt.strftime("%Y-%m-%d %H:%M:%S IST") if cur_dt else r["timestamp"],
                "hop_distance": h_from_seed,
                "status": r["status"],
                "tx_type": r["tx_type"],
                "channel": r["channel"],
                "is_cross_bank": r["sender_bank"] != r["receiver_bank"],
                "is_flagged": r["status"] == "flagged",
                "elapsed_since_prev_sec": elapsed_sec,
                "attribution_type": "possible_flow_relationship" if is_pooled else "direct_match",
                "attribution_note": (
                    "Possible Flow Relationship: pooled funds detected at sender — precise rupee attribution is uncertain."
                    if is_pooled
                    else "Single recorded transfer edge — direct transaction match."
                ),
            })

    return {
        "scope": scope_label,
        "cluster_id": cluster_id,
        "account_id": account_id,
        "seed_account": seed_account,
        "date_filter": resolved,
        "nodes": [dict(r) for r in node_rows],
        "steps": steps,
        "total_steps": len(steps),
        "disclaimer": (
            "Chronological replay uses actual stored timestamps (displayed in IST). Pooled outgoing hops are labelled "
            "'Possible Flow Relationship'. " + OWNERSHIP_DISTINCTION_NOTICE
        ),
    }


@app.get("/api/demo/guided")
def get_guided_investigation_demo() -> Dict[str, Any]:
    """Read-only deterministic Guided Investigation Demo (Phase 4B).

    NEVER writes to or overwrites existing database records. Returns:
      1. One suspicious multi-bank network example walked through:
         alert -> evidence -> account -> network -> explanation -> investigation
      2. One legitimate high-volume merchant example proving false-positive protection.
    """
    with db_session() as conn:
        # Prefer a deterministic flagged multi-hop or circular account inside a cluster
        alert_row = conn.execute(
            """
            SELECT al.alert_id, al.account_id, al.cluster_id, al.risk_score, al.risk_category,
                   al.primary_reason, al.reason_codes, al.evidence_tx_ids,
                   a.account_name, a.bank_code, a.account_type, a.dataset_source, a.opening_balance
            FROM alerts al
            JOIN accounts a ON a.account_id = al.account_id
            WHERE al.cluster_id IS NOT NULL AND a.dataset_source = 'demo_generated'
            ORDER BY al.risk_score DESC, al.account_id ASC
            LIMIT 1
            """
        ).fetchone()
        if not alert_row:
            alert_row = conn.execute(
                """
                SELECT al.alert_id, al.account_id, al.cluster_id, al.risk_score, al.risk_category,
                       al.primary_reason, al.reason_codes, al.evidence_tx_ids,
                       a.account_name, a.bank_code, a.account_type, a.dataset_source, a.opening_balance
                FROM alerts al
                JOIN accounts a ON a.account_id = al.account_id
                ORDER BY al.risk_score DESC, al.account_id ASC
                LIMIT 1
                """
            ).fetchone()

        if not alert_row:
            raise HTTPException(status_code=404, detail="No flagged alert available for guided demo. Run detection first.")

        aid = alert_row["account_id"]
        fin = _calculate_account_financials(conn, aid, float(alert_row["opening_balance"] or 0.0))
        explanation = _build_explanation(conn, aid, alert_id=alert_row["alert_id"])
        cluster_row = (
            dict(conn.execute("SELECT * FROM clusters WHERE cluster_id = ?", (alert_row["cluster_id"],)).fetchone())
            if alert_row["cluster_id"]
            else None
        )
        if cluster_row:
            cluster_row["banks_involved"] = _parse_json_list(cluster_row["banks_involved"])
            cluster_row["member_accounts"] = _parse_json_list(cluster_row["member_accounts"])

        # Legitimate high-volume merchant counter-example (proving false-positive protection)
        merchant_row = conn.execute(
            """
            SELECT a.account_id, a.account_name, a.bank_code, a.account_type, a.risk_score,
                   a.risk_category, a.is_flagged, a.reason_codes,
                   COUNT(t.transaction_id) AS tx_count,
                   ROUND(COALESCE(SUM(CASE WHEN t.receiver_account = a.account_id THEN t.amount ELSE 0 END), 0), 2) AS total_in
            FROM accounts a
            LEFT JOIN transactions t ON t.receiver_account = a.account_id OR t.sender_account = a.account_id
            WHERE a.account_type = 'merchant' AND a.is_flagged = 0
            GROUP BY a.account_id
            ORDER BY tx_count DESC
            LIMIT 1
            """
        ).fetchone()

        env_banks = int(conn.execute("SELECT COUNT(*) FROM banks").fetchone()[0])
        env_accts = int(conn.execute("SELECT COUNT(*) FROM accounts").fetchone()[0])
        env_txs = int(conn.execute("SELECT COUNT(*) FROM transactions").fetchone()[0])
        existing_case = conn.execute(
            "SELECT case_id, status FROM investigation_cases WHERE account_id = ? ORDER BY updated_at DESC LIMIT 1",
            (aid,),
        ).fetchone()

    merchant_example = None
    if merchant_row:
        merchant_example = {
            "account_id": merchant_row["account_id"],
            "account_name": merchant_row["account_name"],
            "bank_code": merchant_row["bank_code"],
            "risk_score": float(merchant_row["risk_score"]),
            "risk_category": merchant_row["risk_category"],
            "is_flagged": bool(merchant_row["is_flagged"]),
            "tx_count": int(merchant_row["tx_count"] or 0),
            "total_inflow": float(merchant_row["total_in"] or 0.0),
            "reason_codes": _parse_json_list(merchant_row["reason_codes"]),
            "protection_note": (
                "Despite high transaction count and rupee inflow, this merchant is NOT flagged because "
                "high volume alone is never sufficient evidence of suspicious activity."
            ),
        }

    return {
        "mode": "read_only_non_destructive",
        "data_label": "DEMO / SYNTHETIC EXAMPLE — NO EXISTING DATA MODIFIED",
        "alert": {
            "alert_id": alert_row["alert_id"],
            "account_id": aid,
            "account_name": alert_row["account_name"],
            "bank_code": alert_row["bank_code"],
            "account_type": alert_row["account_type"],
            "cluster_id": alert_row["cluster_id"],
            "risk_score": float(alert_row["risk_score"]),
            "risk_category": alert_row["risk_category"],
            "primary_reason": alert_row["primary_reason"],
            "dataset_source": alert_row["dataset_source"],
        },
        "account_summary": fin,
        "evidence_transactions": explanation["evidence_transactions"][:8],
        "cluster": cluster_row,
        "explanation": explanation,
        "existing_case": dict(existing_case) if existing_case else None,
        "merchant_counter_example": merchant_example,
        "steps": [
            {"id": "intro", "title": "1. Introduction", "subtitle": "FlowGuard AI & the cross-bank mule problem"},
            {"id": "transactions", "title": "2. Transactions", "subtitle": "Multi-bank synthetic environment (10 banks)"},
            {"id": "alert", "title": "3. Alert Detection", "subtitle": "Deterministic suspicious risk indicator"},
            {"id": "explanation", "title": "4. Explain Alert", "subtitle": "Actual risk score, reason codes & evidence"},
            {"id": "account", "title": "5. Account 360", "subtitle": "Ledger balance, inflow/outflow & insights"},
            {"id": "network", "title": "6. Network Playback", "subtitle": "Chronological cross-bank money flow replay"},
            {"id": "investigation", "title": "7. Investigation", "subtitle": "Human case workflow & audit trail"},
            {"id": "merchant", "title": "8. False-Positive Guard", "subtitle": "Why legitimate high-volume merchants stay clear"},
            {"id": "conclusion", "title": "9. Conclusion", "subtitle": "Human decision support summary"},
        ],
        "environment_stats": {
            "banks_count": env_banks,
            "accounts_count": env_accts,
            "transactions_count": env_txs,
        },
    }


@app.get("/api/cases/{case_id}/report/pdf")
def export_case_pdf(case_id: str) -> Response:
    """Download an investigator Evidence Dossier PDF and append a report_generated audit log entry."""
    with db_session() as conn:
        try:
            pdf_bytes = build_case_pdf_report(conn, case_id)
            conn.execute(
                "INSERT INTO case_activity_log (activity_id, case_id, actor, action, details, previous_value, new_value, created_at) VALUES (?, ?, 'Investigator Demo-1', 'report_generated', 'Generated evidence PDF report', '', 'PDF', ?)",
                (f"ACT-{uuid.uuid4().hex[:6].upper()}", case_id, now_utc_iso()),
            )
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc))
    filename = f"flowguard_case_{case_id}_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.get("/api/cases/{case_id}/evidence/csv")
def export_case_evidence_csv(case_id: str) -> Response:
    """Export chronological evidence transactions for a case as CSV and log audit record."""
    with db_session() as conn:
        try:
            csv_text = build_case_evidence_csv(conn, case_id)
            conn.execute(
                "INSERT INTO case_activity_log (activity_id, case_id, actor, action, details, previous_value, new_value, created_at) VALUES (?, ?, 'Investigator Demo-1', 'report_generated', 'Exported chronological evidence CSV', '', 'CSV', ?)",
                (f"ACT-{uuid.uuid4().hex[:6].upper()}", case_id, now_utc_iso()),
            )
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc))
    filename = f"flowguard_evidence_{case_id}_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}.csv"
    return Response(
        content=csv_text,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


# --- FlowGuard AI v5.0 Endpoints ---

@app.get("/api/accounts/{account_id}/insights")
def get_account_insights_endpoint(account_id: str) -> Dict[str, Any]:
    with db_session() as conn:
        try:
            return compute_account_insights(conn, account_id)
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc))


@app.get("/api/simulator/threshold")
def simulate_threshold(
    threshold: float = Query(default=38.0, ge=0.0, le=100.0),
    dataset_scope: str = Query(default="demo_generated", pattern="^(combined|demo_generated|ibm_amlsim)$"),
    score_mode: str = Query(default="risk_score", pattern="^(risk_score|rule_score|ml_score)$"),
) -> Dict[str, Any]:
    with db_session() as conn:
        return compute_threshold_simulation(conn, threshold=threshold, dataset_scope=dataset_scope, score_mode=score_mode)


@app.get("/api/analytics/corridors")
def get_cross_bank_corridors(
    date_filter: Optional[str] = Query(default="all"),
    start_date: Optional[str] = Query(default=None),
    end_date: Optional[str] = Query(default=None),
    bank: Optional[str] = Query(default="ALL"),
) -> Dict[str, Any]:
    with db_session() as conn:
        return compute_corridor_intelligence(conn, date_filter=date_filter, start_date=start_date, end_date=end_date, selected_bank=bank)


@app.get("/api/alerts/queue")
def get_alert_priority_queue(
    priority: str = Query(default="all"),
    status: str = Query(default="all"),
    sort_by: str = Query(default="risk_score"),
    sort_dir: str = Query(default="desc", pattern="^(asc|desc)$"),
    search: Optional[str] = Query(default=None),
    limit: int = Query(default=200, ge=1, le=500),
) -> Dict[str, Any]:
    with db_session() as conn:
        return compute_alert_priority_queue(conn, priority=priority, status=status, sort_by=sort_by, sort_dir=sort_dir, search=search, limit=limit)


@app.post("/api/alerts/bulk-status")
def bulk_update_alert_status(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Safe administrative bulk status update for alerts (never freezes or blocks accounts)."""
    alert_ids = payload.get("alert_ids", [])
    new_status = str(payload.get("status", "")).strip().lower()
    if new_status not in ("open", "reviewing", "escalated", "dismissed"):
        raise HTTPException(status_code=400, detail="Status must be open | reviewing | escalated | dismissed.")
    if not isinstance(alert_ids, list) or not alert_ids:
        raise HTTPException(status_code=400, detail="Provide at least one alert_id.")
    clean_ids = [str(x) for x in alert_ids[:200]]
    ph = ",".join("?" for _ in clean_ids)
    with db_session() as conn:
        cur = conn.execute(f"UPDATE alerts SET status = ? WHERE alert_id IN ({ph})", (new_status,) + tuple(clean_ids))
    return {"updated_count": cur.rowcount, "status": new_status, "note": "Administrative queue status updated only; no accounts frozen or blocked."}


@app.get("/api/monitoring/drift")
def get_model_drift_monitoring() -> Dict[str, Any]:
    with db_session() as conn:
        return compute_drift_and_data_quality(conn)


@app.get("/api/comparison/behaviour")
def get_behaviour_comparison() -> Dict[str, Any]:
    with db_session() as conn:
        return compute_behaviour_comparison(conn)


@app.get("/api/evaluation/detailed")
def get_detailed_evaluation() -> Dict[str, Any]:
    """Return real evaluation by account type, suspicious scenario, delayed transfers & tough normal edge cases."""
    with db_session() as conn:
        by_scenario = [
            dict(r)
            for r in conn.execute(
                """
                SELECT g.pattern_type, g.is_suspicious,
                       COUNT(*) AS total,
                       SUM(CASE WHEN a.is_flagged = 1 THEN 1 ELSE 0 END) AS flagged,
                       ROUND(AVG(a.risk_score), 1) AS avg_score
                FROM ground_truth_labels g
                JOIN accounts a ON a.account_id = g.account_id
                GROUP BY g.pattern_type, g.is_suspicious
                ORDER BY g.is_suspicious DESC, total DESC
                """
            ).fetchall()
        ]
        by_type = [
            dict(r)
            for r in conn.execute(
                """
                SELECT a.account_type,
                       COUNT(*) AS total,
                       SUM(CASE WHEN a.is_flagged = 1 THEN 1 ELSE 0 END) AS flagged,
                       SUM(CASE WHEN g.is_suspicious = 1 THEN 1 ELSE 0 END) AS actual_suspicious,
                       SUM(CASE WHEN g.is_suspicious = 1 AND a.is_flagged = 1 THEN 1 ELSE 0 END) AS tp,
                       SUM(CASE WHEN g.is_suspicious = 0 AND a.is_flagged = 1 THEN 1 ELSE 0 END) AS fp,
                       ROUND(AVG(a.risk_score), 1) AS avg_score
                FROM accounts a
                LEFT JOIN ground_truth_labels g ON g.account_id = a.account_id
                GROUP BY a.account_type
                ORDER BY total DESC
                """
            ).fetchall()
        ]

    for row in by_scenario:
        tot = int(row["total"] or 0)
        flg = int(row["flagged"] or 0)
        row["rate_pct"] = round((flg / tot) * 100.0, 1) if tot > 0 else 0.0
    for row in by_type:
        clean = int(row["total"] or 0) - int(row["actual_suspicious"] or 0)
        row["fp_rate_pct"] = round((int(row["fp"] or 0) / clean) * 100.0, 2) if clean > 0 else 0.0

    edge_cases = [
        r for r in by_scenario
        if r["pattern_type"] in (
            "normal_retail_new_cp",
            "normal_2d_supplier",
            "normal_wholesale_suppliers",
            "normal_aggregator",
            "edge_new_business",
            "normal_salary",
        )
    ]
    delayed_cases = [
        r for r in by_scenario
        if r["pattern_type"] in ("delayed_2d_onward", "delayed_5d_onward")
    ]
    return {
        "evaluation_unit": "accounts",
        "test_set_size": sum(int(r["total"] or 0) for r in by_scenario),
        "positive_count": sum(int(r["total"] or 0) for r in by_scenario if int(r["is_suspicious"] or 0) == 1),
        "negative_count": sum(int(r["total"] or 0) for r in by_scenario if int(r["is_suspicious"] or 0) == 0),
        "by_scenario": by_scenario,
        "by_account_type": by_type,
        "tough_normal_edge_cases": edge_cases,
        "delayed_transfer_scenarios": delayed_cases,
        "note": "Evaluation unit: accounts (NOT transactions). Computed live from current SQLite predictions vs segregated ground_truth_labels — zero hardcoded metrics.",
    }


@app.get("/api/model/performance")
def get_model_performance() -> Dict[str, Any]:
    with db_session() as conn:
        row = conn.execute("SELECT * FROM model_runs ORDER BY trained_at DESC LIMIT 1").fetchone()
    if not row:
        return {"has_model": False, "message": "No supervised ML model has been trained yet. Call POST /api/model/train."}
    d = dict(row)
    d["features_used"] = _parse_json_list(d.get("features_used"))
    d["confusion_matrix"] = _parse_json_dict(d.get("confusion_matrix"))
    d["feature_importance"] = _parse_json_list(d.get("feature_importance"))
    d["comparison"] = _parse_json_dict(d.get("comparison_json"))
    d["has_model"] = True
    return d


@app.post("/api/model/train")
def train_ml_model(dataset_source: str = Query(default="demo_generated")) -> Dict[str, Any]:
    with db_session() as conn:
        try:
            return train_and_evaluate_model(conn, dataset_source=dataset_source)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))


@app.get("/api/analytics/bank-relationships")
def get_bank_relationships(
    dataset_source: Optional[str] = Query(default="all"),
) -> Dict[str, Any]:
    clause = "WHERE sender_bank != receiver_bank"
    params: List[Any] = []
    if dataset_source and dataset_source != "all":
        clause += " AND dataset_source = ?"
        params.append(dataset_source)
    with db_session() as conn:
        banks = [dict(r) for r in conn.execute("SELECT bank_code, bank_name, color FROM banks ORDER BY bank_code").fetchall()]
        rows = conn.execute(
            f"""
            SELECT sender_bank, receiver_bank,
                   COUNT(*) AS tx_count,
                   ROUND(SUM(amount), 2) AS total_volume,
                   SUM(CASE WHEN status = 'flagged' THEN 1 ELSE 0 END) AS flagged_count
            FROM transactions
            {clause}
            GROUP BY sender_bank, receiver_bank
            ORDER BY total_volume DESC
            """,
            params,
        ).fetchall()
    return {
        "banks": banks,
        "relationships": [dict(r) for r in rows],
        "note": "Shows actual directed inter-bank transaction flows. Production deployment would require authorized bank feeds and standardized identifiers.",
    }


@app.get("/api/data/dictionary")
def get_data_dictionary() -> Dict[str, Any]:
    return {
        "composite_identity": "account_key = BANK_CODE || '::' || ACCOUNT_ID (prevents merging identical display IDs across different banks)",
        "risk_config": {
            "engine_version": ENGINE_VERSION,
            "feature_weights": FEATURE_WEIGHTS,
            "thresholds": DEFAULT_THRESHOLDS,
            "score_blend": SCORE_BLEND,
            "formulas": RULE_FORMULAS,
            "disclaimer": DISCLAIMER_TEXT,
        },
        "fields": [
            {"field": "transaction_id", "type": "TEXT (PK)", "description": "Unique transaction reference (TXN-* for demo, IBM-TXN-* for AMLSim)."},
            {"field": "source_account_key", "type": "TEXT", "description": "Composite sender identity BANK_CODE::ACCOUNT_ID."},
            {"field": "dest_account_key", "type": "TEXT", "description": "Composite receiver identity BANK_CODE::ACCOUNT_ID."},
            {"field": "amount_paid / amount_received", "type": "REAL", "description": "Monetary value in INR (identical inside single-currency simulation)."},
            {"field": "timestamp", "type": "ISO-8601 UTC", "description": "Displayed & filtered in Asia/Kolkata (IST) timezone."},
            {"field": "dataset_source", "type": "TEXT", "description": "Provenance tag: ibm_amlsim | demo_generated | scenario_lab | csv_upload."},
            {"field": "ground_truth_labels.is_suspicious", "type": "INTEGER (0/1)", "description": "Strictly segregated evaluation label; NEVER used as model input."},
            {"field": "accounts.opening_balance", "type": "REAL", "description": "Synthetic opening balance; current_balance is always calculated from ledger."},
            {"field": "accounts.rule_score / ml_score", "type": "REAL (0–100)", "description": "Separate rule-based graph score and supervised RandomForest score."},
        ],
        "glossary": [
            {"term": "Mule account", "definition": "An account used to receive and rapidly forward funds to obscure the origin of money."},
            {"term": "Transaction graph", "definition": "A directed network where accounts are nodes and money transfers are arrows."},
            {"term": "Fan-in", "definition": "Multiple distinct accounts sending money into one collection account."},
            {"term": "Fan-out", "definition": "One hub account dispersing money rapidly to many receiver accounts."},
            {"term": "Rapid onward transfer", "definition": "Incoming money sent outward again within minutes with minimal dwell time."},
            {"term": "False positive", "definition": "A legitimate account (such as a busy merchant) incorrectly flagged as suspicious."},
            {"term": "Precision", "definition": "Of all accounts flagged as suspicious, the fraction that truly are labelled suspicious."},
            {"term": "Recall", "definition": "Of all truly suspicious accounts, the fraction our detector successfully caught."},
        ],
        "ml_features": ML_FEATURES,
    }


@app.get("/api/reports/summary")
def get_report_summary() -> Dict[str, Any]:
    with db_session() as conn:
        return gather_report_data(conn)


@app.get("/api/reports/export/csv")
def export_report_csv() -> Response:
    with db_session() as conn:
        csv_text = build_csv_report(conn)
    filename = f"flowguard_report_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}.csv"
    return Response(
        content=csv_text,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.get("/api/reports/export/pdf")
def export_report_pdf() -> Response:
    with db_session() as conn:
        pdf_bytes = build_pdf_report(conn)
    filename = f"flowguard_report_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


# --- Detection & Data Management ---

@app.post("/api/detect")
def trigger_detection(payload: Optional[DetectRequest] = None) -> Dict[str, Any]:
    req = payload or DetectRequest()
    if req.high_threshold <= req.medium_threshold:
        raise HTTPException(status_code=400, detail="High risk threshold must be greater than medium risk threshold.")
    with db_session() as conn:
        return run_detection(
            conn,
            use_isolation_forest=req.use_isolation_forest,
            medium_threshold=req.medium_threshold,
            high_threshold=req.high_threshold,
            alert_status_reset=req.alert_status_reset,
        )


@app.post("/api/generate-data")
def generate_data(payload: Optional[GenerateDataRequest] = None) -> Dict[str, Any]:
    req = payload or GenerateDataRequest()
    with db_session() as conn:
        stats = generate_synthetic_dataset(
            conn,
            num_accounts=req.num_accounts,
            num_transactions=req.num_transactions,
            seed=req.seed,
            preserve_imported=req.preserve_imported,
        )
        detection_result = run_detection(conn, use_isolation_forest=True) if req.auto_detect else None
        export_sample_csv(conn, SAMPLE_CSV_PATH)
    return {"status": "generated", "dataset": stats, "detection": detection_result}


@app.post("/api/data/clear-demo")
def clear_demo_only() -> Dict[str, Any]:
    """Safely clear ONLY demo_generated and scenario_lab rows while preserving imported datasets."""
    with db_session() as conn:
        deleted = clear_demo_data(conn)
        run_detection(conn, use_isolation_forest=True)
        counts = _table_counts(conn)
    return {"status": "demo_cleared", "deleted": deleted, "counts": counts}


@app.post("/api/data/clear")
def clear_all_demo_data() -> Dict[str, Any]:
    with db_session() as conn:
        clear_all_data(conn)
        counts = _table_counts(conn)
    return {"status": "cleared", "counts": counts}


@app.post("/api/data/reload-sample")
def reload_sample_dataset() -> Dict[str, Any]:
    with db_session() as conn:
        stats = generate_synthetic_dataset(conn, num_accounts=160, num_transactions=1250, seed=2026, preserve_imported=True)
        detection_result = run_detection(conn, use_isolation_forest=True)
        export_sample_csv(conn, SAMPLE_CSV_PATH)
    return {"status": "reloaded", "dataset": stats, "detection": detection_result}


REQUIRED_CSV_COLUMNS = {
    "transaction_id",
    "sender_account",
    "receiver_account",
    "sender_bank",
    "receiver_bank",
    "amount",
    "timestamp",
}


@app.post("/api/upload")
async def upload_transactions_csv(
    file: UploadFile = File(...),
    mode: str = Query(default="append", pattern="^(append|replace)$"),
    auto_detect: bool = Query(default=True),
) -> Dict[str, Any]:
    if not file.filename or not file.filename.lower().endswith(".csv"):
        raise HTTPException(status_code=400, detail="Please upload a valid .csv file.")

    raw = await file.read()
    if len(raw) > 15 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="File too large (max 15 MB).")

    try:
        df = pd.read_csv(io.BytesIO(raw))
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Failed to parse CSV: {str(exc)}")

    df.columns = [str(c).strip().lower() for c in df.columns]
    missing = sorted(REQUIRED_CSV_COLUMNS - set(df.columns))
    if missing:
        raise HTTPException(
            status_code=400,
            detail=f"CSV is missing required columns: {', '.join(missing)}. Required: {', '.join(sorted(REQUIRED_CSV_COLUMNS))}.",
        )
    if df.empty:
        raise HTTPException(status_code=400, detail="CSV file contains no transaction rows.")

    # Precise non-double-counted validation with explicit rejection reasons
    df["amount_num"] = pd.to_numeric(df["amount"], errors="coerce")
    df["dt_parsed"] = pd.to_datetime(df["timestamp"], errors="coerce")
    reasons: Dict[str, int] = defaultdict(int)
    valid_indices: List[int] = []

    for idx, row in df.iterrows():
        if pd.isna(row["transaction_id"]) or pd.isna(row["sender_account"]) or pd.isna(row["receiver_account"]) or pd.isna(row["sender_bank"]) or pd.isna(row["receiver_bank"]):
            reasons["missing_identifier"] += 1
        elif pd.isna(row["amount_num"]):
            reasons["invalid_amount"] += 1
        elif float(row["amount_num"]) <= 0:
            reasons["non_positive_amount"] += 1
        elif pd.isna(row["dt_parsed"]):
            reasons["invalid_timestamp"] += 1
        elif str(row["sender_account"]).strip() == str(row["receiver_account"]).strip():
            reasons["self_transfer"] += 1
        else:
            valid_indices.append(idx)

    invalid_rows = int(sum(reasons.values()))
    if not valid_indices:
        raise HTTPException(status_code=400, detail=f"No valid transaction rows remained. Rejections: {dict(reasons)}")

    valid_df = df.loc[valid_indices].copy()
    palette = ["#38bdf8", "#60a5fa", "#22d3ee", "#818cf8", "#34d399", "#a78bfa", "#f59e0b"]
    known_banks = {b["bank_code"]: b for b in FICTIONAL_BANKS}
    now_dt = datetime.now(timezone.utc).replace(microsecond=0)
    # Default uploaded accounts to 200d ago so clean uploads aren't penalized as brand-new accounts
    default_opened = (now_dt - timedelta(days=200)).replace(tzinfo=None).isoformat()
    now_iso = now_dt.replace(tzinfo=None).isoformat()

    with db_session() as conn:
        if mode == "replace":
            clear_all_data(conn)

        all_banks = set(valid_df["sender_bank"].astype(str).str.strip().str.upper()).union(
            set(valid_df["receiver_bank"].astype(str).str.strip().str.upper())
        )
        for idx, bcode in enumerate(sorted(all_banks)):
            meta = known_banks.get(bcode)
            conn.execute(
                """
                INSERT OR IGNORE INTO banks (bank_code, bank_name, country, color, is_demo, created_at)
                VALUES (?, ?, ?, ?, 1, ?)
                """,
                (
                    bcode,
                    meta["bank_name"] if meta else f"{bcode} Bank",
                    meta["country"] if meta else "IN",
                    meta["color"] if meta else palette[idx % len(palette)],
                    now_iso,
                ),
            )

        acct_bank_pairs: Dict[str, str] = {}
        for row in valid_df.itertuples(index=False):
            acct_bank_pairs.setdefault(str(row.sender_account).strip(), str(row.sender_bank).strip().upper())
            acct_bank_pairs.setdefault(str(row.receiver_account).strip(), str(row.receiver_bank).strip().upper())

        accounts_added = 0
        for aid, bcode in acct_bank_pairs.items():
            acct_type = "merchant" if aid.upper().startswith(("MRC", "MER")) else "individual"
            cur = conn.execute(
                """
                INSERT OR IGNORE INTO accounts (
                    account_id, account_name, bank_code, account_type, kyc_verified,
                    opened_date, country, opening_balance, currency, dataset_source
                ) VALUES (?, ?, ?, ?, 1, ?, 'IN', 0.0, 'INR', 'csv_upload')
                """,
                (aid, aid, bcode, acct_type, default_opened),
            )
            if cur.rowcount == 1:
                accounts_added += 1

        inserted = 0
        duplicates = 0
        for row in valid_df.itertuples(index=False):
            tid = str(row.transaction_id).strip()
            sa = str(row.sender_account).strip()
            ra = str(row.receiver_account).strip()
            sb = str(row.sender_bank).strip().upper()
            rb = str(row.receiver_bank).strip().upper()
            amt = round(float(row.amount_num), 2)
            ts = row.dt_parsed.to_pydatetime().replace(microsecond=0).isoformat()
            status = str(getattr(row, "status", "completed")).strip().lower() if "status" in valid_df.columns and pd.notna(getattr(row, "status", None)) else "completed"
            if status not in ("completed", "flagged", "pending", "blocked"):
                status = "completed"
            channel = str(getattr(row, "channel", "NEFT")).strip().upper() if "channel" in valid_df.columns and pd.notna(getattr(row, "channel", None)) else "NEFT"
            memo = str(getattr(row, "memo", "Uploaded CSV")).strip() if "memo" in valid_df.columns and pd.notna(getattr(row, "memo", None)) else "Uploaded CSV"

            cur = conn.execute(
                """
                INSERT OR IGNORE INTO transactions (
                    transaction_id, sender_account, receiver_account, sender_bank, receiver_bank,
                    amount, currency, timestamp, status, channel, tx_type, memo, dataset_source
                ) VALUES (?, ?, ?, ?, ?, ?, 'INR', ?, ?, ?, 'transfer', ?, 'csv_upload')
                """,
                (tid, sa, ra, sb, rb, amt, ts, status, channel, memo),
            )
            if cur.rowcount == 1:
                inserted += 1
            else:
                duplicates += 1

        import_id = f"IMP-{uuid.uuid4().hex[:8].upper()}"
        conn.execute(
            """
            INSERT INTO dataset_imports (
                import_id, dataset_name, source_url, licence, dataset_source, imported_at,
                original_row_count, imported_row_count, rejected_row_count, duplicate_count,
                accounts_imported, rejection_reasons, notes
            ) VALUES (?, ?, 'local_upload', 'user_provided', 'csv_upload', ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                import_id,
                file.filename,
                now_utc_iso(),
                int(len(df)),
                inserted,
                invalid_rows,
                duplicates,
                accounts_added,
                json.dumps(dict(reasons)),
                f"CSV uploaded via UI ({mode} mode).",
            ),
        )

        detection_result = run_detection(conn, use_isolation_forest=True) if auto_detect and inserted > 0 else None

    return {
        "status": "uploaded",
        "import_id": import_id,
        "filename": file.filename,
        "mode": mode,
        "rows_received": int(len(df)),
        "rows_inserted": inserted,
        "duplicates_skipped": duplicates,
        "invalid_rows_skipped": invalid_rows,
        "rejection_reasons": dict(reasons),
        "detection": detection_result,
    }


@app.get("/api/data/sample-csv")
def download_sample_csv() -> Response:
    if not os.path.exists(SAMPLE_CSV_PATH):
        with db_session() as conn:
            if conn.execute("SELECT COUNT(*) FROM transactions").fetchone()[0] > 0:
                export_sample_csv(conn, SAMPLE_CSV_PATH)
            else:
                raise HTTPException(status_code=404, detail="No sample data available. Generate synthetic data first.")
    with open(SAMPLE_CSV_PATH, "r", encoding="utf-8") as f:
        content = f.read()
    return Response(
        content=content,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="flowguard_sample_transactions.csv"'},
    )
