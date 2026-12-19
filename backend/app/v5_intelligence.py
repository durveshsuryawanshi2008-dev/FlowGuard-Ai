"""FlowGuard AI v5.0 Intelligence Services.

Modular, strictly database-driven analytical functions for:
  - Feature 1: Account 360 Investigator Insights & confidence metadata
  - Feature 4: Risk Threshold Simulator (read-only vs segregated ground truth)
  - Feature 5: Cross-Bank Money Corridor Intelligence (10 fictional INR banks)
  - Feature 6: Intelligent Alert Priority Queue (sorting, filters, evidence strength)
  - Feature 7: Model Drift & Data Quality Monitoring (PSI & distribution shifts)
  - Feature 9: Normal vs Suspicious Behaviour Comparison

Zero hardcoded metrics; zero writes to production detection runs or accounts.
"""

import json
import math
import sqlite3
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Set, Tuple

import numpy as np
import pandas as pd

from .risk_config import DEFAULT_THRESHOLDS, ENGINE_VERSION, OWNERSHIP_DISTINCTION_NOTICE
from .time_utils import now_utc_iso, parse_to_ist, resolve_date_range, to_utc_iso_bound


def _safe_json_list(val: Any) -> List[Any]:
    if not val:
        return []
    try:
        parsed = json.loads(val)
        return parsed if isinstance(parsed, list) else []
    except Exception:
        return []


def _to_ist_str(ts: Optional[str]) -> Optional[str]:
    if not ts:
        return None
    dt = parse_to_ist(ts)
    return dt.isoformat() if dt else str(ts)


def _compute_psi(ref: np.ndarray, cur: np.ndarray, bins: int = 8) -> Optional[float]:
    """Compute Population Stability Index (PSI) between reference and recent arrays."""
    if len(ref) < 20 or len(cur) < 20:
        return None
    ref_clean = ref[np.isfinite(ref)]
    cur_clean = cur[np.isfinite(cur)]
    if len(ref_clean) < 20 or len(cur_clean) < 20:
        return None
    quantiles = np.linspace(0, 100, bins + 1)
    edges = np.unique(np.percentile(ref_clean, quantiles))
    if len(edges) < 3:
        return 0.0
    edges[0] = -np.inf
    edges[-1] = np.inf
    ref_cnt, _ = np.histogram(ref_clean, bins=edges)
    cur_cnt, _ = np.histogram(cur_clean, bins=edges)
    eps = 1e-4
    ref_pct = np.maximum(ref_cnt / float(len(ref_clean)), eps)
    cur_pct = np.maximum(cur_cnt / float(len(cur_clean)), eps)
    psi = float(np.sum((cur_pct - ref_pct) * np.log(cur_pct / ref_pct)))
    return round(max(0.0, psi), 4)


def _drift_status(psi: Optional[float]) -> str:
    if psi is None:
        return "insufficient_data"
    if psi >= 0.25:
        return "significant_drift"
    if psi >= 0.10:
        return "moderate_shift"
    return "stable"


# --- Feature 1: Account 360 Investigator Insights ---

