"""Advanced AML Intelligence Module for FlowGuard AI v4.0.

Provides three deterministic, explainable analytical engines:
  1. Delayed Onward Transfer Detection (0-1h, 1-24h, 1-3d, 4-7d, 8-30d, 31-90d)
     using transparent FIFO pooled-fund attribution (handles partial payouts,
     multiple incoming -> single outgoing, single incoming -> multiple outgoing).
     Explicitly labels pooled attributions as `possible_flow_relationship`.
  2. Multi-Account Coordination & Common Destination Detection (NetworkX),
     explicitly separating Connected Accounts, Potentially Coordinated Networks,
     and Verified Common Ownership (never inferred from transactions alone).
  3. New Counterparty Intelligence & Account-Type-Aware Historical Baselines
     (7 / 30 / 90 days) with insufficient-history protection.
"""

from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Set, Tuple

import networkx as nx
import numpy as np
import pandas as pd

# 6 explicit elapsed-time buckets
DELAY_BUCKETS = [
    ("0-1h", 0.0, 1.0),
    ("1-24h", 1.0, 24.0),
    ("1-3d", 24.0, 72.0),
    ("4-7d", 72.0, 168.0),
    ("8-30d", 168.0, 720.0),
    ("31-90d", 720.0, 2160.0),
]

# Account-type-aware baseline expectations (used for explanation & suppression, NOT guilt)
ACCOUNT_TYPE_PROFILES: Dict[str, Dict[str, Any]] = {
    "merchant": {
        "label": "Retail / Online Merchant",
        "high_new_cp_normal": True,
        "delayed_settlement_normal": True,
        "expected_max_out_in_ratio": 0.90,
        "min_history_txns": 10,
        "note": "Many first-time customers and periodic 1–5 day supplier/treasury payouts are normal for merchants.",
    },
    "aggregator": {
        "label": "Payment Aggregator",
        "high_new_cp_normal": True,
        "delayed_settlement_normal": True,
        "expected_max_out_in_ratio": 0.99,
        "min_history_txns": 12,
        "note": "High counterparty diversity and settlement pass-through are inherent to licensed payment aggregators.",
    },
    "business": {
        "label": "Business / Wholesale",
        "high_new_cp_normal": True,
        "delayed_settlement_normal": True,
        "expected_max_out_in_ratio": 0.95,
        "min_history_txns": 8,
        "note": "New suppliers, delayed invoice settlements (2–7 days), and multi-party payouts are common in B2B commerce.",
    },
    "salary": {
        "label": "Salary Account",
        "high_new_cp_normal": False,
        "delayed_settlement_normal": False,
        "expected_max_out_in_ratio": 1.05,
        "min_history_txns": 5,
        "note": "Regular recurring credits from a small number of employers followed by gradual living expenses are expected.",
    },
    "individual": {
        "label": "Individual Account",
        "high_new_cp_normal": False,
        "delayed_settlement_normal": False,
        "expected_max_out_in_ratio": 1.15,
        "min_history_txns": 5,
        "note": "Sudden unrelated incoming collections followed by 1–5 day near-full onward transfers merit review.",
    },
}


def _parse_dt(ts: str) -> Optional[datetime]:
    if not ts:
        return None
    s = str(ts).strip()
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(s)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def _bucket_for_hours(hours: float) -> Optional[str]:
    for label, lo, hi in DELAY_BUCKETS:
        if lo <= hours < hi or (label == "31-90d" and hours >= lo and hours <= hi):
            return label
    return None


