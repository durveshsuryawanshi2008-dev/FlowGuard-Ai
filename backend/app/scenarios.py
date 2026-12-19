"""Repeatable Scenario Lab for FlowGuard AI (HACKDAY 2.0 FIN06 live demos).

Supports 7 one-click scenarios with:
  - Duplicate run protection (unless `allow_duplicate=True`)
  - Selective reset (`scenario_tag`) that NEVER touches IBM AMLSim or other demo records
  - Automatic execution of the real NetworkX detection engine after run or reset
"""

import json
import sqlite3
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Tuple

from .database import delete_scenario_records
from .detector import run_detection
from .importer import DEMO_BANK_CODES, ensure_demo_banks
from .time_utils import now_utc_iso

SCENARIO_CATALOG: List[Dict[str, str]] = [
    {
        "key": "normal_salary",
        "name": "Normal Salary Payments",
        "category": "legitimate",
        "description": "A fictional corporate employer pays monthly salaries to 8 employee accounts across demo banks. Verifies clean payroll activity stays Low Risk.",
    },
    {
        "key": "legit_merchant",
        "name": "Legitimate High-Volume Merchant",
        "category": "legitimate",
        "description": "Creates a high-volume retail merchant receiving 45 small UPI payments from 20 diverse customers plus 2 spaced supplier settlements. Verifies high volume alone is NOT flagged.",
    },
    {
        "key": "fan_in",
        "name": "Multiple Accounts Sending to One Account",
        "category": "suspicious",
        "description": "Six feeder accounts split ₹44k–₹49k credits into one central collector inside 90 minutes, followed by a rapid consolidated RTGS payout.",
    },
    {
        "key": "rapid_passthrough",
        "name": "Rapid Incoming and Outgoing Transfers",
        "category": "suspicious",
        "description": "A bridge mule account receives high-value transfers across 3 bursts and forwards ~96% onward to another bank within 12–25 minutes.",
    },
    {
        "key": "circular_flow",
        "name": "Circular Money Movement",
        "category": "suspicious",
        "description": "Four accounts across four fictional banks rotate ₹2.6L–₹2.8L in repeated directed loops (A → B → C → D → A) with small fee decay.",
    },
    {
        "key": "multi_hop_layering",
        "name": "Multi-Hop Layering Pattern",
        "category": "suspicious",
        "description": "A 5-account cross-bank layering chain (A → B → C → D → E) passing ₹3.4L sequentially every ~20 minutes across repeated waves.",
    },
    {
        "key": "mixed_activity",
        "name": "Mixed Legitimate and Suspicious Activity",
        "category": "mixed",
        "description": "Combines a clean high-volume merchant, normal retail customers, AND a 3-account cross-bank ring to prove precision separation side-by-side.",
    },
]

SCENARIO_MAP = {s["key"]: s for s in SCENARIO_CATALOG}


def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).replace(microsecond=0, tzinfo=None).isoformat()


def list_scenarios_with_status(conn: sqlite3.Connection) -> List[Dict[str, Any]]:
    runs = conn.execute(
        "SELECT * FROM scenario_runs ORDER BY created_at DESC"
    ).fetchall()
    by_key: Dict[str, List[Dict[str, Any]]] = {}
    for r in runs:
        d = dict(r)
        try:
            d["detected_summary"] = json.loads(d.get("detected_summary") or "{}")
        except Exception:
            d["detected_summary"] = {}
        by_key.setdefault(d["scenario_key"], []).append(d)

    out = []
    for item in SCENARIO_CATALOG:
        out.append({
            **item,
            "active_runs": by_key.get(item["key"], []),
        })
    return out


