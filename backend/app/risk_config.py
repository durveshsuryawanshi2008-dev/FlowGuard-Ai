"""Centralized, documented Risk Scoring Configuration for FlowGuard AI v4.1.

All weights below are transparent starting design weights for this educational
FIN06 simulation — NOT validated production banking thresholds.
"""

from typing import Any, Dict

ENGINE_VERSION = "v4.1.0"

# Initial proposed feature contribution caps (baseline reference weights)
FEATURE_WEIGHTS: Dict[str, float] = {
    "RAPID_ONWARD_TRANSFER": 35.0,
    "DELAYED_ONWARD_TRANSFER": 44.0,
    "MULTIPLE_SOURCE_COLLECTION": 38.0,
    "PARTIAL_FUND_DISTRIBUTION": 46.0,
    "COMMON_DESTINATION_CONVERGENCE": 40.0,
    "CIRCULAR_TRANSFER_PATTERN": 42.0,
    "MULTI_HOP_LAYERING_CHAIN": 28.0,
    "UNUSUAL_TRANSACTION_FREQUENCY": 14.0,
    "HIGH_COUNTERPARTY_DIVERSITY": 14.0,
    "SUSPICIOUS_NETWORK_CONNECTION": 26.0,
}

# Calibrated display risk category thresholds (single source of truth for detector & UI)
DEFAULT_THRESHOLDS: Dict[str, float] = {
    "low_max": 37.99,
    "medium_min": 38.0,
    "high_min": 68.0,
}

# Combined score blend between explainable rules and supervised ML model
# (applied only after an ML model has been trained and validated)
SCORE_BLEND: Dict[str, float] = {
    "rule_weight": 0.60,
    "ml_weight": 0.40,
}

RULE_FORMULAS: Dict[str, Dict[str, Any]] = {
    "RAPID_ONWARD_TRANSFER": {
        "max_points": 35.0,
        "meaning": "The account received funds and transferred a substantial portion onward shortly afterwards.",
        "formula": "min(35, 15 + rapid_ratio * 16 + min(rapid_matches, 4) * 2.5) when dwell <= 120 min and out/in >= 0.50",
        "recommended_check": "Verify source of incoming funds and confirm business justification for rapid onward settlement.",
    },
    "DELAYED_ONWARD_TRANSFER": {
        "max_points": 44.0,
        "meaning": "Individual/salary account held incoming funds for 1–7 days before forwarding 82%–105% across banks.",
        "formula": "min(44, 32 + delayed_ratio * 8 + min(delayed_matches, 4) * 1.5) for non-business/non-merchant profiles",
        "recommended_check": "Review invoice/purpose documentation; multi-day holds alone do not prove laundering.",
    },
    "MULTIPLE_SOURCE_COLLECTION": {
        "max_points": 38.0,
        "meaning": "Multiple distinct accounts pooled funds (>= ₹25,000) into this account within 12h followed by a consolidated payout.",
        "formula": "min(38, 22 + (fan_sources - 2) * 4.5 + (6 if payout_ratio >= 0.85 else 0)) when burst_total >= ₹25,000",
        "recommended_check": "Confirm whether the account belongs to an authorized aggregator, cooperative, or merchant.",
    },
    "PARTIAL_FUND_DISTRIBUTION": {
        "max_points": 46.0,
        "meaning": "A large incoming transfer was split into multiple partial cross-bank outgoing transfers within 72 hours.",
        "formula": "min(46, 36 + min(split_legs, 5) * 2.0) when inflow >= ₹40,000, >= 3 distinct cross-bank legs sum to 75%–108%",
        "recommended_check": "Verify beneficiaries and source of the parent credit; pooled fund attribution is probabilistic.",
    },
    "COMMON_DESTINATION_CONVERGENCE": {
        "max_points": 40.0,
        "meaning": "Multiple distinct accounts repeatedly transferred funds into the same non-merchant individual/salary account.",
        "formula": "min(40, 28 + (repeat_senders - 3) * 3.0) when repeat_senders >= 4, cross_ratio >= 0.50, non-merchant",
        "recommended_check": "Check for authorized fundraising/pool purpose; shared destination does not prove common ownership.",
    },
    "CIRCULAR_TRANSFER_PATTERN": {
        "max_points": 42.0,
        "meaning": "Funds repeatedly travel in a directed loop across connected accounts and return to the originator.",
        "formula": "min(42, 30 + cycle_hits * 4.0) on high-confidence cycle graph (count >= 2 and avg_amt >= max(P90, ₹50,000))",
        "recommended_check": "Inspect loop counterparties for shared ownership, common devices, or wash-trading indicators.",
    },
    "MULTI_HOP_LAYERING_CHAIN": {
        "max_points": 28.0,
        "meaning": "Embedded in a temporal multi-hop cross-bank pass-through chain (>= 3 accounts, dwell <= 60 min).",
        "formula": "min(28, 14 + min(chain_hops, 5) * 2.5 + (4 if core_relay else 0))",
        "recommended_check": "Trace upstream and downstream flows chronologically in Network Playback.",
    },
    "UNUSUAL_TRANSACTION_FREQUENCY": {
        "max_points": 14.0,
        "meaning": "A sharp transaction burst inside a 6-hour window substantially exceeds the non-merchant P95 baseline.",
        "formula": "min(14, 5 + (max_burst_6h - max(4, p95_burst)) * 2.5) for non-merchant profiles",
        "recommended_check": "Check whether the burst aligns with payroll cycles, bill due dates, or seasonal promotions.",
    },
    "HIGH_COUNTERPARTY_DIVERSITY": {
        "max_points": 14.0,
        "meaning": "Transacts with far more unique counterparties than peers while also passing a high fraction of funds outward.",
        "formula": "min(14, 6 + (total_cp - max(10, p90_cp)) * 1.2) when out_in_ratio >= 0.65 and rapid_ratio >= 0.25",
        "recommended_check": "Verify account business classification and review beneficiary relationships.",
    },
    "SUSPICIOUS_NETWORK_CONNECTION": {
        "max_points": 26.0,
        "meaning": "Direct qualifying transaction contribution to an identified collection hub, ring, or common-destination hub.",
        "formula": "26.0 when directly contributing >= ₹15,000 inside a collector hub burst window, else min(18, 8 + susp_neighbors * 3.0)",
        "recommended_check": "Trace upstream and downstream flows up to 5 hops in the Money Flow Tracer before drawing conclusions.",
    },
}

DISCLAIMER_TEXT = (
    "A high risk score indicates that activity deserves review. It does not establish criminal activity."
)

OWNERSHIP_DISTINCTION_NOTICE = (
    "Connected accounts, potentially coordinated transaction networks, and verified common ownership "
    "are strictly distinct concepts. Transaction links alone never prove common ownership."
)