def analyze_delayed_transfers_for_account(
    account_id: str,
    tx_rows: List[Dict[str, Any]],
    account_type: str = "individual",
    max_hours: float = 2160.0,
) -> Dict[str, Any]:
    """Perform FIFO pooled-fund delayed onward transfer analysis for one account.

    Handles:
      - Partial onward transfers
      - Multiple incoming payments combined into one outgoing payment
      - One incoming payment distributed across multiple outgoing payments
      - Remaining pool balance tracking

    Explicitly labels multi-incoming pooled matches as `possible_flow_relationship`.
    """
    ins: List[Dict[str, Any]] = []
    outs: List[Dict[str, Any]] = []
    for t in tx_rows:
        dt = _parse_dt(t["timestamp"])
        if not dt:
            continue
        rec = {**t, "_dt": dt, "remaining": float(t["amount"])}
        if t["receiver_account"] == account_id:
            ins.append(rec)
        elif t["sender_account"] == account_id:
            outs.append(rec)

    ins.sort(key=lambda x: x["_dt"])
    outs.sort(key=lambda x: x["_dt"])

    bucket_counts: Dict[str, int] = {lbl: 0 for lbl, _, _ in DELAY_BUCKETS}
    bucket_value: Dict[str, float] = {lbl: 0.0 for lbl, _, _ in DELAY_BUCKETS}
    flows: List[Dict[str, Any]] = []
    multi_in_combined = 0
    one_in_split = defaultdict(int)

    # FIFO pooled attribution
    pool_idx = 0
    total_matched_value = 0.0
    total_in_value = sum(float(x["amount"]) for x in ins)
    total_out_value = sum(float(x["amount"]) for x in outs)

    for out_tx in outs:
        out_rem = float(out_tx["amount"])
        out_dt = out_tx["_dt"]
        matched_in_count = 0

        # Advance past fully depleted incoming entries
        while pool_idx < len(ins) and ins[pool_idx]["remaining"] <= 0.01:
            pool_idx += 1

        j = pool_idx
        while j < len(ins) and out_rem > 0.01:
            in_tx = ins[j]
            if in_tx["_dt"] > out_dt:
                break
            elapsed_h = (out_dt - in_tx["_dt"]).total_seconds() / 3600.0
            if elapsed_h > max_hours or in_tx["remaining"] <= 0.01:
                j += 1
                continue
            alloc = min(in_tx["remaining"], out_rem)
            in_tx["remaining"] -= alloc
            out_rem -= alloc
            matched_in_count += 1
            one_in_split[in_tx["transaction_id"]] += 1
            total_matched_value += alloc

            bkt = _bucket_for_hours(elapsed_h)
            if bkt:
                bucket_counts[bkt] += 1
                bucket_value[bkt] = round(bucket_value[bkt] + alloc, 2)

            pct_of_in = round((alloc / float(in_tx["amount"])) * 100.0, 1)
            pct_out_vs_in = round((float(out_tx["amount"]) / float(in_tx["amount"])) * 100.0, 1)
            is_pooled = (float(out_tx["amount"]) != float(in_tx["amount"])) or len(ins) > 1

            flows.append({
                "incoming_tx_id": in_tx["transaction_id"],
                "incoming_timestamp": in_tx["timestamp"],
                "incoming_from": in_tx["sender_account"],
                "incoming_bank": in_tx["sender_bank"],
                "amount_received": round(float(in_tx["amount"]), 2),
                "receiving_account": account_id,
                "outgoing_tx_id": out_tx["transaction_id"],
                "outgoing_timestamp": out_tx["timestamp"],
                "next_account": out_tx["receiver_account"],
                "next_bank": out_tx["receiver_bank"],
                "amount_sent": round(float(out_tx["amount"]), 2),
                "allocated_amount": round(alloc, 2),
                "pct_of_incoming": pct_of_in,
                "pct_out_vs_in": pct_out_vs_in,
                "elapsed_hours": round(elapsed_h, 2),
                "elapsed_days": round(elapsed_h / 24.0, 2),
                "bucket": bkt or "outside",
                "is_partial": alloc < float(in_tx["amount"]) * 0.92,
                "attribution_type": "possible_flow_relationship" if is_pooled else "direct_match",
                "note": (
                    f"{'Possible pooled flow' if is_pooled else 'Direct amount match'}: "
                    f"₹{alloc:,.0f} ({pct_of_in}% of incoming) moved after "
                    f"{elapsed_h:.1f}h ({elapsed_h/24.0:.1f}d)."
                ),
            })
            j += 1

        if matched_in_count >= 2:
            multi_in_combined += 1

    # Flagged delayed relay summary (1-7 days, high retention ratio, non-merchant context)
    profile = ACCOUNT_TYPE_PROFILES.get(account_type, ACCOUNT_TYPE_PROFILES["individual"])
    delayed_1_7_flows = [
        f for f in flows
        if f["bucket"] in ("1-3d", "4-7d") and f["pct_of_incoming"] >= 70.0
    ]
    rapid_0_24_flows = [
        f for f in flows
        if f["bucket"] in ("0-1h", "1-24h") and f["pct_of_incoming"] >= 70.0
    ]

    remaining_pool_balance = round(sum(max(0.0, float(x["remaining"])) for x in ins), 2)
    split_events = sum(1 for c in one_in_split.values() if c >= 2)
    pass_through_pct = round((total_matched_value / total_in_value) * 100.0, 1) if total_in_value > 0 else 0.0

    # Respect account type: delayed settlement is normal for merchants/businesses/aggregators
    is_delayed_relay_suspicious = (
        not profile["delayed_settlement_normal"]
        and len(delayed_1_7_flows) >= 1
        and pass_through_pct >= 75.0
    )

    return {
        "account_id": account_id,
        "account_type": account_type,
        "delayed_settlement_normal": profile["delayed_settlement_normal"],
        "total_incoming_value": round(total_in_value, 2),
        "total_outgoing_value": round(total_out_value, 2),
        "total_matched_value": round(total_matched_value, 2),
        "remaining_unmatched_inflow": remaining_pool_balance,
        "overall_pass_through_pct": pass_through_pct,
        "multi_incoming_combined_count": multi_in_combined,
        "one_incoming_split_count": split_events,
        "rapid_0_24h_count": len(rapid_0_24_flows),
        "delayed_1_7d_count": len(delayed_1_7_flows),
        "is_delayed_relay_suspicious": is_delayed_relay_suspicious,
        "buckets": [
            {"bucket": lbl, "count": bucket_counts[lbl], "value": bucket_value[lbl]}
            for lbl, _, _ in DELAY_BUCKETS
        ],
        "flows": sorted(flows, key=lambda x: (-x["pct_of_incoming"], x["elapsed_hours"]))[:40],
        "attribution_disclaimer": (
            "Because funds are pooled inside bank accounts, matched flows with multiple incoming "
            "or partial outgoing transfers are labelled `possible_flow_relationship`, not proven tracing."
        ),
    }