def compute_account_insights(conn: sqlite3.Connection, account_id: str) -> Dict[str, Any]:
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
        raise ValueError(f"Account {account_id} not found")

    tx_rows = conn.execute(
        """
        SELECT transaction_id, sender_account, receiver_account, sender_bank, receiver_bank,
               amount, timestamp, status, tx_type
        FROM transactions
        WHERE sender_account = ? OR receiver_account = ?
        ORDER BY timestamp ASC
        """,
        (account_id, account_id),
    ).fetchall()

    tx_count = len(tx_rows)
    first_tx = tx_rows[0]["timestamp"] if tx_rows else None
    last_tx = tx_rows[-1]["timestamp"] if tx_rows else None
    connected_banks: Set[str] = {str(acct["bank_code"])}
    counterparties: Set[str] = set()
    dest_counts: Counter = Counter()
    in_sum = out_sum = 0.0
    in_cnt = out_cnt = 0
    for r in tx_rows:
        connected_banks.add(str(r["sender_bank"]))
        connected_banks.add(str(r["receiver_bank"]))
        amt = float(r["amount"])
        if r["sender_account"] == account_id:
            counterparties.add(str(r["receiver_account"]))
            dest_counts[str(r["receiver_account"])] += 1
            out_sum += amt
            out_cnt += 1
        else:
            counterparties.add(str(r["sender_account"]))
            in_sum += amt
            in_cnt += 1

    reasons = _safe_json_list(acct["reason_codes"])
    reason_codes = {str(r.get("code", "")) for r in reasons}
    a_type = str(acct["account_type"])

    # Honest confidence tier based on transaction history sample size
    if tx_count < 5:
        confidence = "Low (sparse history)"
    elif tx_count < 15:
        confidence = "Moderate"
    else:
        confidence = "High"

    insights: List[Dict[str, str]] = []
    if tx_count == 0:
        insights.append({
            "severity": "info",
            "title": "No Recorded Transactions",
            "detail": "Account currently has zero transactions in the database; risk assessment is neutral.",
        })
    else:
        if "COMMON_DESTINATION_CONVERGENCE" in reason_codes:
            insights.append({
                "severity": "high",
                "title": "Repeated Convergence from Multiple Senders",
                "detail": "Multiple unrelated accounts repeatedly transferred funds into this non-merchant account across banks. Verify purpose before assuming coordination.",
            })
        if "PARTIAL_FUND_DISTRIBUTION" in reason_codes:
            insights.append({
                "severity": "high",
                "title": "Split / Partial Cross-Bank Distribution",
                "detail": "A large incoming credit was distributed into several partial cross-bank outgoing transfers inside 72 hours.",
            })
        if "DELAYED_ONWARD_TRANSFER" in reason_codes:
            insights.append({
                "severity": "medium",
                "title": "Multi-Day Delayed Onward Pattern",
                "detail": "Funds were held for 1–7 days before forwarding a high proportion outward. Review alongside invoice/purpose documentation.",
            })
        if "RAPID_ONWARD_TRANSFER" in reason_codes:
            insights.append({
                "severity": "high",
                "title": "Rapid Pass-Through Velocity",
                "detail": "Incoming credits exited rapidly with minimal dwell time — classic review indicator for pass-through relays.",
            })
        if "CIRCULAR_TRANSFER_PATTERN" in reason_codes:
            insights.append({
                "severity": "high",
                "title": "Directed Circular Flow Participation",
                "detail": "High-value repeated transfers return to the originating account across a directed loop.",
            })
        if "MERCHANT_PROTECTED_PROFILE" in reason_codes or a_type in ("merchant", "aggregator"):
            insights.append({
                "severity": "info",
                "title": "Legitimate High-Volume Business Context",
                "detail": f"Account type '{a_type}' expects elevated counterparty diversity. High volume alone does not trigger a risk alert.",
            })
        if dest_counts:
            top_dest, top_cnt = dest_counts.most_common(1)[0]
            if top_cnt >= 3 and out_cnt >= 3:
                insights.append({
                    "severity": "info",
                    "title": "Repeated Outgoing Destination",
                    "detail": f"Sent {top_cnt} of {out_cnt} outgoing transfers to {top_dest}. Verify whether this is a recurring beneficiary, landlord, or supplier.",
                })
        # Check half-vs-half counterparty growth
        if tx_count >= 10:
            mid = tx_count // 2
            first_cps = {
                str(r["receiver_account"] if r["sender_account"] == account_id else r["sender_account"])
                for r in tx_rows[:mid]
            }
            second_cps = {
                str(r["receiver_account"] if r["sender_account"] == account_id else r["sender_account"])
                for r in tx_rows[mid:]
            }
            new_in_second = len(second_cps - first_cps)
            if new_in_second >= 6 and a_type in ("individual", "salary"):
                insights.append({
                    "severity": "medium",
                    "title": "Sudden Expansion in Counterparties",
                    "detail": f"{new_in_second} previously unseen counterparties appeared in the more recent half of this account's history.",
                })
        if not insights:
            insights.append({
                "severity": "info",
                "title": "Baseline Activity Appears Normal",
                "detail": f"No high-risk network topology or pass-through anomaly exceeded thresholds across {tx_count} transactions.",
            })

    return {
        "account_id": account_id,
        "first_transaction_at": first_tx,
        "last_transaction_at": last_tx,
        "first_transaction_ist": _to_ist_str(first_tx),
        "last_transaction_ist": _to_ist_str(last_tx),
        "unique_counterparties": len(counterparties),
        "connected_banks_count": len(connected_banks),
        "connected_banks": sorted(connected_banks),
        "risk_confidence": confidence,
        "avg_tx_value": round((in_sum + out_sum) / tx_count, 2) if tx_count else 0.0,
        "insights": insights,
        "disclaimer": "Investigator insights summarize observed patterns in stored records. They are NOT proof of criminal activity.",
    }


# --- Feature 4: Risk Threshold Simulator (Read-Only) ---

def _eval_scores(y_true: np.ndarray, scores: np.ndarray, threshold: float) -> Dict[str, Any]:
    if len(y_true) == 0:
        return {
            "total_alerts": None,
            "true_positives": None,
            "false_positives": None,
            "true_negatives": None,
            "false_negatives": None,
            "precision": None,
            "recall": None,
            "f1_score": None,
            "false_positive_rate": None,
        }
    pred = (scores >= threshold).astype(int)
    tp = int(np.sum((y_true == 1) & (pred == 1)))
    fp = int(np.sum((y_true == 0) & (pred == 1)))
    tn = int(np.sum((y_true == 0) & (pred == 0)))
    fn = int(np.sum((y_true == 1) & (pred == 0)))
    prec = round(tp / float(tp + fp), 4) if (tp + fp) > 0 else None
    rec = round(tp / float(tp + fn), 4) if (tp + fn) > 0 else None
    f1 = round((2 * prec * rec) / (prec + rec), 4) if (prec is not None and rec is not None and (prec + rec) > 0) else None
    fpr = round(fp / float(fp + tn), 4) if (fp + tn) > 0 else None
    return {
        "total_alerts": tp + fp,
        "true_positives": tp,
        "false_positives": fp,
        "true_negatives": tn,
        "false_negatives": fn,
        "precision": prec,
        "recall": rec,
        "f1_score": f1,
        "false_positive_rate": fpr,
    }


