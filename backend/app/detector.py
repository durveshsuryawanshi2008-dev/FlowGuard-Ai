"""Explainable graph analytics and mule network detection engine for FlowGuard AI.

Uses NetworkX for directed multi-bank graph analysis, transparent rule-based scoring
with merchant-aware false-positive suppression, and optional Scikit-learn Isolation
Forest anomaly scoring.

IMPORTANT: This engine NEVER reads `ground_truth_labels` when computing account
features, risk scores, or clusters. Labels are read ONLY after scoring completes
for unbiased evaluation metrics (precision, recall, F1, confusion matrix).
"""

import json
import sqlite3
import time
import uuid
from collections import defaultdict
from datetime import datetime
from typing import Any, Dict, List, Optional, Set, Tuple

import networkx as nx
import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest
from sklearn.preprocessing import StandardScaler


from .risk_config import DEFAULT_THRESHOLDS, ENGINE_VERSION
from .time_utils import now_utc_iso


def _iso_now() -> str:
    return now_utc_iso()


def _safe_div(num: float, den: float) -> float:
    return float(num) / float(den) if den > 0 else 0.0


def _compute_rapid_passthrough(
    in_events: List[Tuple[datetime, float, str]],
    out_events: List[Tuple[datetime, float, str]],
    window_minutes: int = 120,
) -> Tuple[float, float, int]:
    """Measure how rapidly received funds are forwarded outward.

    Returns:
        (rapid_ratio, avg_dwell_minutes, rapid_matches)
    """
    if not in_events or not out_events:
        return 0.0, 0.0, 0

    in_sorted = sorted(in_events, key=lambda x: x[0])
    out_sorted = sorted(out_events, key=lambda x: x[0])
    used_out: Set[int] = set()
    dwell_times: List[float] = []
    matched_volume = 0.0
    total_in = sum(amt for _, amt, _ in in_sorted)

    for in_ts, in_amt, _ in in_sorted:
        for idx, (out_ts, out_amt, _) in enumerate(out_sorted):
            if idx in used_out:
                continue
            delta_min = (out_ts - in_ts).total_seconds() / 60.0
            if delta_min < 0:
                continue
            if delta_min > window_minutes:
                break
            # Check value preservation (within 50%..115% for pass-through/consolidation)
            if out_amt >= in_amt * 0.50:
                used_out.add(idx)
                dwell_times.append(delta_min)
                matched_volume += min(in_amt, out_amt)
                break

    rapid_ratio = min(1.0, _safe_div(matched_volume, total_in))
    avg_dwell = float(np.mean(dwell_times)) if dwell_times else 0.0
    return rapid_ratio, avg_dwell, len(dwell_times)


def _compute_fan_in_burst(
    in_events: List[Tuple[datetime, float, str]],
    out_events: List[Tuple[datetime, float, str]],
    in_window_hours: int = 12,
    out_window_hours: int = 4,
    min_window_total: float = 25000.0,
) -> Tuple[int, float, Dict[str, float], float]:
    """Detect multiple distinct incoming sources followed by a rapid consolidated payout.

    Returns:
        (best_sources, best_out_ratio, best_sender_amounts, best_window_total)
    """
    if len(in_events) < 3 or not out_events:
        return 0, 0.0, {}, 0.0

    in_sorted = sorted(in_events, key=lambda x: x[0])
    out_sorted = sorted(out_events, key=lambda x: x[0])
    best_sources = 0
    best_out_ratio = 0.0
    best_sender_amounts: Dict[str, float] = {}
    best_window_total = 0.0

    for out_ts, out_amt, _ in out_sorted:
        recent_senders: Dict[str, float] = defaultdict(float)
        recent_in_total = 0.0
        latest_in: Optional[datetime] = None
        for in_ts, in_amt, sender in in_sorted:
            diff_hr = (out_ts - in_ts).total_seconds() / 3600.0
            if 0 <= diff_hr <= in_window_hours:
                recent_senders[sender] += in_amt
                recent_in_total += in_amt
                if latest_in is None or in_ts > latest_in:
                    latest_in = in_ts
        if len(recent_senders) >= 3 and recent_in_total >= min_window_total and latest_in is not None:
            ratio = out_amt / recent_in_total
            # True fan-in consolidation clears ~60%-130% of the recent collected pool,
            # NOT an unrelated merchant supplier payout that is 5x-15x larger than 3 retail coffees.
            if 0.60 <= ratio <= 1.30 and (out_ts - latest_in).total_seconds() / 3600.0 <= out_window_hours:
                if len(recent_senders) > best_sources or (
                    len(recent_senders) == best_sources
                    and abs(ratio - 0.95) < abs(best_out_ratio - 0.95)
                ):
                    best_sources = len(recent_senders)
                    best_out_ratio = round(ratio, 3)
                    best_sender_amounts = dict(recent_senders)
                    best_window_total = round(recent_in_total, 2)

    return best_sources, best_out_ratio, best_sender_amounts, best_window_total


def _compute_partial_distribution(
    in_events: List[Tuple[datetime, float, str]],
    out_events: List[Tuple[datetime, float, str]],
    out_banks: List[str],
    window_hours: float = 72.0,
    min_inflow: float = 40000.0,
) -> Tuple[int, float, float]:
    """Detect 1 large incoming credit split into >= 3 partial cross-bank outgoing transfers.

    Returns:
        (best_leg_count, best_sum_ratio, best_inflow_amount)
    """
    if not in_events or len(out_events) < 3:
        return 0, 0.0, 0.0

    out_with_bank = sorted(
        [(ts, amt, dst, out_banks[i]) for i, (ts, amt, dst) in enumerate(out_events)],
        key=lambda x: x[0],
    )
    best_legs = 0
    best_ratio = 0.0
    best_in = 0.0

    for in_ts, in_amt, src in in_events:
        if in_amt < min_inflow:
            continue
        legs = []
        distinct_dsts: Set[str] = set()
        distinct_banks: Set[str] = set()
        for out_ts, out_amt, dst, dst_bank in out_with_bank:
            if dst == src:
                continue
            dh = (out_ts - in_ts).total_seconds() / 3600.0
            if dh < 0:
                continue
            if dh > window_hours:
                break
            # Each partial leg must be smaller than 60% of the parent inflow (true splitting)
            if 0 < out_amt <= in_amt * 0.60:
                legs.append(out_amt)
                distinct_dsts.add(dst)
                distinct_banks.add(dst_bank)
        if len(legs) >= 3 and len(distinct_dsts) >= 3 and len(distinct_banks) >= 2:
            total_out = sum(legs)
            ratio = total_out / in_amt
            if 0.75 <= ratio <= 1.08 and len(distinct_dsts) > best_legs:
                best_legs = len(distinct_dsts)
                best_ratio = round(ratio, 3)
                best_in = round(in_amt, 2)

    return best_legs, best_ratio, best_in