def analyze_new_counterparties(
    account_id: str,
    tx_rows: List[Dict[str, Any]],
    account_type: str = "individual",
    flagged_accounts: Optional[Set[str]] = None,
    recent_days: int = 30,
) -> Dict[str, Any]:
    """Analyse first-time vs returning counterparties using account-type-aware baselines."""
    flagged_set = flagged_accounts or set()
    profile = ACCOUNT_TYPE_PROFILES.get(account_type, ACCOUNT_TYPE_PROFILES["individual"])

    parsed = []
    for t in tx_rows:
        dt = _parse_dt(t["timestamp"])
        if dt:
            parsed.append((t, dt))
    parsed.sort(key=lambda x: x[1])

    if not parsed:
        return {
            "account_id": account_id,
            "account_type": account_type,
            "profile_label": profile["label"],
            "confidence": "low",
            "insufficient_data": True,
            "explanation": "Insufficient transaction history for counterparty baseline.",
            "first_time_count": 0,
            "returning_count": 0,
            "new_counterparties_recent": 0,
            "new_counterparty_value": 0.0,
            "flagged_counterparties": [],
            "counterparties": [],
        }

    ref_dt = parsed[-1][1]
    cutoff = ref_dt - timedelta(days=recent_days)

    cp_stats: Dict[str, Dict[str, Any]] = {}
    for t, dt in parsed:
        is_out = t["sender_account"] == account_id
        cp = t["receiver_account"] if is_out else t["sender_account"]
        cp_bank = t["receiver_bank"] if is_out else t["sender_bank"]
        amt = float(t["amount"])
        st = cp_stats.setdefault(cp, {
            "account_id": cp,
            "bank_code": cp_bank,
            "first_seen": dt,
            "last_seen": dt,
            "tx_count": 0,
            "in_count": 0,
            "out_count": 0,
            "total_value": 0.0,
            "in_value": 0.0,
            "out_value": 0.0,
            "is_in_flagged_network": cp in flagged_set,
        })
        st["last_seen"] = dt
        st["tx_count"] += 1
        st["total_value"] = round(st["total_value"] + amt, 2)
        if is_out:
            st["out_count"] += 1
            st["out_value"] = round(st["out_value"] + amt, 2)
        else:
            st["in_count"] += 1
            st["in_value"] = round(st["in_value"] + amt, 2)

    first_time = [v for v in cp_stats.values() if v["tx_count"] == 1]
    returning = [v for v in cp_stats.values() if v["tx_count"] >= 2]
    new_recent = [v for v in cp_stats.values() if v["first_seen"] >= cutoff]
    flagged_cps = [v["account_id"] for v in cp_stats.values() if v["is_in_flagged_network"]]

    insufficient = len(parsed) < profile["min_history_txns"]
    confidence = "low" if insufficient else ("high" if len(parsed) >= 25 else "medium")

    new_cp_value = round(sum(v["total_value"] for v in new_recent), 2)
    diversity_ratio = round(len(cp_stats) / max(1, len(parsed)), 2)

    # First-time transactions NEVER automatically raise risk!
    if insufficient:
        assessment = "neutral_insufficient_history"
        explanation = (
            f"Account has only {len(parsed)} recorded transaction(s) (minimum {profile['min_history_txns']} "
            f"recommended for {profile['label']}). Using neutral, low-confidence assessment."
        )
    elif profile["high_new_cp_normal"]:
        assessment = "normal_for_account_type"
        explanation = (
            f"{len(first_time)} first-time and {len(returning)} returning counterparties observed. "
            f"{profile['note']} New counterparties alone do NOT increase risk."
        )
    elif len(flagged_cps) >= 2:
        assessment = "review_flagged_counterparty_links"
        explanation = (
            f"Connected to {len(flagged_cps)} counterparty account(s) inside elevated-risk networks. "
            "New counterparties alone are normal; review is driven by linked suspicious activity."
        )
    elif len(new_recent) >= 6 and sum(v["in_count"] for v in new_recent) >= 5:
        assessment = "elevated_unusual_collections"
        explanation = (
            f"Individual/salary account received payments from {len(new_recent)} newly seen counterparties "
            f"in the last {recent_days} days. Worth reviewing alongside onward transfer timing."
        )
    else:
        assessment = "normal"
        explanation = (
            f"Counterparty growth ({len(new_recent)} new in last {recent_days}d) appears consistent with "
            f"normal {profile['label'].lower()} activity."
        )

    cp_list = [
        {
            "account_id": v["account_id"],
            "bank_code": v["bank_code"],
            "tx_count": v["tx_count"],
            "total_value": v["total_value"],
            "in_value": v["in_value"],
            "out_value": v["out_value"],
            "first_seen": v["first_seen"].isoformat(),
            "last_seen": v["last_seen"].isoformat(),
            "is_first_time": v["tx_count"] == 1,
            "is_new_recent": v["first_seen"] >= cutoff,
            "is_in_flagged_network": v["is_in_flagged_network"],
        }
        for v in sorted(cp_stats.values(), key=lambda x: -x["total_value"])[:25]
    ]

    return {
        "account_id": account_id,
        "account_type": account_type,
        "profile_label": profile["label"],
        "profile_note": profile["note"],
        "confidence": confidence,
        "insufficient_data": insufficient,
        "assessment": assessment,
        "explanation": explanation,
        "total_unique_counterparties": len(cp_stats),
        "first_time_count": len(first_time),
        "returning_count": len(returning),
        "new_counterparties_recent": len(new_recent),
        "new_counterparty_value": new_cp_value,
        "diversity_ratio": diversity_ratio,
        "flagged_counterparties": flagged_cps[:15],
        "counterparties": cp_list,
    }