def compute_threshold_simulation(
    conn: sqlite3.Connection,
    threshold: float = 38.0,
    dataset_scope: str = "demo_generated",
    score_mode: str = "risk_score",
) -> Dict[str, Any]:
    """Simulate alert volume & confusion matrix at any threshold (strictly READ-ONLY)."""
    allowed_score = {
        "risk_score": "a.risk_score",
        "rule_score": "a.rule_score",
        "ml_score": "COALESCE(a.ml_score, 0.0)",
    }
    score_col = allowed_score.get(score_mode, "a.risk_score")
    clauses = []
    params: List[Any] = []
    if dataset_scope != "combined":
        clauses.append("a.dataset_source = ?")
        params.append(dataset_scope)
    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""

    rows = conn.execute(
        f"""
        SELECT a.account_id, {score_col} AS score, g.is_suspicious
        FROM accounts a
        INNER JOIN ground_truth_labels g ON g.account_id = a.account_id
        {where_sql}
        """,
        params,
    ).fetchall()

    if not rows:
        return {
            "available": False,
            "message": "No segregated ground-truth labels found for selected scope.",
            "evaluation_unit": "accounts",
            "dataset_scope": dataset_scope,
            "score_mode": score_mode,
            "test_set_size": 0,
            "current_threshold": threshold,
            "metrics": _eval_scores(np.array([]), np.array([]), threshold),
            "profiles": [],
            "curve": [],
        }

    y_true = np.array([int(r["is_suspicious"]) for r in rows], dtype=int)
    scores = np.array([float(r["score"] or 0.0) for r in rows], dtype=float)
    pos_cnt = int(y_true.sum())
    neg_cnt = int(len(y_true) - pos_cnt)

    presets = [
        {"id": "conservative", "label": "Conservative", "threshold": 68.0, "description": "Prioritizes fewer false positives; requires strong multi-signal evidence."},
        {"id": "balanced", "label": "Balanced", "threshold": 38.0, "description": "Matches calibrated production default balancing precision and recall."},
        {"id": "higher_recall", "label": "Higher Recall", "threshold": 22.0, "description": "Explores broader detection while accepting more false positives for review."},
    ]
    profiles = [{**p, "metrics": _eval_scores(y_true, scores, p["threshold"])} for p in presets]

    curve = []
    for t in range(15, 91, 5):
        ev = _eval_scores(y_true, scores, float(t))
        curve.append({
            "threshold": t,
            "precision": round((ev["precision"] or 0.0) * 100, 1) if ev["precision"] is not None else None,
            "recall": round((ev["recall"] or 0.0) * 100, 1) if ev["recall"] is not None else None,
            "f1": round((ev["f1_score"] or 0.0) * 100, 1) if ev["f1_score"] is not None else None,
            "fpr": round((ev["false_positive_rate"] or 0.0) * 100, 2) if ev["false_positive_rate"] is not None else None,
            "alerts": ev["total_alerts"],
        })

    return {
        "available": True,
        "read_only_notice": "Simulator runs are strictly read-only and NEVER modify production detection thresholds, alerts, or accounts.",
        "evaluation_unit": "accounts",
        "dataset_scope": dataset_scope,
        "score_mode": score_mode,
        "test_set_size": int(len(rows)),
        "positive_count": pos_cnt,
        "negative_count": neg_cnt,
        "production_threshold_medium": DEFAULT_THRESHOLDS["medium_min"],
        "production_threshold_high": DEFAULT_THRESHOLDS["high_min"],
        "current_threshold": float(threshold),
        "metrics": _eval_scores(y_true, scores, float(threshold)),
        "profiles": profiles,
        "curve": curve,
    }


# --- Feature 5: Cross-Bank Money Corridor Intelligence ---