def _detect_merchant_profile(
    acct_type: str,
    unique_senders: int,
    unique_receivers: int,
    total_in: float,
    total_out: float,
    in_tx_count: int,
    out_tx_count: int,
    cycle_hits: int,
    rapid_ratio: float,
    repeat_senders: int = 0,
) -> bool:
    """Identify legitimate high-volume merchant behavior purely from behavioral signals.

    A merchant typically receives many small payments from diverse buyers, has very low
    outbound-to-inbound volume ratio, participates in zero circular loops, and does
    not rapidly bounce received funds 1:1.

    CRITICAL: Pure individual/salary collection sinks with repeated high-value inflows
    and zero outgoing merchant activity MUST NOT be misclassified as merchants.
    """
    out_in_ratio = _safe_div(total_out, total_in)
    avg_in_amt = _safe_div(total_in, max(1, in_tx_count))
    behavioral_merchant = (
        acct_type not in ("individual", "salary")
        and in_tx_count >= 10
        and unique_senders >= 6
        and out_in_ratio <= 0.45
        and cycle_hits == 0
        and rapid_ratio < 0.25
        and out_tx_count <= max(5, in_tx_count * 0.25)
    ) or (
        # Allow true retail-like individual accounts ONLY when average inflow is genuinely small
        # retail tickets, there is active outgoing spend/settlement, and NOT repeated large transfers
        in_tx_count >= 15
        and unique_senders >= 12
        and out_tx_count >= 1
        and avg_in_amt <= 15000.0
        and repeat_senders < 4
        and out_in_ratio <= 0.45
        and cycle_hits == 0
        and rapid_ratio < 0.25
    )
    # Declared merchants/aggregators with many diverse buyers and zero circular/rapid-relay behavior
    # are protected even if they process large total rupee volume or periodic payouts.
    declared_clean_merchant = (
        acct_type in ("merchant", "aggregator")
        and cycle_hits == 0
        and rapid_ratio < 0.35
        and (out_in_ratio <= 0.99 or (unique_senders >= 6 and out_tx_count <= max(5, in_tx_count * 0.35)))
    )
    return behavioral_merchant or declared_clean_merchant