def compute_historical_baselines(
    account_id: str,
    tx_rows: List[Dict[str, Any]],
    account_type: str = "individual",
) -> Dict[str, Any]:
    """Compute historical account baselines across 7, 30, and 90-day windows."""
    profile = ACCOUNT_TYPE_PROFILES.get(account_type, ACCOUNT_TYPE_PROFILES["individual"])
    parsed = []
    for t in tx_rows:
        dt = _parse_dt(t["timestamp"])
        if dt:
            parsed.append((t, dt))

    if not parsed:
        empty = {"window_days": 0, "tx_count": 0, "sufficient_data": False}
        return {"account_id": account_id, "account_type": account_type, "windows": {"7d": empty, "30d": empty, "90d": empty}}

    ref_dt = max(dt for _, dt in parsed)
    windows: Dict[str, Any] = {}
    for days in (7, 30, 90):
        start = ref_dt - timedelta(days=days)
        sub = [(t, dt) for t, dt in parsed if dt >= start]
        amts = [float(t["amount"]) for t, _ in sub]
        in_txs = [t for t, _ in sub if t["receiver_account"] == account_id]
        out_txs = [t for t, _ in sub if t["sender_account"] == account_id]
        in_val = sum(float(t["amount"]) for t in in_txs)
        out_val = sum(float(t["amount"]) for t in out_txs)
        cps = {t["sender_account"] if t["receiver_account"] == account_id else t["receiver_account"] for t, _ in sub}
        hours = Counter(dt.hour for _, dt in sub)
        top_hours = [f"{h:02d}:00" for h, _ in hours.most_common(3)]
        sufficient = len(sub) >= profile["min_history_txns"]
        windows[f"{days}d"] = {
            "window_days": days,
            "tx_count": len(sub),
            "incoming_count": len(in_txs),
            "outgoing_count": len(out_txs),
            "avg_amount": round(float(np.mean(amts)), 2) if amts else 0.0,
            "median_amount": round(float(np.median(amts)), 2) if amts else 0.0,
            "avg_daily_value": round((in_val + out_val) / float(days), 2),
            "counterparty_diversity": len(cps),
            "typical_hours": top_hours,
            "tx_per_day": round(len(sub) / float(days), 2),
            "in_out_ratio": round(out_val / in_val, 2) if in_val > 0 else 0.0,
            "sufficient_data": sufficient,
            "confidence_note": "Sufficient baseline" if sufficient else f"Insufficient history ({len(sub)}/{profile['min_history_txns']} min txns for {profile['label']})",
        }

    return {
        "account_id": account_id,
        "account_type": account_type,
        "profile_label": profile["label"],
        "reference_timestamp": ref_dt.isoformat(),
        "windows": windows,
    }