def compute_corridor_intelligence(
    conn: sqlite3.Connection,
    date_filter: Optional[str] = "all",
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    selected_bank: Optional[str] = None,
) -> Dict[str, Any]:
    s_ist, e_ist, resolved = resolve_date_range(date_filter, start_date, end_date)
    clauses = ["t.sender_bank != t.receiver_bank"]
    params: List[Any] = []
    if s_ist is not None:
        clauses.append("t.timestamp >= ?")
        params.append(to_utc_iso_bound(s_ist))
    if e_ist is not None:
        clauses.append("t.timestamp <= ?")
        params.append(to_utc_iso_bound(e_ist))
    where_sql = f"WHERE {' AND '.join(clauses)}"

    banks = [dict(r) for r in conn.execute("SELECT bank_code, bank_name, color FROM banks ORDER BY bank_code").fetchall()]
    tx_rows = conn.execute(
        f"""
        SELECT t.sender_bank, t.receiver_bank, t.sender_account, t.receiver_account,
               t.amount, t.timestamp, t.status
        FROM transactions t {where_sql}
        """,
        params,
    ).fetchall()

    # Map alerts & open cases by account
    alert_accts = {r["account_id"] for r in conn.execute("SELECT account_id FROM alerts").fetchall()}
    case_accts = {
        r["account_id"]
        for r in conn.execute(
            "SELECT account_id FROM investigation_cases WHERE status IN ('open','under_review','escalated')"
        ).fetchall()
    }

    corridors: Dict[Tuple[str, str], Dict[str, Any]] = {}
    bank_series: Dict[str, Dict[str, float]] = defaultdict(lambda: defaultdict(float))
    for r in tx_rows:
        sb, rb = str(r["sender_bank"]), str(r["receiver_bank"])
        amt = float(r["amount"])
        sa, ra = str(r["sender_account"]), str(r["receiver_account"])
        c = corridors.setdefault((sb, rb), {
            "sender_bank": sb,
            "receiver_bank": rb,
            "tx_count": 0,
            "total_volume": 0.0,
            "flagged_tx_count": 0,
            "accounts": set(),
            "alert_accounts": set(),
            "case_accounts": set(),
        })
        c["tx_count"] += 1
        c["total_volume"] += amt
        c["accounts"].add(sa)
        c["accounts"].add(ra)
        if r["status"] == "flagged":
            c["flagged_tx_count"] += 1
        if sa in alert_accts or ra in alert_accts:
            if sa in alert_accts:
                c["alert_accounts"].add(sa)
            if ra in alert_accts:
                c["alert_accounts"].add(ra)
        if sa in case_accts:
            c["case_accounts"].add(sa)
        if ra in case_accts:
            c["case_accounts"].add(ra)

        dt_ist = parse_to_ist(r["timestamp"])
        if dt_ist:
            wk = f"{dt_ist.isocalendar()[0]}-W{dt_ist.isocalendar()[1]:02d}"
            bank_series[sb][wk] += amt
            bank_series[rb][wk] += amt

    # Baseline stats across all corridors to flag contextual unusualness (NOT volume alone!)
    flagged_ratios = [
        (c["flagged_tx_count"] / float(c["tx_count"])) if c["tx_count"] else 0.0
        for c in corridors.values()
    ]
    mean_flag_ratio = float(np.mean(flagged_ratios)) if flagged_ratios else 0.0
    std_flag_ratio = float(np.std(flagged_ratios)) if flagged_ratios else 0.0

    corridor_list: List[Dict[str, Any]] = []
    for c in corridors.values():
        fr = c["flagged_tx_count"] / float(c["tx_count"]) if c["tx_count"] else 0.0
        z_score = round((fr - mean_flag_ratio) / std_flag_ratio, 2) if std_flag_ratio > 0 else 0.0
        context_status = (
            "elevated_alert_density"
            if (c["flagged_tx_count"] >= 3 and z_score >= 1.5)
            else ("watch" if c["flagged_tx_count"] >= 2 else "normal")
        )
        corridor_list.append({
            "sender_bank": c["sender_bank"],
            "receiver_bank": c["receiver_bank"],
            "tx_count": c["tx_count"],
            "total_volume": round(c["total_volume"], 2),
            "avg_tx_value": round(c["total_volume"] / c["tx_count"], 2) if c["tx_count"] else 0.0,
            "connected_accounts": len(c["accounts"]),
            "alerts_count": len(c["alert_accounts"]),
            "flagged_tx_count": c["flagged_tx_count"],
            "flagged_ratio_pct": round(fr * 100.0, 2),
            "investigations_count": len(c["case_accounts"]),
            "baseline_z_score": z_score,
            "context_status": context_status,
        })

    corridor_list.sort(key=lambda x: (-x["flagged_tx_count"], -x["total_volume"]))

    # Optional selected bank drilldown
    sel = selected_bank.upper() if selected_bank and selected_bank.upper() != "ALL" else None
    bank_detail = None
    if sel:
        incoming = sorted([c for c in corridor_list if c["receiver_bank"] == sel], key=lambda x: -x["total_volume"])
        outgoing = sorted([c for c in corridor_list if c["sender_bank"] == sel], key=lambda x: -x["total_volume"])
        wks = sorted(bank_series.get(sel, {}).keys())
        bank_detail = {
            "bank_code": sel,
            "incoming_corridors": incoming,
            "outgoing_corridors": outgoing,
            "weekly_volume": [{"week": w, "volume": round(bank_series[sel][w], 2)} for w in wks],
        }

    return {
        "preset": resolved,
        "timezone": "Asia/Kolkata",
        "currency": "INR",
        "banks_count": len(banks),
        "banks": banks,
        "total_corridors": len(corridor_list),
        "corridors": corridor_list,
        "selected_bank_detail": bank_detail,
        "baseline_flagged_ratio_pct": round(mean_flag_ratio * 100.0, 2),
        "note": "High transaction volume between two banks is NOT inherently suspicious. Contextual alert density vs corridor baseline (z-score) identifies unusual corridors.",
    }