def execute_scenario(
    conn: sqlite3.Connection,
    scenario_key: str,
    allow_duplicate: bool = False,
) -> Dict[str, Any]:
    if scenario_key not in SCENARIO_MAP:
        raise ValueError(f"Unknown scenario key: {scenario_key}")

    meta = SCENARIO_MAP[scenario_key]
    existing = conn.execute(
        "SELECT scenario_tag FROM scenario_runs WHERE scenario_key = ?", (scenario_key,)
    ).fetchall()
    if existing and not allow_duplicate:
        raise FileExistsError(
            f"Scenario '{meta['name']}' is already active ({existing[0]['scenario_tag']}). "
            f"Reset it first or enable 'Create additional run' to add another copy."
        )

    ensure_demo_banks(conn)
    run_suffix = uuid.uuid4().hex[:5].upper()
    tag = f"SCEN-{scenario_key.upper()[:8]}-{run_suffix}"
    now = datetime.now(timezone.utc).replace(microsecond=0)

    created_accounts: List[Tuple] = []
    created_txs: List[Tuple] = []
    acct_bank: Dict[str, str] = {}
    tx_counter = 1

    def add_acct(aid: str, name: str, bank: str, atype: str, kyc: int, age_days: int, opening_bal: float) -> str:
        acct_bank[aid] = bank
        created_accounts.append((
            aid, name, bank, atype, kyc, _iso(now - timedelta(days=age_days)),
            "IN", round(opening_bal, 2), "INR", "scenario_lab", tag,
        ))
        return aid

    def add_tx(src: str, dst: str, amt: float, ts: datetime, channel: str, tx_type: str, memo: str) -> None:
        nonlocal tx_counter
        tid = f"{tag}-T{tx_counter:03d}"
        tx_counter += 1
        created_txs.append((
            tid, src, dst, acct_bank[src], acct_bank[dst], round(amt, 2),
            "INR", _iso(ts), "completed", channel, tx_type, memo,
            "scenario_lab", tag, f"scenario:{scenario_key}",
        ))

    b = DEMO_BANK_CODES

    if scenario_key == "normal_salary":
        emp = add_acct(f"BUS-SAL-{run_suffix}", "Horizon Payroll Demo Co", b[0], "business", 1, 900, 4500000)
        for i in range(8):
            e_id = add_acct(f"ACC-SAL-{run_suffix}-{i+1}", f"Employee Demo #{i+1}", b[i % 5], "salary", 1, 400 + i * 25, 35000 + i * 5000)
            add_tx(emp, e_id, 55000 + i * 6500, now - timedelta(hours=36 - i), "NEFT", "salary", "Monthly salary credit")
            # Normal spending outflow 2 days later
            if i % 2 == 0:
                add_tx(e_id, add_acct(f"MER-SAL-{run_suffix}-{i+1}", f"CityUtility Demo #{i+1}", b[(i + 1) % 5], "merchant", 1, 800, 220000), 2400 + i * 350, now - timedelta(hours=10), "UPI", "merchant_payment", "Utility bill")

    elif scenario_key == "legit_merchant":
        mer = add_acct(f"MER-HV-{run_suffix}", "DemoMart High-Volume Retail", b[0], "merchant", 1, 750, 950000)
        sup = add_acct(f"BUS-SUP-{run_suffix}", "DemoMart Wholesale Supplier", b[2], "business", 1, 980, 1200000)
        customers = [
            add_acct(f"ACC-CUST-{run_suffix}-{i+1}", f"Shopper Demo #{i+1}", b[i % 5], "individual", 1, 300 + i * 15, 65000)
            for i in range(20)
        ]
        # 45 small diverse retail inflows over last 4 days
        for k in range(45):
            cust = customers[k % len(customers)]
            add_tx(cust, mer, 450 + (k % 9) * 320, now - timedelta(hours=96 - k * 2), "UPI", "merchant_payment", "Retail checkout")
        # 2 normal spaced supplier payouts (much smaller than total inflow)
        add_tx(mer, sup, 14000, now - timedelta(hours=40), "NEFT", "business_payout", "Weekly stock restock")
        add_tx(mer, sup, 11500, now - timedelta(hours=4), "NEFT", "business_payout", "Supplier settlement")

    elif scenario_key == "fan_in":
        col = add_acct(f"ACC-COL-{run_suffix}", "Collector Mule (Demo)", b[0], "individual", 0, 22, 18000)
        exit_a = add_acct(f"ACC-EXIT-{run_suffix}", "Exit Beneficiary (Demo)", b[4], "individual", 0, 15, 5000)
        base = now - timedelta(hours=14)
        total = 0.0
        for i in range(6):
            f_id = add_acct(f"ACC-FDR-{run_suffix}-{i+1}", f"Feeder Demo #{i+1}", b[(i + 1) % 5], "individual", 1 if i % 2 == 0 else 0, 45 + i * 10, 95000)
            amt = 44500 + i * 850
            add_tx(f_id, col, amt, base + timedelta(minutes=i * 12), "UPI", "collection", "Split deposit")
            total += amt
        add_tx(col, exit_a, total * 0.96, base + timedelta(minutes=92), "RTGS", "layering", "Rapid consolidation payout")

    elif scenario_key == "rapid_passthrough":
        src = add_acct(f"ACC-SRC-{run_suffix}", "Origin Account (Demo)", b[0], "individual", 1, 220, 800000)
        bridge = add_acct(f"ACC-BRG-{run_suffix}", "Bridge Pass-Through (Demo)", b[2], "individual", 0, 19, 12000)
        dst = add_acct(f"ACC-DST-{run_suffix}", "Destination Account (Demo)", b[4], "individual", 0, 28, 15000)
        for wave in range(3):
            t0 = now - timedelta(hours=48 - wave * 14)
            amt = 185000 + wave * 22000
            add_tx(src, bridge, amt, t0, "IMPS", "transfer", f"Inbound wave {wave+1}")
            add_tx(bridge, dst, amt * 0.96, t0 + timedelta(minutes=16), "NEFT", "layering", f"Immediate onward wave {wave+1}")

    elif scenario_key == "circular_flow":
        ring = [
            add_acct(f"ACC-RNG-{run_suffix}-{i+1}", f"Ring Node #{i+1} (Demo)", b[i % 5], "individual", 0 if i % 2 else 1, 25 + i * 8, 350000)
            for i in range(4)
        ]
        for wave in range(3):
            base = now - timedelta(hours=72 - wave * 22)
            amt = 275000.0
            for j in range(4):
                add_tx(ring[j], ring[(j + 1) % 4], amt, base + timedelta(minutes=j * 22), "IMPS", "circular", f"Loop transfer wave {wave+1}")
                amt *= 0.975

    elif scenario_key == "multi_hop_layering":
        chain = [
            add_acct(f"ACC-CHN-{run_suffix}-{i+1}", f"Layer Hop #{i+1} (Demo)", b[i % 5], "individual", 0 if i in (1, 2, 3) else 1, 20 + i * 12, 420000)
            for i in range(5)
        ]
        for wave in range(3):
            base = now - timedelta(hours=64 - wave * 20)
            amt = 340000.0
            for j in range(4):
                add_tx(chain[j], chain[j + 1], amt, base + timedelta(minutes=j * 18), "IMPS", "layering", f"Layering hop {j+1}")
                amt *= 0.97

    elif scenario_key == "mixed_activity":
        mer = add_acct(f"MER-MIX-{run_suffix}", "PureBrew Cafe (Demo Merchant)", b[1], "merchant", 1, 820, 620000)
        sup = add_acct(f"BUS-MIX-{run_suffix}", "BeanDirect Wholesale (Demo)", b[3], "business", 1, 900, 950000)
        for i in range(12):
            c = add_acct(f"ACC-MC-{run_suffix}-{i+1}", f"Cafe Customer #{i+1}", b[i % 5], "individual", 1, 350, 48000)
            add_tx(c, mer, 580 + i * 95, now - timedelta(hours=60 - i * 4), "UPI", "merchant_payment", "Cafe order")
            add_tx(c, mer, 420 + i * 60, now - timedelta(hours=30 - i * 2), "UPI", "merchant_payment", "Coffee order")
        add_tx(mer, sup, 9500, now - timedelta(hours=12), "NEFT", "business_payout", "Coffee bean order")

        ring = [
            add_acct(f"ACC-MXR-{run_suffix}-{i+1}", f"Suspect Ring #{i+1} (Demo)", b[(i + 2) % 5], "individual", 0, 18, 300000)
            for i in range(3)
        ]
        for wave in range(2):
            base = now - timedelta(hours=24 - wave * 10)
            amt = 240000.0
            for j in range(3):
                add_tx(ring[j], ring[(j + 1) % 3], amt, base + timedelta(minutes=j * 15), "IMPS", "circular", "Rapid circular transfer")
                amt *= 0.98

    conn.executemany(
        """
        INSERT INTO accounts (
            account_id, account_name, bank_code, account_type, kyc_verified,
            opened_date, country, opening_balance, currency, dataset_source, scenario_tag
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        created_accounts,
    )
    conn.executemany(
        """
        INSERT INTO transactions (
            transaction_id, sender_account, receiver_account, sender_bank, receiver_bank,
            amount, currency, timestamp, status, channel, tx_type, memo,
            dataset_source, scenario_tag, source_label
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        created_txs,
    )

    # Run the REAL detection engine immediately
    det = run_detection(conn, use_isolation_forest=True)

    # Gather actual detected outcome for THIS scenario's accounts
    sc_ids = [a[0] for a in created_accounts]
    ph = ",".join("?" for _ in sc_ids)
    scored_rows = conn.execute(
        f"""
        SELECT account_id, account_name, account_type, bank_code, risk_score, risk_category, reason_codes, is_flagged
        FROM accounts WHERE account_id IN ({ph})
        ORDER BY risk_score DESC
        """,
        tuple(sc_ids),
    ).fetchall()

    flagged_in_scenario = []
    reason_set = set()
    for r in scored_rows:
        codes = json.loads(r["reason_codes"] or "[]")
        for c in codes:
            if c.get("code") != "MERCHANT_PROTECTED_PROFILE":
                reason_set.add(c.get("code"))
        if r["is_flagged"] == 1:
            flagged_in_scenario.append({
                "account_id": r["account_id"],
                "account_name": r["account_name"],
                "account_type": r["account_type"],
                "risk_score": r["risk_score"],
                "risk_category": r["risk_category"],
                "reason_codes": [c.get("code") for c in codes],
            })

    summary = {
        "accounts_created": len(created_accounts),
        "transactions_created": len(created_txs),
        "flagged_count": len(flagged_in_scenario),
        "detected_reason_codes": sorted(reason_set),
        "flagged_accounts": flagged_in_scenario,
        "all_accounts": [
            {
                "account_id": r["account_id"],
                "account_type": r["account_type"],
                "risk_score": r["risk_score"],
                "risk_category": r["risk_category"],
            }
            for r in scored_rows
        ],
    }

    sc_run_id = f"SCN-{uuid.uuid4().hex[:8].upper()}"
    conn.execute(
        """
        INSERT INTO scenario_runs (
            scenario_run_id, scenario_key, scenario_name, scenario_tag,
            description, accounts_created, transactions_created, detected_summary, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            sc_run_id, scenario_key, meta["name"], tag, meta["description"],
            len(created_accounts), len(created_txs), json.dumps(summary), now_utc_iso(),
        ),
    )

    return {
        "scenario_run_id": sc_run_id,
        "scenario_key": scenario_key,
        "scenario_name": meta["name"],
        "scenario_tag": tag,
        "summary": summary,
        "detection_run": det,
    }


def reset_scenario(conn: sqlite3.Connection, scenario_tag: str) -> Dict[str, Any]:
    deleted = delete_scenario_records(conn, scenario_tag)
    if deleted["accounts_deleted"] == 0 and deleted["transactions_deleted"] == 0:
        raise FileNotFoundError(f"Scenario tag '{scenario_tag}' not found.")
    det = run_detection(conn, use_isolation_forest=True)
    return {
        "status": "reset",
        "scenario_tag": scenario_tag,
        "deleted": deleted,
        "detection_run": det,
    }