def detect_coordinated_networks(conn) -> Dict[str, Any]:
    """Detect potentially coordinated cross-bank networks & common destinations.

    Explicitly separates:
      A. Connected accounts (raw transaction adjacency)
      B. Potentially coordinated transaction network (pattern evidence)
      C. Verified common ownership (NEVER inferred from transaction data alone)
    """
    accts_df = pd.read_sql_query(
        "SELECT account_id, account_name, bank_code, account_type, risk_score, risk_category, is_flagged FROM accounts",
        conn,
    )
    tx_df = pd.read_sql_query(
        """
        SELECT transaction_id, sender_account, receiver_account, sender_bank, receiver_bank,
               amount, timestamp, status
        FROM transactions
        ORDER BY timestamp ASC
        """,
        conn,
    )
    if accts_df.empty or tx_df.empty:
        return {"groups": [], "common_destinations": [], "delayed_network_links": []}

    acct_map = {r["account_id"]: r for _, r in accts_df.iterrows()}
    flagged_ids = set(accts_df.loc[accts_df["is_flagged"] == 1, "account_id"].tolist())
    merchant_ids = set(accts_df.loc[accts_df["account_type"].isin(["merchant", "aggregator"]), "account_id"].tolist())

    # 1. Common Destinations (multiple non-merchant accounts converging to same non-merchant destination)
    senders_by_dest: Dict[str, Set[str]] = defaultdict(set)
    tx_by_dest: Dict[str, List[Any]] = defaultdict(list)
    for r in tx_df.itertuples(index=False):
        if r.receiver_account in merchant_ids:
            continue
        senders_by_dest[r.receiver_account].add(r.sender_account)
        tx_by_dest[r.receiver_account].append(r)

    common_dests = []
    for dest, senders in senders_by_dest.items():
        if len(senders) >= 4:
            susp_senders = [s for s in senders if s in flagged_ids]
            d_txs = tx_by_dest[dest]
            banks = sorted({acct_map[s]["bank_code"] for s in senders if s in acct_map} | ({acct_map[dest]["bank_code"]} if dest in acct_map else set()))
            tot_val = round(sum(float(x.amount) for x in d_txs), 2)
            # Only elevate if either destination is flagged OR >= 2 senders are flagged OR concentrated >= 5 senders in non-business
            if dest in flagged_ids or len(susp_senders) >= 2:
                common_dests.append({
                    "destination_account": dest,
                    "destination_name": str(acct_map[dest]["account_name"]) if dest in acct_map else dest,
                    "bank_code": str(acct_map[dest]["bank_code"]) if dest in acct_map else "UNK",
                    "risk_category": str(acct_map[dest]["risk_category"]) if dest in acct_map else "Low Risk",
                    "sender_count": len(senders),
                    "flagged_sender_count": len(susp_senders),
                    "banks_represented": len(banks),
                    "banks": banks,
                    "tx_count": len(d_txs),
                    "total_value": tot_val,
                    "first_tx": d_txs[0].timestamp,
                    "last_tx": d_txs[-1].timestamp,
                    "sample_senders": sorted(senders)[:8],
                    "explanation": (
                        f"{len(senders)} distinct accounts across {len(banks)} banks transferred "
                        f"₹{tot_val:,.0f} into {dest} ({len(susp_senders)} sender(s) elevated risk). "
                        "Shared destination is a potential coordination lead — NOT proof of common ownership."
                    ),
                })
    common_dests.sort(key=lambda x: (-x["flagged_sender_count"], -x["total_value"]))

    # 2. Enriched Coordinated Groups built from flagged connected components
    G = nx.DiGraph()
    edge_counts: Dict[Tuple[str, str], int] = defaultdict(int)
    for r in tx_df.itertuples(index=False):
        G.add_edge(r.sender_account, r.receiver_account)
        edge_counts[(r.sender_account, r.receiver_account)] += 1

    sub_u = G.to_undirected().subgraph(flagged_ids)
    groups = []
    for idx, comp in enumerate(sorted(nx.connected_components(sub_u), key=lambda c: -len(c)), start=1):
        if len(comp) < 2:
            continue
        members = sorted(comp)
        comp_tx = tx_df[tx_df["sender_account"].isin(comp) | tx_df["receiver_account"].isin(comp)]
        internal_tx = tx_df[tx_df["sender_account"].isin(comp) & tx_df["receiver_account"].isin(comp)]
        banks = sorted({str(acct_map[m]["bank_code"]) for m in members if m in acct_map})
        tot_in = float(comp_tx[comp_tx["receiver_account"].isin(comp)]["amount"].sum())
        tot_out = float(comp_tx[comp_tx["sender_account"].isin(comp)]["amount"].sum())
        repeated_rels = sum(1 for (u, v), cnt in edge_counts.items() if u in comp and v in comp and cnt >= 2)
        common_d_in_group = sum(1 for m in members if len(senders_by_dest.get(m, set()) & comp) >= 2)
        sub_dir = G.subgraph(comp)
        has_cycle = any(len(scc) >= 3 for scc in nx.strongly_connected_components(sub_dir))
        avg_risk = round(float(np.mean([float(acct_map[m]["risk_score"]) for m in members if m in acct_map])), 1)

        patterns = []
        if has_cycle:
            patterns.append("CIRCULAR_STRUCTURE")
        if common_d_in_group >= 1:
            patterns.append("COMMON_DESTINATION_CONVERGENCE")
        if repeated_rels >= 1:
            patterns.append("REPEATED_PATH")
        if len(members) >= 4 and len(banks) >= 2:
            patterns.append("CROSS_BANK_NETWORK_CLUSTER")
        if not patterns:
            patterns.append("CONNECTED_ELEVATED_RISK")

        groups.append({
            "group_id": f"GRP-{idx:03d}",
            "account_count": len(members),
            "banks_represented": len(banks),
            "banks": banks,
            "transaction_count": int(len(internal_tx)),
            "total_incoming_value": round(tot_in, 2),
            "total_outgoing_value": round(tot_out, 2),
            "common_destinations": common_d_in_group,
            "repeated_relationships": repeated_rels,
            "first_observed_tx": str(internal_tx["timestamp"].min()) if not internal_tx.empty else "",
            "last_observed_tx": str(internal_tx["timestamp"].max()) if not internal_tx.empty else "",
            "suspicious_flow_patterns": patterns,
            "group_risk_score": avg_risk,
            "member_accounts": members,
            # Mandatory 3-concept distinction!
            "classification": {
                "connected_accounts": len(members),
                "potentially_coordinated_network": len(patterns) >= 2 or len(members) >= 3,
                "verified_common_ownership": False,
                "ownership_note": "No separately authorized identity evidence loaded; transaction links never prove common ownership.",
            },
            "explanation": (
                f"Group {f'GRP-{idx:03d}'} links {len(members)} accounts across {len(banks)} banks "
                f"({len(internal_tx)} internal transfers, ₹{internal_tx['amount'].sum():,.0f}). "
                f"Observed structural signals: {', '.join(patterns)}. "
                "Requires human review — connectivity alone does not prove coordination or criminal intent."
            ),
        })

    # 3. Sample of notable delayed flows (1-7 days) across non-merchant flagged accounts
    delayed_links = []
    for aid in sorted(flagged_ids)[:18]:
        a_type = str(acct_map[aid]["account_type"]) if aid in acct_map else "individual"
        sub_rows = tx_df[(tx_df["sender_account"] == aid) | (tx_df["receiver_account"] == aid)].to_dict(orient="records")
        dres = analyze_delayed_transfers_for_account(aid, sub_rows, account_type=a_type)
        for fl in dres["flows"]:
            if fl["bucket"] in ("1-3d", "4-7d") and fl["pct_of_incoming"] >= 70.0:
                delayed_links.append(fl)
                if len(delayed_links) >= 25:
                    break
        if len(delayed_links) >= 25:
            break

    return {
        "groups": groups[:20],
        "common_destinations": common_dests[:15],
        "delayed_network_links": delayed_links,
        "distinction_notice": (
            "FlowGuard AI strictly distinguishes: (A) Connected accounts, "
            "(B) Potentially coordinated transaction networks, and "
            "(C) Verified common ownership (never inferred from transactions alone)."
        ),
    }