# --- Feature 6: Intelligent Alert Priority Queue ---

def compute_alert_priority_queue(
    conn: sqlite3.Connection,
    priority: str = "all",
    status: str = "all",
    sort_by: str = "risk_score",
    sort_dir: str = "desc",
    search: Optional[str] = None,
    limit: int = 200,
) -> Dict[str, Any]:
    rows = conn.execute(
        """
        SELECT al.alert_id, al.account_id, al.cluster_id, al.risk_score, al.risk_category,
               al.primary_reason, al.reason_codes, al.evidence_tx_ids, al.engine_version,
               al.status, al.created_at,
               a.account_name, a.bank_code, a.account_type, a.dataset_source,
               a.rule_score, a.anomaly_score, a.ml_score, a.investigation_status,
               COALESCE(cl.account_count, 1) AS network_size,
               cl.banks_involved AS cluster_banks
        FROM alerts al
        JOIN accounts a ON a.account_id = al.account_id
        LEFT JOIN clusters cl ON cl.cluster_id = al.cluster_id
        """
    ).fetchall()

    # Pre-fetch per-account latest tx & connected banks count
    tx_meta = {}
    for r in conn.execute(
        """
        SELECT account_id, MAX(timestamp) AS last_ts, COUNT(DISTINCT peer_bank) AS bank_cnt
        FROM (
            SELECT sender_account AS account_id, timestamp, receiver_bank AS peer_bank FROM transactions
            UNION ALL
            SELECT receiver_account AS account_id, timestamp, sender_bank AS peer_bank FROM transactions
        )
        GROUP BY account_id
        """
    ).fetchall():
        tx_meta[r["account_id"]] = (r["last_ts"], int(r["bank_cnt"] or 1))

    items: List[Dict[str, Any]] = []
    priority_counts = {"Critical": 0, "High": 0, "Medium": 0, "Low": 0}
    for r in rows:
        sc = float(r["risk_score"])
        prio = "Critical" if sc >= 80.0 else ("High" if sc >= 68.0 else ("Medium" if sc >= 38.0 else "Low"))
        priority_counts[prio] += 1

        if priority != "all" and prio.lower() != priority.lower():
            continue
        if status != "all":
            st_norm = status.lower().replace(" ", "_")
            cur_st = str(r["status"]).lower()
            inv_st = str(r["investigation_status"]).lower()
            if cur_st != st_norm and inv_st != st_norm:
                continue
        if search and search.strip():
            q = search.strip().lower()
            if q not in str(r["alert_id"]).lower() and q not in str(r["account_id"]).lower() and q not in str(r["account_name"]).lower() and q not in str(r["primary_reason"]).lower():
                continue

        reasons = _safe_json_list(r["reason_codes"])
        ev_ids = _safe_json_list(r["evidence_tx_ids"])
        last_ts, peer_banks = tx_meta.get(r["account_id"], (None, 1))
        cl_banks = _safe_json_list(r["cluster_banks"])
        banks_involved_cnt = max(peer_banks, len(cl_banks))
        evidence_strength = len(reasons) * 10 + len(ev_ids)

        # Concrete next step recommendation
        codes = {str(x.get("code", "")) for x in reasons}
        if "CIRCULAR_TRANSFER_PATTERN" in codes:
            next_step = "Replay circular loop chronologically in Network Playback & verify entity ownership."
        elif "MULTIPLE_SOURCE_COLLECTION" in codes or "COMMON_DESTINATION_CONVERGENCE" in codes:
            next_step = "Review feeder source diversity and confirm whether entity is an authorized aggregator."
        elif "PARTIAL_FUND_DISTRIBUTION" in codes:
            next_step = "Trace split legs across banks and inspect source-of-funds documentation."
        elif "DELAYED_ONWARD_TRANSFER" in codes:
            next_step = "Check invoice/settlement records covering the 1–7 day hold window."
        else:
            next_step = "Inspect Account 360 behaviour timeline and 5-hop Money Flow Trace."

        ml_val = float(r["ml_score"] or 0.0)
        source_label = f"Rules ({r['engine_version'] or ENGINE_VERSION}) + IsoForest" + (" + RF" if ml_val > 0 else "")

        items.append({
            "alert_id": r["alert_id"],
            "account_id": r["account_id"],
            "account_name": r["account_name"],
            "bank_code": r["bank_code"],
            "account_type": r["account_type"],
            "dataset_source": r["dataset_source"],
            "cluster_id": r["cluster_id"],
            "risk_score": sc,
            "risk_category": r["risk_category"],
            "priority": prio,
            "primary_reason": r["primary_reason"],
            "reason_codes": reasons,
            "evidence_count": len(ev_ids),
            "evidence_strength": evidence_strength,
            "network_size": int(r["network_size"] or 1),
            "banks_involved": banks_involved_cnt,
            "last_tx_at": last_ts,
            "last_tx_ist": _to_ist_str(last_ts),
            "source_engine": source_label,
            "status": r["status"],
            "investigation_status": r["investigation_status"],
            "recommended_next_step": next_step,
            "created_at": r["created_at"],
        })

    reverse = sort_dir.lower() != "asc"
    sort_keys = {
        "risk_score": lambda x: x["risk_score"],
        "recency": lambda x: x["last_tx_at"] or "",
        "network_size": lambda x: x["network_size"],
        "evidence_strength": lambda x: x["evidence_strength"],
        "banks_count": lambda x: x["banks_involved"],
    }
    key_fn = sort_keys.get(sort_by, sort_keys["risk_score"])
    items.sort(key=key_fn, reverse=reverse)

    return {
        "items": items[:limit],
        "total": len(items),
        "priority_counts": priority_counts,
        "disclaimer": "Risk indicators support human review — FlowGuard AI never automatically freezes accounts or blocks transactions.",
    }