def run_detection(
    conn: sqlite3.Connection,
    use_isolation_forest: bool = True,
    medium_threshold: float = 38.0,
    high_threshold: float = 68.0,
    alert_status_reset: bool = True,
) -> Dict[str, Any]:
    """Execute full graph detection, clustering, alert generation, and evaluation."""
    t0 = time.perf_counter()

    # Load ONLY operational tables (never ground_truth_labels!)
    accounts_df = pd.read_sql_query(
        """
        SELECT account_id, account_name, bank_code, account_type, kyc_verified, opened_date, dataset_source
        FROM accounts
        """,
        conn,
    )
    tx_df = pd.read_sql_query(
        """
        SELECT transaction_id, sender_account, receiver_account, sender_bank,
               receiver_bank, amount, timestamp, status, channel
        FROM transactions
        ORDER BY timestamp ASC
        """,
        conn,
    )

    if accounts_df.empty or tx_df.empty:
        return {
            "run_id": None,
            "message": "Dataset is empty. Generate synthetic data or upload a CSV first.",
            "accounts_analyzed": int(len(accounts_df)),
            "transactions_analyzed": int(len(tx_df)),
            "flagged_accounts": 0,
            "clusters_detected": 0,
        }

    tx_df["dt"] = pd.to_datetime(tx_df["timestamp"], errors="coerce")
    tx_df = tx_df.dropna(subset=["dt"])

    # Build directed graph (aggregated weights for topology & centrality)
    G = nx.DiGraph()
    for _, row in accounts_df.iterrows():
        G.add_node(row["account_id"], bank_code=row["bank_code"], account_type=row["account_type"])

    in_events: Dict[str, List[Tuple[datetime, float, str]]] = defaultdict(list)
    out_events: Dict[str, List[Tuple[datetime, float, str]]] = defaultdict(list)
    out_event_banks: Dict[str, List[str]] = defaultdict(list)
    acct_tx_ids: Dict[str, List[Tuple[datetime, float, str, str]]] = defaultdict(list)
    acct_banks_touched: Dict[str, Set[str]] = defaultdict(set)
    acct_amounts: Dict[str, List[float]] = defaultdict(list)
    acct_all_ts: Dict[str, List[datetime]] = defaultdict(list)
    cross_bank_tx: Dict[str, int] = defaultdict(int)
    total_tx_by_acct: Dict[str, int] = defaultdict(int)

    for row in tx_df.itertuples(index=False):
        s = row.sender_account
        r = row.receiver_account
        amt = float(row.amount)
        ts = row.dt.to_pydatetime()
        sb = row.sender_bank
        rb = row.receiver_bank
        txid = row.transaction_id

        if G.has_edge(s, r):
            G[s][r]["weight"] += amt
            G[s][r]["count"] += 1
        else:
            G.add_edge(s, r, weight=amt, count=1)

        in_events[r].append((ts, amt, s))
        out_events[s].append((ts, amt, r))
        out_event_banks[s].append(rb)
        acct_tx_ids[s].append((ts, amt, r, txid))
        acct_tx_ids[r].append((ts, amt, s, txid))
        acct_banks_touched[s].add(rb)
        acct_banks_touched[r].add(sb)
        acct_banks_touched[s].add(sb)
        acct_banks_touched[r].add(rb)
        acct_amounts[s].append(amt)
        acct_amounts[r].append(amt)
        acct_all_ts[s].append(ts)
        acct_all_ts[r].append(ts)
        total_tx_by_acct[s] += 1
        total_tx_by_acct[r] += 1
        if sb != rb:
            cross_bank_tx[s] += 1
            cross_bank_tx[r] += 1

    # Graph centrality & cycle detection (bounded length <= 6 for fast performance)
    pagerank = nx.pagerank(G, alpha=0.85, weight="weight") if len(G) > 0 else {}
    undirected = G.to_undirected()
    betweenness = nx.betweenness_centrality(G, normalized=True) if len(G) <= 450 else {n: 0.0 for n in G.nodes()}

    # Global amount percentiles for unusual amount pattern checks
    global_p75 = float(np.percentile(tx_df["amount"].values, 75))
    global_p90 = float(np.percentile(tx_df["amount"].values, 90))
    global_p95 = float(np.percentile(tx_df["amount"].values, 95))
    span_days = max(1.0, (tx_df["dt"].max() - tx_df["dt"].min()).total_seconds() / 86400.0)
    median_tx_per_day = float(np.median([len(v) / span_days for v in acct_all_ts.values()])) if acct_all_ts else 1.0

    # --- Build focused HIGH-CONFIDENCE graph for circular loops (avoid random P2P/merchant triangles in 25k+ graphs) ---
    cycle_graph = nx.DiGraph()
    for u, v, edata in G.edges(data=True):
        avg_edge_amt = float(edata["weight"]) / max(1, int(edata["count"]))
        if int(edata["count"]) >= 2 and avg_edge_amt >= max(global_p90, 50000.0):
            cycle_graph.add_edge(u, v, weight=edata["weight"], count=edata["count"])

    sccs = [scc for scc in nx.strongly_connected_components(cycle_graph) if len(scc) >= 3]
    cycle_members: Dict[str, int] = defaultdict(int)
    cycle_groups: List[Set[str]] = []
    for scc in sccs:
        sub = cycle_graph.subgraph(scc)
        try:
            found_cycles = []
            for idx, cyc in enumerate(nx.simple_cycles(sub)):
                if len(cyc) <= 6:
                    found_cycles.append(cyc)
                if idx >= 80:
                    break
        except Exception:
            found_cycles = []
        if found_cycles:
            group_nodes: Set[str] = set()
            for cyc in found_cycles:
                for node in cyc:
                    cycle_members[node] += 1
                    group_nodes.add(node)
            if group_nodes:
                cycle_groups.append(group_nodes)

    acct_meta = {r["account_id"]: r for _, r in accounts_df.iterrows()}

    # --- Build temporal rapid-transfer subgraph for multi-account mule chains ---
    # Requires tight dwell (<= 60 min), tight value preservation (78%-112%), and elevated value (>= global_p75)
    # so accidental tiny everyday P2P splits do not merge into a giant fake component.
    rapid_chain_graph = nx.DiGraph()
    min_chain_amt = max(2500.0, global_p75 * 1.15)
    for acct_id in accounts_df["account_id"].tolist():
        ins = sorted(in_events.get(acct_id, []), key=lambda x: x[0])
        outs = sorted(out_events.get(acct_id, []), key=lambda x: x[0])
        if not ins or not outs:
            continue
        for in_ts, in_amt, src in ins:
            if in_amt < min_chain_amt:
                continue
            for out_ts, out_amt, dst in outs:
                if src == dst or src == acct_id or dst == acct_id:
                    continue
                delta_min = (out_ts - in_ts).total_seconds() / 60.0
                if delta_min < 0:
                    continue
                if delta_min > 60:
                    break
                ratio = out_amt / in_amt if in_amt > 0 else 0.0
                if 0.78 <= ratio <= 1.12:
                    rapid_chain_graph.add_edge(src, acct_id, dt=delta_min)
                    rapid_chain_graph.add_edge(acct_id, dst, dt=delta_min)

    chain_component_by_acct: Dict[str, Dict[str, Any]] = {}
    for comp in nx.weakly_connected_components(rapid_chain_graph):
        if len(comp) >= 3:
            sub = rapid_chain_graph.subgraph(comp)
            banks_in_chain = sorted({str(acct_meta[n]["bank_code"]) for n in comp if n in acct_meta})
            if len(banks_in_chain) >= 2 or len(comp) >= 4:
                try:
                    longest_len = nx.dag_longest_path_length(sub) if nx.is_directed_acyclic_graph(sub) else len(comp) - 1
                except Exception:
                    longest_len = len(comp) - 1
                if longest_len >= 2:
                    for n in comp:
                        if sub.degree(n) >= 1:
                            chain_component_by_acct[n] = {
                                "chain_size": len(comp),
                                "hop_depth": max(2, int(longest_len)),
                                "banks_count": len(banks_in_chain),
                                "banks": banks_in_chain,
                            }

    # Pre-check each account's structural features
    features_list: List[Dict[str, Any]] = []
    high_value_pass_nodes: Set[str] = set()

    for acct_id in accounts_df["account_id"].tolist():
        meta = acct_meta[acct_id]
        ins = in_events.get(acct_id, [])
        outs = out_events.get(acct_id, [])
        total_in = sum(a for _, a, _ in ins)
        total_out = sum(a for _, a, _ in outs)
        unique_senders = len({s for _, _, s in ins})
        unique_receivers = len({r for _, _, r in outs})
        tx_count = len(ins) + len(outs)
        tx_per_day = tx_count / span_days
        cross_ratio = _safe_div(cross_bank_tx.get(acct_id, 0), max(1, tx_count))
        banks_count = len(acct_banks_touched.get(acct_id, set()))

        rapid_ratio, avg_dwell, rapid_matches = _compute_rapid_passthrough(ins, outs, window_minutes=120)
        # Delayed onward transfer detection (1 to 7 days = 24h..168h, tight value preservation 82%-105%)
        # Avoids accidentally pairing unrelated small P2P transfers several days apart.
        delayed_matches = 0
        delayed_dwells: List[float] = []
        delayed_matched_vol = 0.0
        used_del_out: Set[int] = set()
        ins_s = sorted(ins, key=lambda x: x[0])
        outs_s = sorted(outs, key=lambda x: x[0])
        for in_ts, in_amt, _ in ins_s:
            if in_amt < 25000.0:
                continue
            for oi, (out_ts, out_amt, _) in enumerate(outs_s):
                if oi in used_del_out:
                    continue
                dh = (out_ts - in_ts).total_seconds() / 3600.0
                if dh < 24.0:
                    continue
                if dh > 168.0:
                    break
                if 0.82 * in_amt <= out_amt <= 1.05 * in_amt:
                    used_del_out.add(oi)
                    delayed_matches += 1
                    delayed_dwells.append(dh)
                    delayed_matched_vol += min(in_amt, out_amt)
                    break
        delayed_ratio = min(1.0, _safe_div(delayed_matched_vol, total_in))
        avg_delayed_days = float(np.mean(delayed_dwells)) / 24.0 if delayed_dwells else 0.0

        fan_sources, fan_out_ratio, fan_sender_amts, fan_window_total = _compute_fan_in_burst(
            ins, outs, in_window_hours=12, out_window_hours=4, min_window_total=25000.0
        )
        split_legs, split_ratio, split_inflow = _compute_partial_distribution(
            ins, outs, out_event_banks.get(acct_id, []), window_hours=72.0, min_inflow=40000.0
        )
        sender_counts_map: Dict[str, int] = defaultdict(int)
        for _, _, s_acc in ins:
            sender_counts_map[s_acc] += 1
        repeat_senders_cnt = sum(1 for c in sender_counts_map.values() if c >= 2)

        # Detect structured/threshold-avoiding amounts ($1,800 - $5,000 range) or near-identical amounts
        amounts = acct_amounts.get(acct_id, [])
        avg_amt = float(np.mean(amounts)) if amounts else 0.0
        max_amt = float(np.max(amounts)) if amounts else 0.0
        structuring_hits = sum(1 for a in amounts if 1800 <= a <= 4999)
        structuring_ratio = _safe_div(structuring_hits, max(1, len(amounts)))
        out_in_ratio = _safe_div(total_out, total_in) if total_in > 0 else 0.0
        in_out_symmetry = 0.0
        if total_in > 0 and total_out > 0:
            in_out_symmetry = 1.0 - min(1.0, abs(total_in - total_out) / max(total_in, total_out))

        # Short-burst frequency (max transactions within any 6-hour window)
        ts_sorted = sorted(acct_all_ts.get(acct_id, []))
        max_burst_6h = 0
        left = 0
        for right in range(len(ts_sorted)):
            while (ts_sorted[right] - ts_sorted[left]).total_seconds() > 6 * 3600:
                left += 1
            burst_len = right - left + 1
            if burst_len > max_burst_6h:
                max_burst_6h = burst_len

        cycle_hits = cycle_members.get(acct_id, 0)
        chain_info = chain_component_by_acct.get(acct_id)
        is_merchant_profile = _detect_merchant_profile(
            acct_type=str(meta["account_type"]),
            unique_senders=unique_senders,
            unique_receivers=unique_receivers,
            total_in=total_in,
            total_out=total_out,
            in_tx_count=len(ins),
            out_tx_count=len(outs),
            cycle_hits=cycle_hits,
            rapid_ratio=rapid_ratio,
            repeat_senders=repeat_senders_cnt,
        )

        # Track directional chain candidates (high pass-through + cross-bank)
        if (rapid_matches >= 1 or (rapid_ratio >= 0.45 and in_out_symmetry >= 0.72)) and cross_ratio >= 0.45 and not is_merchant_profile:
            high_value_pass_nodes.add(acct_id)

        # Account age in days relative to latest observed transaction
        opened_dt = pd.to_datetime(meta["opened_date"], errors="coerce")
        account_age_days = 365
        if pd.notna(opened_dt):
            account_age_days = max(1, int((tx_df["dt"].max() - opened_dt).days))

        features_list.append({
            "account_id": acct_id,
            "bank_code": meta["bank_code"],
            "account_type": meta["account_type"],
            "kyc_verified": int(meta["kyc_verified"]),
            "account_age_days": account_age_days,
            "tx_count": tx_count,
            "in_tx_count": len(ins),
            "out_tx_count": len(outs),
            "total_in": round(total_in, 2),
            "total_out": round(total_out, 2),
            "unique_senders": unique_senders,
            "unique_receivers": unique_receivers,
            "tx_per_day": round(tx_per_day, 3),
            "max_burst_6h": max_burst_6h,
            "banks_count": banks_count,
            "cross_ratio": round(cross_ratio, 3),
            "rapid_ratio": round(rapid_ratio, 3),
            "rapid_matches": rapid_matches,
            "avg_dwell_min": round(avg_dwell, 1),
            "delayed_matches": delayed_matches,
            "delayed_ratio": round(delayed_ratio, 3),
            "avg_delayed_days": round(avg_delayed_days, 1),
            "fan_sources": fan_sources,
            "fan_out_ratio": round(fan_out_ratio, 3),
            "fan_sender_amts": fan_sender_amts,
            "fan_window_total": fan_window_total,
            "split_legs": split_legs,
            "split_ratio": split_ratio,
            "split_inflow": split_inflow,
            "repeat_senders": repeat_senders_cnt,
            "dataset_source": str(meta["dataset_source"]),
            "cycle_hits": cycle_hits,
            "chain_size": int(chain_info["chain_size"]) if chain_info else 0,
            "chain_hops": int(chain_info["hop_depth"]) if chain_info else 0,
            "chain_banks": int(chain_info["banks_count"]) if chain_info else 0,
            "avg_amt": round(avg_amt, 2),
            "max_amt": round(max_amt, 2),
            "structuring_ratio": round(structuring_ratio, 3),
            "out_in_ratio": round(out_in_ratio, 3),
            "in_out_symmetry": round(in_out_symmetry, 3),
            "pagerank": float(pagerank.get(acct_id, 0.0)),
            "betweenness": float(betweenness.get(acct_id, 0.0)),
            "is_merchant_profile": is_merchant_profile,
        })

    feat_df = pd.DataFrame(features_list)

    # Optional Scikit-learn Isolation Forest anomaly score (0..100)
    # Note: Excludes raw total volume / tx_count alone to avoid punishing busy merchants.
    anomaly_scores = np.zeros(len(feat_df))
    if use_isolation_forest and len(feat_df) >= 20:
        iso_cols = [
            "rapid_ratio",
            "rapid_matches",
            "fan_sources",
            "fan_out_ratio",
            "cycle_hits",
            "in_out_symmetry",
            "cross_ratio",
            "max_burst_6h",
            "structuring_ratio",
            "betweenness",
        ]
        X = feat_df[iso_cols].fillna(0.0).values
        X_scaled = StandardScaler().fit_transform(X)
        iso = IsolationForest(
            n_estimators=160,
            contamination=0.14,
            random_state=42,
        )
        iso.fit(X_scaled)
        raw_dec = iso.decision_function(X_scaled)  # lower = more anomalous
        # Invert and normalize smoothly to 0..100
        d_min, d_max = float(raw_dec.min()), float(raw_dec.max())
        if d_max > d_min:
            anomaly_scores = ((d_max - raw_dec) / (d_max - d_min)) * 100.0
    feat_df["anomaly_score"] = np.round(anomaly_scores, 2)

    feat_by_id = {f["account_id"]: f for f in feat_df.to_dict(orient="records")}
    non_merchant_df = feat_df[~feat_df["is_merchant_profile"]]
    cp_series = non_merchant_df["unique_senders"] + non_merchant_df["unique_receivers"]
    p90_cp = float(np.percentile(cp_series.values, 90)) if len(cp_series) > 0 else 10.0
    p95_burst = float(np.percentile(non_merchant_df["max_burst_6h"].values, 95)) if len(non_merchant_df) > 0 else 5.0

    # Compute neighbor suspiciousness pass (strict seeds to avoid guilt-by-association in dense graphs)
    prelim_suspicious: Set[str] = set()
    collector_burst_senders: Dict[str, Dict[str, float]] = {}
    common_dest_hubs: Set[str] = set()
    for row in feat_df.itertuples(index=False):
        if row.is_merchant_profile:
            continue
        if row.fan_sources >= 3 and row.fan_window_total >= 25000.0:
            prelim_suspicious.add(row.account_id)
            collector_burst_senders[row.account_id] = dict(row.fan_sender_amts or {})
        if row.cycle_hits > 0 or (row.rapid_matches >= 2 and row.rapid_ratio >= 0.45):
            prelim_suspicious.add(row.account_id)
        if (
            row.repeat_senders >= 4
            and row.account_type in ("individual", "salary")
            and row.cross_ratio >= 0.50
            and row.out_in_ratio <= 0.35
        ):
            common_dest_hubs.add(row.account_id)
            prelim_suspicious.add(row.account_id)

    # Compute transparent, explainable rule-based risk score + reason codes
    account_results: List[Dict[str, Any]] = []
    for row in feat_df.itertuples(index=False):
        acct_id = row.account_id
        reasons: List[Dict[str, Any]] = []
        rule_score = 0.0

        # 1. Circular transaction paths
        if row.cycle_hits > 0:
            pts = min(42.0, 30.0 + row.cycle_hits * 4.0)
            rule_score += pts
            reasons.append({
                "code": "CIRCULAR_TRANSFER_PATTERN",
                "label": "Circular Transfer Pattern",
                "detail": f"Participates in {row.cycle_hits} directed transaction loop(s) across connected accounts.",
                "weight": round(pts, 1),
                "severity": "high",
            })

        # 2. Multi-account rapid transfer chain (temporal hop path >= 3 accounts)
        if row.chain_size >= 3 and row.chain_banks >= 2 and not row.is_merchant_profile:
            is_core_relay = row.in_tx_count >= 1 and row.out_tx_count >= 1 and row.rapid_matches >= 1
            if is_core_relay or (row.chain_hops >= 3 and row.cross_ratio >= 0.55 and row.avg_amt >= 2500):
                pts = min(28.0, 14.0 + min(row.chain_hops, 5) * 2.5 + (4.0 if is_core_relay else 0.0))
                rule_score += pts
                reasons.append({
                    "code": "MULTI_HOP_LAYERING_CHAIN",
                    "label": "Multi-Hop Layering Chain",
                    "detail": f"Embedded in a {row.chain_hops}-hop rapid pass-through chain spanning {row.chain_size} accounts across {row.chain_banks} banks.",
                    "weight": round(pts, 1),
                    "severity": "high" if is_core_relay else "medium",
                })

        # 3. Rapid movement of received funds (onward pass-through)
        if row.rapid_matches >= 1 and row.rapid_ratio >= 0.30:
            pts = min(35.0, 15.0 + row.rapid_ratio * 16.0 + min(row.rapid_matches, 4) * 2.5)
            rule_score += pts
            reasons.append({
                "code": "RAPID_ONWARD_TRANSFER",
                "label": "Rapid Onward Transfer",
                "detail": f"{int(row.rapid_ratio * 100)}% of inbound funds moved outward within ~{int(row.avg_dwell_min)} min across {row.rapid_matches} matched hop(s).",
                "weight": round(pts, 1),
                "severity": "high" if pts >= 22 else "medium",
            })

        # 3b. Delayed onward transfer (1-7 days hold before forwarding 82%-105% of incoming amount)
        # Account-type-aware: normal business / merchant / aggregator delayed settlements are NOT flagged!
        if (
            row.delayed_matches >= 2
            and row.delayed_ratio >= 0.45
            and row.account_type in ("individual", "salary")
            and not row.is_merchant_profile
            and row.cross_ratio >= 0.50
        ):
            pts = min(44.0, 32.0 + row.delayed_ratio * 8.0 + min(row.delayed_matches, 4) * 1.5)
            rule_score += pts
            reasons.append({
                "code": "DELAYED_ONWARD_TRANSFER",
                "label": "Delayed Onward Transfer (1–7 Days)",
                "detail": f"Possible multi-day flow: {row.delayed_matches} incoming credit(s) forwarded after ~{row.avg_delayed_days:.1f} days ({int(row.delayed_ratio * 100)}% pass-through across banks).",
                "weight": round(pts, 1),
                "severity": "high" if pts >= 36 else "medium",
            })

        # 4. Multiple incoming sources followed by rapid consolidation
        if row.fan_sources >= 3 and row.fan_window_total >= 25000.0:
            pts = min(38.0, 22.0 + (row.fan_sources - 2) * 4.5 + (6.0 if row.fan_out_ratio >= 0.85 else 0.0))
            rule_score += pts
            reasons.append({
                "code": "MULTIPLE_SOURCE_COLLECTION",
                "label": "Multiple Source Collection",
                "detail": f"Received ₹{row.fan_window_total:,.0f} from {row.fan_sources} distinct accounts within 12h followed by {int(row.fan_out_ratio * 100)}% consolidated payout.",
                "weight": round(pts, 1),
                "severity": "high",
            })

        # 4a. Partial fund distribution (1 large incoming -> >= 3 partial cross-bank legs within 72h)
        if (
            row.split_legs >= 3
            and row.account_type in ("individual", "salary")
            and not row.is_merchant_profile
            and row.cross_ratio >= 0.50
        ):
            pts = min(46.0, 36.0 + min(row.split_legs, 5) * 2.0)
            rule_score += pts
            reasons.append({
                "code": "PARTIAL_FUND_DISTRIBUTION",
                "label": "Partial Fund Distribution",
                "detail": f"Possible split distribution: ₹{row.split_inflow:,.0f} incoming credit divided into {row.split_legs} cross-bank outgoing transfers ({int(row.split_ratio * 100)}% total) within 72h.",
                "weight": round(pts, 1),
                "severity": "high",
            })

        # 4b. Common destination convergence (strict: repeated transfers from multiple senders to non-merchant hub)
        repeat_senders = int(row.repeat_senders)
        if (
            repeat_senders >= 4
            and row.account_type in ("individual", "salary")
            and not row.is_merchant_profile
            and row.cross_ratio >= 0.50
            and row.out_in_ratio <= 0.35
        ):
            pts = min(40.0, 28.0 + (repeat_senders - 3) * 3.0)
            rule_score += pts
            reasons.append({
                "code": "COMMON_DESTINATION_CONVERGENCE",
                "label": "Shared Common Destination",
                "detail": f"{repeat_senders} distinct accounts repeatedly sent funds into this non-merchant account across {row.banks_count} banks (not proof of common ownership).",
                "weight": round(pts, 1),
                "severity": "high",
            })

        # 5. Balanced in/out mule signature combined with cross-bank routing
        if row.in_tx_count >= 1 and row.out_tx_count >= 1 and row.in_out_symmetry >= 0.78 and row.cross_ratio >= 0.55 and not row.is_merchant_profile:
            pts = min(18.0, 8.0 + row.in_out_symmetry * 6.0 + row.cross_ratio * 4.0)
            rule_score += pts
            reasons.append({
                "code": "SYMMETRIC_CROSS_BANK_RELAY",
                "label": "Symmetric Cross-Bank Relay",
                "detail": f"Inflow/outflow symmetry of {int(row.in_out_symmetry * 100)}% with {int(row.cross_ratio * 100)}% cross-bank transfers across {row.banks_count} banks.",
                "weight": round(pts, 1),
                "severity": "medium",
            })

        # 6. High counterparty diversity relative to baseline combined with non-merchant flow structure
        total_cp = row.unique_senders + row.unique_receivers
        if total_cp >= max(10, int(p90_cp) + 1) and row.out_in_ratio >= 0.65 and row.rapid_ratio >= 0.25 and not row.is_merchant_profile:
            pts = min(14.0, 6.0 + (total_cp - max(10, int(p90_cp))) * 1.2)
            rule_score += pts
            reasons.append({
                "code": "HIGH_COUNTERPARTY_DIVERSITY",
                "label": "High Counterparty Diversity",
                "detail": f"Transacts with {total_cp} unique counterparties alongside {int(row.out_in_ratio * 100)}% outflow ratio (vs P90 baseline {int(p90_cp)}).",
                "weight": round(pts, 1),
                "severity": "medium",
            })

        # 7. Connected to suspicious accounts (strict burst-contribution check to avoid guilt-by-association)
        neighbors = set(G.predecessors(acct_id)).union(set(G.successors(acct_id)))
        susp_neighbors = sorted(neighbors.intersection(prelim_suspicious - {acct_id}))
        if susp_neighbors and not row.is_merchant_profile:
            burst_hubs = [
                nb for nb in G.successors(acct_id)
                if nb in collector_burst_senders and collector_burst_senders[nb].get(acct_id, 0.0) >= 15000.0
            ]
            common_hubs_fed = [
                nb for nb in G.successors(acct_id)
                if nb in common_dest_hubs
                and row.account_type in ("individual", "salary")
                and row.in_tx_count == 0
                and row.out_tx_count >= 2
                and row.out_tx_count <= 4
                and row.avg_amt >= 20000.0
            ]
            if burst_hubs:
                hub_id = burst_hubs[0]
                contrib = collector_burst_senders[hub_id].get(acct_id, 0.0)
                pts = 34.0
                rule_score += pts
                reasons.append({
                    "code": "SUSPICIOUS_NETWORK_CONNECTION",
                    "label": "Suspicious Network Connection",
                    "detail": f"Contributed ₹{contrib:,.0f} inside the 12h burst window of collection hub {hub_id}.",
                    "weight": round(pts, 1),
                    "severity": "high",
                })
            elif common_hubs_fed:
                pts = 36.0
                rule_score += pts
                reasons.append({
                    "code": "SUSPICIOUS_NETWORK_CONNECTION",
                    "label": "Repeated Feeder to Common Destination",
                    "detail": f"Repeatedly sent high-value cross-bank transfers into non-merchant common destination {', '.join(common_hubs_fed[:2])} (connectivity lead only — not proof of ownership).",
                    "weight": round(pts, 1),
                    "severity": "medium",
                })
            elif len(susp_neighbors) >= 2 and (row.rapid_matches >= 1 or row.rapid_ratio >= 0.35 or row.chain_size >= 3):
                pts = min(18.0, 8.0 + len(susp_neighbors) * 3.0)
                rule_score += pts
                reasons.append({
                    "code": "SUSPICIOUS_NETWORK_CONNECTION",
                    "label": "Suspicious Network Connection",
                    "detail": f"Linked directly to {len(susp_neighbors)} elevated-risk neighbor(s) ({', '.join(susp_neighbors[:3])}).",
                    "weight": round(pts, 1),
                    "severity": "medium",
                })

        # 8. Unusual transaction burst frequency (normalized relative to P95 baseline)
        if row.max_burst_6h >= max(5, int(p95_burst) + 1) and not row.is_merchant_profile:
            pts = min(14.0, 5.0 + (row.max_burst_6h - max(4, int(p95_burst))) * 2.5)
            rule_score += pts
            reasons.append({
                "code": "UNUSUAL_TRANSACTION_FREQUENCY",
                "label": "Unusual Transaction Frequency",
                "detail": f"Peak burst of {row.max_burst_6h} transactions inside a single 6-hour window (vs P95 baseline {int(p95_burst)}).",
                "weight": round(pts, 1),
                "severity": "medium",
            })

        # 9. Unusual amount pattern (split-transfer band or extreme cross-bank outliers)
        if (row.structuring_ratio >= 0.55 and row.tx_count >= 2) and not row.is_merchant_profile:
            pts = min(12.0, 6.0 + row.structuring_ratio * 5.0)
            rule_score += pts
            reasons.append({
                "code": "STRUCTURED_AMOUNT_BAND",
                "label": "Unusual Amount Pattern",
                "detail": f"{int(row.structuring_ratio * 100)}% of transfers cluster in the split-transfer band (avg {row.avg_amt:,.0f}).",
                "weight": round(pts, 1),
                "severity": "low",
            })
        elif row.max_amt >= global_p95 * 2.2 and row.cross_ratio >= 0.5 and row.rapid_matches >= 1 and not row.is_merchant_profile:
            pts = 10.0
            rule_score += pts
            reasons.append({
                "code": "HIGH_VALUE_CROSS_BANK",
                "label": "Elevated Cross-Bank Amount",
                "detail": f"Max transfer ({row.max_amt:,.0f}) exceeds 2.2× the 95th-percentile benchmark ({global_p95:,.0f}).",
                "weight": 10.0,
                "severity": "low",
            })

        # 10. Contextual KYC / New Account modifier (never flags alone!)
        if rule_score >= 22.0 and row.kyc_verified == 0:
            rule_score += 8.0
            reasons.append({
                "code": "UNVERIFIED_KYC",
                "label": "Unverified KYC Profile",
                "detail": "Account lacks completed KYC verification alongside suspicious transfer topology.",
                "weight": 8.0,
                "severity": "medium",
            })
        if rule_score >= 22.0 and row.account_age_days <= 90:
            rule_score += 6.0
            reasons.append({
                "code": "NEW_ACCOUNT_ACTIVITY",
                "label": "Recently Opened Account",
                "detail": f"Account opened only {row.account_age_days} days before peak flagged activity.",
                "weight": 6.0,
                "severity": "low",
            })

        # Merchant-aware suppression: high transaction volume alone is NOT sufficient evidence of suspicious activity
        if row.is_merchant_profile and row.cycle_hits == 0:
            rule_score = min(rule_score, 10.0)
            reasons = [{
                "code": "MERCHANT_PROTECTED_PROFILE",
                "label": "Legitimate Merchant Pattern",
                "detail": f"High transaction volume alone is not sufficient evidence of suspicious activity ({row.in_tx_count} inflows from {row.unique_senders} buyers, outflow ratio {int(row.out_in_ratio * 100)}%, zero loops).",
                "weight": 0.0,
                "severity": "info",
            }]

        rule_score = min(100.0, round(rule_score, 2))
        if use_isolation_forest:
            # Weighted blend: transparent rules dominate (80%), Isolation Forest refines anomalies (20%)
            if row.is_merchant_profile and rule_score <= 12.0:
                final_score = round(min(18.0, rule_score * 0.8 + row.anomaly_score * 0.08), 2)
            else:
                final_score = round(min(100.0, rule_score * 0.82 + row.anomaly_score * 0.18), 2)
                if row.anomaly_score >= 70.0 and not row.is_merchant_profile:
                    reasons.append({
                        "code": "ML_ANOMALY_OUTLIER",
                        "label": "Isolation Forest Outlier",
                        "detail": f"Multivariate anomaly score {row.anomaly_score:.1f}/100 deviates from baseline cross-bank behavior.",
                        "weight": round(row.anomaly_score * 0.18, 1),
                        "severity": "medium",
                    })
        else:
            final_score = rule_score

        if final_score >= high_threshold:
            risk_category = "High Risk"
        elif final_score >= medium_threshold:
            risk_category = "Medium Risk"
        else:
            risk_category = "Low Risk"

        is_flagged = 1 if risk_category in ("Medium Risk", "High Risk") else 0

        account_results.append({
            "account_id": acct_id,
            "bank_code": row.bank_code,
            "dataset_source": row.dataset_source,
            "risk_score": final_score,
            "rule_score": rule_score,
            "anomaly_score": float(row.anomaly_score),
            "risk_category": risk_category,
            "is_flagged": is_flagged,
            "reason_codes": reasons,
            "is_merchant_profile": bool(row.is_merchant_profile),
            "cycle_hits": int(row.cycle_hits),
            "fan_sources": int(row.fan_sources),
            "rapid_matches": int(row.rapid_matches),
        })

    result_by_id = {r["account_id"]: r for r in account_results}
    flagged_ids = {r["account_id"] for r in account_results if r["is_flagged"] == 1}

    # Build suspicious network clusters from connected components of flagged accounts
    clusters: List[Dict[str, Any]] = []
    acct_cluster: Dict[str, str] = {}
    sub_flagged = undirected.subgraph(flagged_ids)
    raw_components = sorted(
        [comp for comp in nx.connected_components(sub_flagged) if len(comp) >= 2],
        key=lambda c: (-len(c), sorted(c)[0]),
    )

    now_iso = _iso_now()
    for idx, comp in enumerate(raw_components, start=1):
        cid = f"CLU-{idx:03d}"
        members = sorted(comp)
        comp_results = [result_by_id[m] for m in members]
        avg_score = round(float(np.mean([r["risk_score"] for r in comp_results])), 2)
        banks_in = sorted({result_by_id[m]["bank_code"] for m in members})

        # Determine dominant cluster topology
        has_cycle = any(r["cycle_hits"] > 0 for r in comp_results)
        has_fan = any(r["fan_sources"] >= 3 for r in comp_results)
        sub_dir = G.subgraph(members)
        edges_in = sub_dir.number_of_edges()
        tx_in_comp = tx_df[tx_df["sender_account"].isin(comp) & tx_df["receiver_account"].isin(comp)]
        tx_count = int(len(tx_in_comp))
        tx_vol = round(float(tx_in_comp["amount"].sum()), 2) if tx_count > 0 else 0.0

        if has_cycle and has_fan:
            ctype = "dense_community"
            cname = f"Hybrid Ring & Hub #{idx}"
            summary = f"Mixed circular loop and consolidation hub spanning {len(banks_in)} banks."
        elif has_cycle:
            ctype = "circular_ring"
            cname = f"Circular Mule Ring #{idx}"
            summary = f"Directed cycle transferring recurring amounts across {len(banks_in)} banks."
        elif has_fan:
            ctype = "fan_in_fan_out"
            cname = f"Fan-In Collection Hub #{idx}"
            summary = f"Multiple feeder accounts consolidating funds into rapid cross-bank exits."
        elif edges_in >= len(members) - 1:
            ctype = "linear_chain"
            cname = f"Layered Mule Chain #{idx}"
            summary = f"Sequential pass-through chain moving funds across {len(banks_in)} banks."
        else:
            ctype = "dense_community"
            cname = f"Suspicious Network #{idx}"
            summary = f"Connected group of elevated-risk accounts across {len(banks_in)} banks."

        if avg_score >= high_threshold or any(r["risk_category"] == "High Risk" for r in comp_results):
            risk_level = "High Risk"
        elif avg_score >= medium_threshold:
            risk_level = "Medium Risk"
        else:
            risk_level = "Low Risk"

        for m in members:
            acct_cluster[m] = cid

        clusters.append({
            "cluster_id": cid,
            "cluster_name": cname,
            "cluster_type": ctype,
            "risk_level": risk_level,
            "avg_risk_score": avg_score,
            "account_count": len(members),
            "transaction_count": tx_count,
            "total_volume": tx_vol,
            "banks_involved": json.dumps(banks_in),
            "member_accounts": json.dumps(members),
            "summary": summary,
            "created_at": now_iso,
        })

    # Persist updated account scores, clusters, alerts, and transaction flags
    conn.execute("DELETE FROM clusters;")
    if alert_status_reset:
        conn.execute("DELETE FROM alerts;")

    conn.executemany(
        """
        UPDATE accounts
        SET risk_score = ?, rule_score = ?, anomaly_score = ?, risk_category = ?,
            reason_codes = ?, cluster_id = ?, is_flagged = ?
        WHERE account_id = ?
        """,
        [
            (
                r["risk_score"],
                r["rule_score"],
                r["anomaly_score"],
                r["risk_category"],
                json.dumps(r["reason_codes"]),
                acct_cluster.get(r["account_id"]),
                r["is_flagged"],
                r["account_id"],
            )
            for r in account_results
        ],
    )

    if clusters:
        conn.executemany(
            """
            INSERT INTO clusters (
                cluster_id, cluster_name, cluster_type, risk_level, avg_risk_score,
                account_count, transaction_count, total_volume, banks_involved,
                member_accounts, summary, created_at
            ) VALUES (
                :cluster_id, :cluster_name, :cluster_type, :risk_level, :avg_risk_score,
                :account_count, :transaction_count, :total_volume, :banks_involved,
                :member_accounts, :summary, :created_at
            )
            """,
            clusters,
        )

    # Mark transactions touching two flagged accounts or rapid suspicious paths as 'flagged'
    # Reset prior flagged flags to completed first (keep pending intact)
    conn.execute("UPDATE transactions SET status = 'completed' WHERE status = 'flagged';")
    if flagged_ids:
        placeholders = ",".join("?" for _ in flagged_ids)
        flagged_tuple = tuple(flagged_ids)
        conn.execute(
            f"""
            UPDATE transactions
            SET status = 'flagged'
            WHERE status = 'completed'
              AND sender_account IN ({placeholders})
              AND receiver_account IN ({placeholders})
            """,
            flagged_tuple + flagged_tuple,
        )

    # Create alerts for flagged accounts
    existing_alert_map = {}
    if not alert_status_reset:
        for row in conn.execute("SELECT account_id, status FROM alerts").fetchall():
            existing_alert_map[row["account_id"]] = row["status"]
        conn.execute("DELETE FROM alerts;")

    alert_rows = []
    for r in sorted(account_results, key=lambda x: -x["risk_score"]):
        if r["is_flagged"] == 1:
            primary_reason = r["reason_codes"][0]["label"] if r["reason_codes"] else "Elevated Risk Score"
            alert_id = f"ALT-{uuid.uuid4().hex[:8].upper()}"
            # Store actual contributing transaction IDs (prioritize flagged neighbors & largest amounts)
            rel_txs = acct_tx_ids.get(r["account_id"], [])
            rel_txs_sorted = sorted(
                rel_txs,
                key=lambda x: (0 if x[2] in flagged_ids else 1, -x[1], x[0]),
            )
            ev_ids = [x[3] for x in rel_txs_sorted[:10]]
            alert_rows.append((
                alert_id,
                r["account_id"],
                acct_cluster.get(r["account_id"]),
                r["risk_score"],
                r["risk_category"],
                primary_reason,
                json.dumps(r["reason_codes"]),
                json.dumps(ev_ids),
                ENGINE_VERSION,
                existing_alert_map.get(r["account_id"], "open"),
                now_iso,
            ))
    if alert_rows:
        conn.executemany(
            """
            INSERT INTO alerts (
                alert_id, account_id, cluster_id, risk_score, risk_category,
                primary_reason, reason_codes, evidence_tx_ids, engine_version, status, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            alert_rows,
        )

    # --- Post-hoc unbiased evaluation against held-out ground_truth_labels (unit = ACCOUNTS) ---
    gt_rows = conn.execute(
        "SELECT account_id, is_suspicious, dataset_source FROM ground_truth_labels"
    ).fetchall()
    has_gt = 0
    precision = recall = f1 = fpr = None
    tp = tn = fp = fn = None
    eval_breakdown: Dict[str, Any] = {}

    def _compute_cm(subset: List[Dict[str, Any]], gmap: Dict[str, int]) -> Dict[str, Any]:
        c_tp = c_tn = c_fp = c_fn = 0
        for r in subset:
            if r["account_id"] not in gmap:
                continue
            act = gmap[r["account_id"]]
            prd = int(r["is_flagged"])
            if act == 1 and prd == 1:
                c_tp += 1
            elif act == 0 and prd == 0:
                c_tn += 1
            elif act == 0 and prd == 1:
                c_fp += 1
            else:
                c_fn += 1
        total_eval = c_tp + c_tn + c_fp + c_fn
        pos = c_tp + c_fn
        neg = c_tn + c_fp
        p_val = round(_safe_div(c_tp, c_tp + c_fp), 4) if (c_tp + c_fp) > 0 else 0.0
        r_val = round(_safe_div(c_tp, pos), 4) if pos > 0 else 0.0
        f1_val = round(_safe_div(2 * p_val * r_val, p_val + r_val), 4) if (p_val + r_val) > 0 else 0.0
        fpr_val = round(_safe_div(c_fp, neg), 4) if neg > 0 else 0.0
        return {
            "evaluation_unit": "accounts",
            "test_set_size": total_eval,
            "positive_count": pos,
            "negative_count": neg,
            "true_positives": c_tp,
            "false_positives": c_fp,
            "true_negatives": c_tn,
            "false_negatives": c_fn,
            "precision": p_val,
            "recall": r_val,
            "f1_score": f1_val,
            "false_positive_rate": fpr_val,
        }

    if gt_rows:
        has_gt = 1
        gt_map = {row["account_id"]: int(row["is_suspicious"]) for row in gt_rows}
        comb = _compute_cm(account_results, gt_map)
        tp = comb["true_positives"]
        fp = comb["false_positives"]
        tn = comb["true_negatives"]
        fn = comb["false_negatives"]
        precision = comb["precision"]
        recall = comb["recall"]
        f1 = comb["f1_score"]
        fpr = comb["false_positive_rate"]
        eval_breakdown["combined"] = comb
        for src in sorted({r["dataset_source"] for r in account_results}):
            sub = [r for r in account_results if r["dataset_source"] == src and r["account_id"] in gt_map]
            if sub:
                eval_breakdown[src] = _compute_cm(sub, gt_map)

    high_cnt = sum(1 for r in account_results if r["risk_category"] == "High Risk")
    med_cnt = sum(1 for r in account_results if r["risk_category"] == "Medium Risk")
    low_cnt = sum(1 for r in account_results if r["risk_category"] == "Low Risk")
    duration_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    run_id = f"RUN-{uuid.uuid4().hex[:8].upper()}"

    conn.execute(
        """
        INSERT INTO detection_runs (
            run_id, executed_at, accounts_analyzed, transactions_analyzed,
            flagged_accounts, high_risk_count, medium_risk_count, low_risk_count,
            clusters_detected, isolation_forest_enabled, has_ground_truth,
            precision_score, recall_score, f1_score, false_positive_rate,
            false_positives, true_positives, true_negatives, false_negatives,
            duration_ms, engine_version, medium_threshold, high_threshold,
            evaluation_unit, dataset_scope, evaluation_breakdown, notes
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            run_id, now_iso, len(account_results), len(tx_df),
            high_cnt + med_cnt, high_cnt, med_cnt, low_cnt,
            len(clusters), 1 if use_isolation_forest else 0, has_gt,
            precision, recall, f1, fpr, fp, tp, tn, fn,
            duration_ms, ENGINE_VERSION, medium_threshold, high_threshold,
            "accounts", "combined", json.dumps(eval_breakdown),
            f"Engine {ENGINE_VERSION} | Eval unit: accounts ({(tp or 0)+(fp or 0)+(tn or 0)+(fn or 0)} labelled) | Thresholds: medium>={medium_threshold}, high>={high_threshold}",
        ),
    )

    return {
        "run_id": run_id,
        "engine_version": ENGINE_VERSION,
        "executed_at": now_iso,
        "accounts_analyzed": len(account_results),
        "transactions_analyzed": len(tx_df),
        "evaluation_unit": "accounts",
        "dataset_scope": "combined",
        "flagged_accounts": high_cnt + med_cnt,
        "high_risk_count": high_cnt,
        "medium_risk_count": med_cnt,
        "low_risk_count": low_cnt,
        "clusters_detected": len(clusters),
        "isolation_forest_enabled": use_isolation_forest,
        "medium_threshold": medium_threshold,
        "high_threshold": high_threshold,
        "duration_ms": duration_ms,
        "evaluation": {
            "has_ground_truth": bool(has_gt),
            "evaluation_unit": "accounts",
            "test_set_size": (tp or 0) + (fp or 0) + (tn or 0) + (fn or 0) if has_gt else 0,
            "positive_count": (tp or 0) + (fn or 0) if has_gt else 0,
            "negative_count": (tn or 0) + (fp or 0) if has_gt else 0,
            "precision": precision,
            "recall": recall,
            "f1_score": f1,
            "false_positive_rate": fpr,
            "true_positives": tp,
            "false_positives": fp,
            "true_negatives": tn,
            "false_negatives": fn,
            "breakdown": eval_breakdown,
        },
    }