# --- Feature 7: Model Drift & Data Quality Monitoring ---

def compute_drift_and_data_quality(conn: sqlite3.Connection) -> Dict[str, Any]:
    tx_df = pd.read_sql_query(
        """
        SELECT transaction_id, sender_account, receiver_account, sender_bank, receiver_bank,
               amount, timestamp, status, tx_type
        FROM transactions
        ORDER BY timestamp ASC
        """,
        conn,
    )
    accts_df = pd.read_sql_query(
        "SELECT account_id, account_type, bank_code, is_flagged, risk_score FROM accounts",
        conn,
    )
    if tx_df.empty or accts_df.empty:
        return {
            "available": False,
            "message": "Insufficient data for drift and quality monitoring.",
            "evaluated_at": now_utc_iso(),
        }

    # Data quality metrics across raw operational columns
    total_rows = len(tx_df)
    missing_cells = int(tx_df[["transaction_id", "sender_account", "receiver_account", "amount", "timestamp"]].isna().sum().sum())
    total_cells = total_rows * 5
    missing_rate = round(missing_cells / float(max(1, total_cells)), 5)
    invalid_amounts = int((pd.to_numeric(tx_df["amount"], errors="coerce").fillna(-1) <= 0).sum())
    tx_df["dt"] = pd.to_datetime(tx_df["timestamp"], errors="coerce")
    invalid_ts = int(tx_df["dt"].isna().sum())
    dup_ids = int(tx_df["transaction_id"].duplicated().sum())
    quality_score = round(
        max(0.0, 100.0 - (missing_rate * 100.0 * 5.0) - ((invalid_amounts + invalid_ts + dup_ids) / float(max(1, total_rows)) * 100.0)),
        2,
    )

    valid_df = tx_df.dropna(subset=["dt"]).copy()
    valid_df["amount"] = pd.to_numeric(valid_df["amount"], errors="coerce").fillna(0.0)
    valid_df["hour"] = valid_df["dt"].dt.hour

    # Split chronologically: older 60% = Reference window, newest 40% = Recent window
    valid_df = valid_df.sort_values("dt")
    split_idx = int(len(valid_df) * 0.60)
    ref_df = valid_df.iloc[:split_idx]
    rec_df = valid_df.iloc[split_idx:]

    ref_days = max(1.0, (ref_df["dt"].max() - ref_df["dt"].min()).total_seconds() / 86400.0) if not ref_df.empty else 1.0
    rec_days = max(1.0, (rec_df["dt"].max() - rec_df["dt"].min()).total_seconds() / 86400.0) if not rec_df.empty else 1.0

    # Helper to compute per-account window metrics
    def acct_window_stats(df: pd.DataFrame, days: float) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
        in_cnt = df.groupby("receiver_account").size()
        out_cnt = df.groupby("sender_account").size()
        in_sum = df.groupby("receiver_account")["amount"].sum()
        out_sum = df.groupby("sender_account")["amount"].sum()
        in_cp = df.groupby("receiver_account")["sender_account"].nunique()
        out_cp = df.groupby("sender_account")["receiver_account"].nunique()
        all_ids = set(in_cnt.index) | set(out_cnt.index)
        freq = np.array([(in_cnt.get(a, 0) + out_cnt.get(a, 0)) / days for a in all_ids], dtype=float)
        cp_div = np.array([in_cp.get(a, 0) + out_cp.get(a, 0) for a in all_ids], dtype=float)
        ratio = np.array([out_sum.get(a, 0.0) / in_sum.get(a, 1.0) for a in all_ids if in_sum.get(a, 0.0) > 0], dtype=float)
        deg = cp_div.copy()
        return freq, cp_div, ratio, deg

    ref_freq, ref_cp, ref_ratio, ref_deg = acct_window_stats(ref_df, ref_days)
    rec_freq, rec_cp, rec_ratio, rec_deg = acct_window_stats(rec_df, rec_days)

    features = [
        ("Transaction Amount (INR)", ref_df["amount"].values, rec_df["amount"].values, "INR"),
        ("Transaction Frequency (tx/day/acct)", ref_freq, rec_freq, "tx/day"),
        ("Counterparty Diversity", ref_cp, rec_cp, "peers"),
        ("Outgoing / Incoming Ratio", ref_ratio, rec_ratio, "ratio"),
        ("Transaction Timing (Hour UTC)", ref_df["hour"].values, rec_df["hour"].values, "hour"),
        ("Network Degree (Window)", ref_deg, rec_deg, "deg"),
    ]
    drift_items = []
    for name, r_arr, c_arr, unit in features:
        psi = _compute_psi(r_arr, c_arr)
        r_mean = round(float(np.mean(r_arr)), 2) if len(r_arr) else None
        c_mean = round(float(np.mean(c_arr)), 2) if len(c_arr) else None
        shift_pct = (
            round(((c_mean - r_mean) / r_mean) * 100.0, 1)
            if (r_mean is not None and c_mean is not None and r_mean != 0)
            else None
        )
        drift_items.append({
            "feature": name,
            "unit": unit,
            "reference_mean": r_mean,
            "recent_mean": c_mean,
            "mean_shift_pct": shift_pct,
            "psi": psi,
            "status": _drift_status(psi),
        })

    # Account-type distribution across active senders
    type_map = dict(zip(accts_df["account_id"], accts_df["account_type"]))
    ref_types = Counter(type_map.get(a, "unknown") for a in ref_df["sender_account"])
    rec_types = Counter(type_map.get(a, "unknown") for a in rec_df["sender_account"])
    all_types = sorted(set(ref_types) | set(rec_types))
    acct_type_dist = [
        {
            "account_type": t,
            "reference_pct": round((ref_types.get(t, 0) / float(max(1, len(ref_df)))) * 100.0, 1),
            "recent_pct": round((rec_types.get(t, 0) / float(max(1, len(rec_df)))) * 100.0, 1),
        }
        for t in all_types
    ]

    # Weekly alert-rate (flagged tx share) trend
    valid_df["week"] = valid_df["dt"].dt.strftime("%Y-W%W")
    alert_trend = []
    for wk, grp in valid_df.groupby("week"):
        tot = len(grp)
        flg = int((grp["status"] == "flagged").sum())
        alert_trend.append({
            "week": wk,
            "tx_count": tot,
            "flagged_count": flg,
            "flagged_rate_pct": round((flg / float(max(1, tot))) * 100.0, 2),
        })

    latest_run = conn.execute("SELECT executed_at FROM detection_runs ORDER BY executed_at DESC LIMIT 1").fetchone()
    any_sig = any(d["status"] == "significant_drift" for d in drift_items)

    return {
        "available": True,
        "evaluated_at": now_utc_iso(),
        "last_detection_at": latest_run["executed_at"] if latest_run else None,
        "reference_window": {
            "start": str(ref_df["timestamp"].min()) if not ref_df.empty else None,
            "end": str(ref_df["timestamp"].max()) if not ref_df.empty else None,
            "tx_count": int(len(ref_df)),
        },
        "recent_window": {
            "start": str(rec_df["timestamp"].min()) if not rec_df.empty else None,
            "end": str(rec_df["timestamp"].max()) if not rec_df.empty else None,
            "tx_count": int(len(rec_df)),
        },
        "data_quality": {
            "score": quality_score,
            "total_transactions": total_rows,
            "missing_value_rate_pct": round(missing_rate * 100.0, 3),
            "invalid_amounts": invalid_amounts,
            "invalid_timestamps": invalid_ts,
            "duplicate_tx_ids": dup_ids,
        },
        "feature_drift": drift_items,
        "account_type_distribution": acct_type_dist,
        "alert_rate_trend": alert_trend[-16:],
        "overall_drift_status": "significant_drift" if any_sig else "normal_or_moderate_shift",
        "recent_labels_verified": False,
        "interpretation_note": (
            "Data drift (PSI >= 0.25) indicates that incoming transaction distributions differ from the historical "
            "reference window — it does NOT automatically mean fraud or model failure. Model performance degradation "
            "cannot be verified for live unlabelled transactions until verified investigator outcomes or labels exist."
        ),
    }


# --- Feature 9: Normal vs Suspicious Behaviour Comparison ---

def compute_behaviour_comparison(conn: sqlite3.Connection) -> Dict[str, Any]:
    legit_specs = [
        ("normal_retail_new_cp", "Retail Merchant (Many New Customers)", "Expected high count of first-time retail buyers with low pass-through ratio; volume alone does NOT raise risk."),
        ("normal_wholesale_suppliers", "Wholesale Business (New Suppliers)", "B2B entities regularly onboard new suppliers and customers across banks."),
        ("normal_2d_supplier", "Business (2-Day Supplier Settlement)", "Holding customer revenue for ~2 days before paying suppliers is routine working-capital settlement."),
        ("normal_aggregator", "Payment Aggregator", "High counterparty diversity and settlement forwarding are inherent to licensed payment aggregators."),
        ("normal_salary", "Salary Account", "Recurring payroll inflows followed by gradual living expenses show low network risk."),
        ("edge_new_business", "New Business (Limited History)", "Insufficient transaction history triggers neutral, low-confidence assessment rather than suspicion."),
    ]
    susp_specs = [
        ("multiple_source_collection", "Multiple-Source Collection", "Unrelated accounts pooled funds within 12h followed by a consolidated cross-bank exit."),
        ("rapid_onward", "Rapid Onward Transfer", "Incoming funds exited within minutes with minimal dwell time across banks."),
        ("delayed_2d_onward", "Delayed Onward Transfer (2 Days)", "Individual account held cross-bank funds ~2 days before forwarding nearly the entire balance."),
        ("circular_pattern", "Circular Transfer Pattern", "Repeated high-value directed loops moving funds back toward the originator across banks."),
        ("multi_hop_chain", "Multi-Hop Layering Network", "Sequential pass-through chain spanning multiple accounts and fictional banks."),
        ("partial_distribution", "Partial Fund Distribution", "Large incoming credit split into multiple partial cross-bank outgoing transfers inside 72h."),
        ("common_destination", "Repeated Common Destination", "Multiple distinct accounts repeatedly transferred funds into a non-merchant individual account."),
    ]

    all_signal_codes = [
        "MULTIPLE_SOURCE_COLLECTION",
        "RAPID_ONWARD_TRANSFER",
        "DELAYED_ONWARD_TRANSFER",
        "CIRCULAR_TRANSFER_PATTERN",
        "MULTI_HOP_LAYERING_CHAIN",
        "PARTIAL_FUND_DISTRIBUTION",
        "COMMON_DESTINATION_CONVERGENCE",
    ]

    def fetch_example(pattern_type: str, title: str, rationale: str, expected_group: str) -> Optional[Dict[str, Any]]:
        order = "DESC" if expected_group == "suspicious" else "ASC"
        row = conn.execute(
            f"""
            SELECT a.*, g.pattern_type, g.pattern_group
            FROM ground_truth_labels g
            JOIN accounts a ON a.account_id = g.account_id
            WHERE g.pattern_type = ?
            ORDER BY a.is_flagged {order}, a.risk_score {order}, a.account_id ASC
            LIMIT 1
            """,
            (pattern_type,),
        ).fetchone()
        if not row:
            return None
        aid = row["account_id"]
        in_r = conn.execute("SELECT COUNT(*) c, COALESCE(SUM(amount),0) s FROM transactions WHERE receiver_account=?", (aid,)).fetchone()
        out_r = conn.execute("SELECT COUNT(*) c, COALESCE(SUM(amount),0) s FROM transactions WHERE sender_account=?", (aid,)).fetchone()
        cps = conn.execute(
            "SELECT COUNT(DISTINCT CASE WHEN sender_account=? THEN receiver_account ELSE sender_account END) FROM transactions WHERE sender_account=? OR receiver_account=?",
            (aid, aid, aid),
        ).fetchone()[0]
        tx_span = conn.execute(
            "SELECT MIN(timestamp) mn, MAX(timestamp) mx FROM transactions WHERE sender_account=? OR receiver_account=?",
            (aid, aid),
        ).fetchone()
        reasons = _safe_json_list(row["reason_codes"])
        detected = sorted({str(x.get("code", "")) for x in reasons if x.get("weight", 0) > 0})
        absent = [c for c in all_signal_codes if c not in detected]
        return {
            "group": expected_group,
            "pattern_type": pattern_type,
            "title": title,
            "account_id": aid,
            "account_name": row["account_name"],
            "bank_code": row["bank_code"],
            "account_type": row["account_type"],
            "risk_score": float(row["risk_score"]),
            "risk_category": row["risk_category"],
            "is_flagged": bool(row["is_flagged"]),
            "incoming_count": int(in_r["c"] or 0),
            "incoming_value": round(float(in_r["s"] or 0.0), 2),
            "outgoing_count": int(out_r["c"] or 0),
            "outgoing_value": round(float(out_r["s"] or 0.0), 2),
            "counterparties": int(cps or 0),
            "first_tx": tx_span["mn"],
            "last_tx": tx_span["mx"],
            "cluster_id": row["cluster_id"],
            "signals_detected": detected,
            "signals_absent": absent[:4],
            "explanation": rationale,
        }

    legit = [ex for ex in (fetch_example(p, t, r, "legitimate") for p, t, r in legit_specs) if ex]
    susp = [ex for ex in (fetch_example(p, t, r, "suspicious") for p, t, r in susp_specs) if ex]
    return {
        "legitimate_examples": legit,
        "suspicious_examples": susp,
        "comparison_note": (
            "Two accounts with superficially similar volume or counterparty counts can receive different "
            "assessments based on account-type context, onward transfer timing, loop structure, and cross-bank network topology. "
            + OWNERSHIP_DISTINCTION_NOTICE
        ),
    }
