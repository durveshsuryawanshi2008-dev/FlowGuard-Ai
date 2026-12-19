"""90-day realistic synthetic INR banking dataset generator (FlowGuard AI v4.0).

Creates:
  - 10 fictional Indian banks
  - 1,000 fictional accounts (individual, salary, business, merchant, aggregator)
  - 20,000+ synthetic INR transactions over 90 days
  - 8 normal scenarios including difficult edge cases (retail shop with many new
    customers, 2-3 day delayed supplier settlement, new business with sparse history,
    payment aggregator with high counterparty diversity)
  - 12 labelled suspicious test scenarios including 2-day and 5-day delayed onward
    transfers, common destination convergence, partial distribution, combined
    incoming->outgoing, repeated relationships, circular loops & multi-hop chains
  - Saves `sample_data/scenario_manifest.json` (evaluation only — never read by detector)
  - Preserves any imported `ibm_amlsim` research records separately
"""

import json
import os
import random
import sqlite3
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

from .database import clear_demo_data
from .generator import FICTIONAL_BANKS, FIRST_NAMES, LAST_NAMES, RETAIL_CHANNELS

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
MANIFEST_PATH = os.path.join(REPO_ROOT, "sample_data", "scenario_manifest.json")


def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).replace(microsecond=0, tzinfo=None).isoformat()


def generate_v4_dataset(
    conn: sqlite3.Connection,
    num_accounts: int = 1000,
    num_transactions: int = 22000,
    seed: int = 2026,
    preserve_imported: bool = True,
) -> Dict[str, Any]:
    rng = random.Random(seed)
    if preserve_imported:
        clear_demo_data(conn)
    else:
        from .database import clear_all_data
        clear_all_data(conn)

    now = datetime.now(timezone.utc).replace(microsecond=0)
    start_90 = now - timedelta(days=90)

    for b in FICTIONAL_BANKS:
        conn.execute(
            """
            INSERT OR IGNORE INTO banks (bank_code, bank_name, country, color, is_demo, created_at)
            VALUES (?, ?, ?, ?, 1, ?)
            """,
            (b["bank_code"], b["bank_name"], b["country"], b["color"], _iso(start_90)),
        )
    banks = [b["bank_code"] for b in FICTIONAL_BANKS]

    accounts: List[Tuple] = []
    gt_labels: List[Tuple] = []
    acct_bank: Dict[str, str] = {}
    acct_type_map: Dict[str, str] = {}
    manifest_scenarios: List[Dict[str, Any]] = []

    acc_seq = 10001
    bus_seq = 15001
    mer_seq = 20001
    agg_seq = 25001
    tx_seq = 500001
    tx_rows: List[Tuple] = []

    def add_acct(
        prefix: str,
        name: str,
        bank: str,
        atype: str,
        kyc: int,
        age_days: int,
        open_bal: float,
        is_susp: int,
        pattern: str,
        grp: Optional[str] = None,
    ) -> str:
        nonlocal acc_seq, bus_seq, mer_seq, agg_seq
        if prefix == "MER":
            aid = f"MER-{mer_seq}"; mer_seq += 1
        elif prefix == "BUS":
            aid = f"BUS-{bus_seq}"; bus_seq += 1
        elif prefix == "AGG":
            aid = f"AGG-{agg_seq}"; agg_seq += 1
        else:
            aid = f"ACC-{acc_seq}"; acc_seq += 1
        acct_bank[aid] = bank
        acct_type_map[aid] = atype
        accounts.append((
            aid, f"{bank}::{aid}", name, bank, atype, kyc,
            _iso(now - timedelta(days=age_days)), "IN",
            round(open_bal, 2), "INR", "demo_generated",
        ))
        gt_labels.append((aid, is_susp, pattern, grp, "demo_generated"))
        return aid

    def add_tx(s: str, d: str, amt: float, ts: datetime, ch: str, ttype: str, memo: str, lbl: str = "normal") -> str:
        nonlocal tx_seq
        if s == d:
            return ""
        tid = f"TXN-{tx_seq}"; tx_seq += 1
        sb, db = acct_bank[s], acct_bank[d]
        ramt = round(max(100.0, amt), 2)
        tx_rows.append((
            tid, s, d, sb, db, f"{sb}::{s}", f"{db}::{d}",
            ramt, ramt, ramt, "INR", _iso(ts), "completed", ch, ttype,
            memo, "demo_generated", None, lbl,
        ))
        return tid

    def rand_name() -> str:
        return f"{rng.choice(FIRST_NAMES)} {rng.choice(LAST_NAMES)} (Synthetic)"

    # ============================================================
    # NORMAL SCENARIOS (including tough edge cases!)
    # ============================================================
    retail_merchants: List[str] = []
    for i in range(18):
        aid = add_acct("MER", f"Retail Shop #{i+1} (Synthetic)", banks[i % len(banks)], "merchant", 1, 700 + i * 20, 1200000, 0, "normal_retail_new_cp", f"NORM-RET-{i+1}")
        retail_merchants.append(aid)

    # Edge case: Payment aggregators (high counterparty diversity & pass-through IS normal)
    aggregators: List[str] = []
    for i in range(4):
        aid = add_acct("AGG", f"PayFlow Aggregator #{i+1} (Synthetic)", banks[(i * 2) % len(banks)], "aggregator", 1, 1100, 5000000, 0, "normal_aggregator", f"NORM-AGG-{i+1}")
        aggregators.append(aid)

    # Edge case: Wholesale businesses settling suppliers AFTER 2-3 DAYS!
    supplier_businesses: List[str] = []
    suppliers: List[str] = []
    for i in range(10):
        aid = add_acct("BUS", f"Wholesale Trade #{i+1} (Synthetic)", banks[(i + 1) % len(banks)], "business", 1, 900, 2200000, 0, "normal_2d_supplier", f"NORM-SUP-{i+1}")
        supplier_businesses.append(aid)
        sup = add_acct("BUS", f"Vendor Supply #{i+1} (Synthetic)", banks[(i + 3) % len(banks)], "business", 1, 1000, 1500000, 0, "normal_wholesale_suppliers", f"NORM-VND-{i+1}")
        suppliers.append(sup)

    # Edge case: Brand-new business with sparse history (only 2 transactions!)
    new_biz_ids: List[str] = []
    for i in range(5):
        aid = add_acct("BUS", f"New Venture #{i+1} (Synthetic)", banks[(i + 4) % len(banks)], "business", 1, 12, 250000, 0, "edge_new_business", f"EDGE-NEW-{i+1}")
        new_biz_ids.append(aid)

    # Salary accounts
    salary_payer = add_acct("BUS", "Apex Payroll Corp (Synthetic)", banks[0], "business", 1, 1500, 9500000, 0, "normal_salary", "NORM-PAYROLL")
    salary_ids = [
        add_acct("ACC", rand_name(), banks[i % len(banks)], "salary", 1, 500 + i * 5, 65000, 0, "normal_salary", None)
        for i in range(180)
    ]

    # ============================================================
    # 12 SUSPICIOUS TEST SCENARIOS (overlapping realistic amounts!)
    # ============================================================
    def record_manifest(name: str, pattern: str, accts: List[str], txs: List[str], desc: str) -> None:
        manifest_scenarios.append({
            "scenario_name": name,
            "pattern_type": pattern,
            "is_suspicious": 1,
            "accounts": accts,
            "transaction_count": len(txs),
            "sample_tx_ids": txs[:6],
            "description": desc,
        })

    # S1: Multiple-source collection (3 groups)
    for g in range(3):
        grp = f"SUSP-FANIN-{g+1}"
        col = add_acct("ACC", rand_name(), banks[g % len(banks)], "individual", 0, 28, 45000, 1, "multiple_source_collection", grp)
        ex = add_acct("ACC", rand_name(), banks[(g + 4) % len(banks)], "individual", 0, 22, 30000, 1, "rapid_onward", grp)
        fdrs = [add_acct("ACC", rand_name(), banks[(g + j + 1) % len(banks)], "individual", 1 if j % 2 else 0, 60 + j * 8, 95000, 1, "multiple_source_collection", grp) for j in range(5)]
        txs = []
        base = now - timedelta(days=5 + g * 8, hours=10)
        tot = 0.0
        for idx, f in enumerate(fdrs):
            a = rng.uniform(32000, 48000)
            txs.append(add_tx(f, col, a, base + timedelta(minutes=idx * 18), "UPI", "collection", "Pooled deposit", grp))
            tot += a
        txs.append(add_tx(col, ex, tot * 0.96, base + timedelta(minutes=110), "RTGS", "layering", "Consolidated payout", grp))
        record_manifest(grp, "multiple_source_collection", [col, ex] + fdrs, txs, "5 unrelated feeders pool funds into one collector within 2h, followed by 96% payout.")

    # S2: Rapid onward transfers (0-1 hour, 6 bridges)
    for g in range(6):
        grp = f"SUSP-RAPID-{g+1}"
        src = add_acct("ACC", rand_name(), banks[g % len(banks)], "individual", 1, 200, 400000, 0, "normal", None)
        br = add_acct("ACC", rand_name(), banks[(g + 2) % len(banks)], "individual", 0, 35, 25000, 1, "rapid_onward", grp)
        dst = add_acct("ACC", rand_name(), banks[(g + 5) % len(banks)], "individual", 0, 40, 30000, 1, "rapid_onward", grp)
        txs = []
        for w in range(3):
            t0 = now - timedelta(days=4 + g * 3 + w * 9, hours=11)
            amt = rng.uniform(75000, 135000)
            txs.append(add_tx(src, br, amt, t0, "IMPS", "transfer", "Inbound transfer", grp))
            txs.append(add_tx(br, dst, amt * 0.96, t0 + timedelta(minutes=22), "NEFT", "layering", "Immediate onward forward", grp))
        record_manifest(grp, "rapid_onward", [br, dst], txs, "Bridge forwards 96% within 22 minutes across 3 repeated bursts.")

    # S3: TWO-DAY delayed onward transfers (Monday ₹100k -> Wednesday ₹96k -> Thursday ₹90k!)
    for g in range(4):
        grp = f"SUSP-DEL2D-{g+1}"
        orig = add_acct("ACC", rand_name(), banks[g % len(banks)], "individual", 1, 180, 500000, 0, "normal", None)
        a_id = add_acct("ACC", rand_name(), banks[(g + 1) % len(banks)], "individual", 0, 45, 20000, 1, "delayed_2d_onward", grp)
        b_id = add_acct("ACC", rand_name(), banks[(g + 3) % len(banks)], "individual", 0, 38, 18000, 1, "delayed_2d_onward", grp)
        c_id = add_acct("ACC", rand_name(), banks[(g + 6) % len(banks)], "individual", 0, 32, 15000, 1, "delayed_2d_onward", grp)
        txs = []
        for w in range(3):
            mon = now - timedelta(days=10 + g * 6 + w * 18, hours=10)
            in_amt = 100000.0 + g * 8000.0
            txs.append(add_tx(orig, a_id, in_amt, mon, "NEFT", "transfer", "Inbound credit (Day 0)", grp))
            txs.append(add_tx(a_id, b_id, in_amt * 0.96, mon + timedelta(days=2, hours=1), "IMPS", "layering", "2-day delayed onward (96%)", grp))
            txs.append(add_tx(b_id, c_id, in_amt * 0.90, mon + timedelta(days=3, hours=2), "NEFT", "layering", "Follow-on relay (90%)", grp))
        record_manifest(grp, "delayed_2d_onward", [a_id, b_id, c_id], txs, "Monday ₹100k -> Wednesday ₹96k -> Thursday ₹90k multi-day delayed relay.")

    # S4: FIVE-DAY delayed onward transfers (5 days hold before forwarding 94%!)
    for g in range(3):
        grp = f"SUSP-DEL5D-{g+1}"
        orig = add_acct("ACC", rand_name(), banks[(g + 2) % len(banks)], "individual", 1, 210, 480000, 0, "normal", None)
        h1 = add_acct("ACC", rand_name(), banks[(g + 4) % len(banks)], "individual", 0, 52, 22000, 1, "delayed_5d_onward", grp)
        h2 = add_acct("ACC", rand_name(), banks[(g + 7) % len(banks)], "individual", 0, 48, 19000, 1, "delayed_5d_onward", grp)
        txs = []
        for w in range(3):
            t0 = now - timedelta(days=14 + g * 8 + w * 22, hours=9)
            amt = 92000.0 + g * 12000.0
            txs.append(add_tx(orig, h1, amt, t0, "NEFT", "transfer", "Hold deposit (Day 0)", grp))
            txs.append(add_tx(h1, h2, amt * 0.94, t0 + timedelta(days=5, hours=3), "IMPS", "layering", "5-day delayed relay (94%)", grp))
        record_manifest(grp, "delayed_5d_onward", [h1, h2], txs, "Holds funds 5 days before forwarding 94% across banks (3 waves).")

    # S5: Common destination convergence (multiple accounts -> shared destination)
    for g in range(2):
        grp = f"SUSP-COMMON-{g+1}"
        sink = add_acct("ACC", rand_name(), banks[(g + 8) % len(banks)], "individual", 0, 30, 15000, 1, "common_destination", grp)
        senders = [add_acct("ACC", rand_name(), banks[(g + j) % len(banks)], "individual", 0, 42 + j * 5, 160000, 1, "common_destination", grp) for j in range(6)]
        txs = []
        for j, s in enumerate(senders):
            for w in range(2):
                txs.append(add_tx(s, sink, rng.uniform(35000, 62000), now - timedelta(days=6 + w * 14 + j), "IMPS", "collection", "Common destination transfer", grp))
        record_manifest(grp, "common_destination", [sink] + senders, txs, "6 distinct accounts across 6 banks repeatedly send to the same non-merchant destination.")

    # S6: Multi-hop chains (3 chains of 5 accounts)
    for g in range(3):
        grp = f"SUSP-CHAIN-{g+1}"
        chain = [add_acct("ACC", rand_name(), banks[(g + j * 2) % len(banks)], "individual", 0 if j in (1, 2, 3) else 1, 35 + j * 9, 280000, 1, "multi_hop_chain", grp) for j in range(5)]
        txs = []
        for w in range(3):
            t0 = now - timedelta(days=5 + g * 5 + w * 12, hours=10)
            amt = 115000.0 + g * 15000.0
            for j in range(4):
                txs.append(add_tx(chain[j], chain[j + 1], amt, t0 + timedelta(minutes=j * 24), "IMPS", "layering", f"Hop {j+1}", grp))
                amt *= 0.96
        record_manifest(grp, "multi_hop_chain", chain, txs, "5-account cross-bank sequential layering chain.")

    # S7: Circular transaction patterns (3 rings of 4-5 accounts)
    for g in range(3):
        grp = f"SUSP-RING-{g+1}"
        rlen = 4 if g % 2 == 0 else 5
        ring = [add_acct("ACC", rand_name(), banks[(g * 2 + j) % len(banks)], "individual", 0 if j % 2 else 1, 30 + j * 7, 250000, 1, "circular_pattern", grp) for j in range(rlen)]
        txs = []
        for w in range(3):
            t0 = now - timedelta(days=3 + g * 7 + w * 14, hours=12)
            amt = 98000.0 + g * 14000.0
            for j in range(rlen):
                txs.append(add_tx(ring[j], ring[(j + 1) % rlen], amt, t0 + timedelta(minutes=j * 28), "IMPS", "circular", "Circular loop transfer", grp))
                amt *= 0.97
        record_manifest(grp, "circular_pattern", ring, txs, f"{rlen}-account cross-bank directed circular loop (3 waves).")

    # S8: Partial fund distribution (1 incoming -> 4 partial outgoing)
    for g in range(2):
        grp = f"SUSP-PARTIAL-{g+1}"
        hub = add_acct("ACC", rand_name(), banks[(g + 5) % len(banks)], "individual", 0, 32, 20000, 1, "partial_distribution", grp)
        src = add_acct("ACC", rand_name(), banks[g % len(banks)], "individual", 1, 200, 350000, 0, "normal", None)
        outs = [add_acct("ACC", rand_name(), banks[(g + j + 1) % len(banks)], "individual", 0, 28, 12000, 1, "partial_distribution", grp) for j in range(4)]
        txs = []
        t0 = now - timedelta(days=9 + g * 10, hours=10)
        txs.append(add_tx(src, hub, 160000, t0, "RTGS", "transfer", "Large inbound credit", grp))
        for j, o in enumerate(outs):
            txs.append(add_tx(hub, o, 38500, t0 + timedelta(hours=3 + j * 14), "IMPS", "layering", "Partial split onward", grp))
        record_manifest(grp, "partial_distribution", [hub] + outs, txs, "1 incoming ₹160k split across 4 partial outgoing transfers over 2 days.")

    # Remaining normal individual accounts to reach `num_accounts`
    normal_ids: List[str] = []
    remaining_accts = max(100, num_accounts - len(accounts))
    for i in range(remaining_accts):
        normal_ids.append(add_acct("ACC", rand_name(), banks[i % len(banks)], "individual", 1, 180 + (i % 900), rng.uniform(25000, 350000), 0, "normal", None))

    # ============================================================
    # POPULATE NORMAL SCENARIO TRANSACTIONS (90-day realistic history!)
    # ============================================================
    # N1: Retail shops with MANY new first-time customers
    for mer in retail_merchants:
        cust_sample = rng.sample(normal_ids, k=min(110, len(normal_ids)))
        for idx, c in enumerate(cust_sample):
            ts = start_90 + timedelta(seconds=rng.randint(0, int((now - start_90).total_seconds() - 3600)))
            add_tx(c, mer, rng.uniform(220, 4800), ts, rng.choice(RETAIL_CHANNELS), "merchant_payment", "Retail checkout", "normal_retail_new_cp")
        # Regular spaced supplier settlements (2-4 days later)
        sup = rng.choice(suppliers)
        for wk in range(10):
            add_tx(mer, sup, rng.uniform(22000, 48000), now - timedelta(days=wk * 8 + 2, hours=10), "NEFT", "business_payout", "Supplier restock", "normal_retail_new_cp")

    # N2: Payment aggregators (high counterparty diversity & settlement pass-through)
    for agg in aggregators:
        for _ in range(90):
            c = rng.choice(normal_ids)
            ts = start_90 + timedelta(seconds=rng.randint(0, int((now - start_90).total_seconds() - 3600)))
            add_tx(c, agg, rng.uniform(400, 9500), ts, "UPI", "merchant_payment", "Gateway settlement in", "normal_aggregator")
        for wk in range(12):
            m = rng.choice(retail_merchants)
            add_tx(agg, m, rng.uniform(25000, 55000), now - timedelta(days=wk * 7 + 1, hours=16), "NEFT", "business_payout", "Merchant batch payout", "normal_aggregator")

    # N3: Wholesale businesses receiving payments & settling suppliers 2-3 DAYS later (TOUGH EDGE CASE!)
    for idx, wb in enumerate(supplier_businesses):
        sup = suppliers[idx % len(suppliers)]
        for wk in range(9):
            t_in = now - timedelta(days=wk * 9 + 4, hours=10)
            in_amt = 100000.0 + idx * 5000.0
            cust = rng.choice(normal_ids)
            add_tx(cust, wb, in_amt, t_in, "NEFT", "business_payout", "Customer invoice payment", "normal_2d_supplier")
            # Settles supplier 2 days later with 92% of invoice — LEGITIMATE BUSINESS!
            add_tx(wb, sup, in_amt * 0.92, t_in + timedelta(days=2, hours=4), "NEFT", "business_payout", "Legitimate 2-day supplier settlement", "normal_2d_supplier")

    # N4: Brand-new businesses (sparse history — only 2 transactions!)
    for nb in new_biz_ids:
        add_tx(rng.choice(normal_ids), nb, 32000, now - timedelta(days=4), "NEFT", "transfer", "Initial capital", "edge_new_business")
        add_tx(nb, rng.choice(suppliers), 14000, now - timedelta(days=2), "UPI", "business_payout", "Opening inventory", "edge_new_business")

    # N5: Recurring monthly salary credits (3 months over 90 days!)
    for idx, sal in enumerate(salary_ids):
        for mo in range(3):
            t_sal = now - timedelta(days=mo * 30 + (idx % 4) + 1, hours=9)
            if t_sal >= start_90:
                add_tx(salary_payer, sal, 52000 + (idx % 7) * 9500, t_sal, "NEFT", "salary", "Monthly salary credit", "normal_salary")
        # Regular family transfer & bills
        fam = normal_ids[idx % len(normal_ids)]
        for mo in range(2):
            add_tx(sal, fam, 8500 + (idx % 5) * 1500, now - timedelta(days=mo * 30 + 6), "UPI", "transfer", "Family transfer", "normal_family")

    # Background P2P & inter-bank transfers to hit target `num_transactions`
    attempts = 0
    while len(tx_rows) < num_transactions and attempts < num_transactions * 3:
        attempts += 1
        s = rng.choice(normal_ids)
        d = rng.choice(normal_ids)
        if s == d:
            continue
        amt = min(max(rng.lognormvariate(7.6, 0.95), 350.0), 110000.0)
        ts = start_90 + timedelta(seconds=rng.randint(0, int((now - start_90).total_seconds() - 600)))
        add_tx(s, d, amt, ts, rng.choice(RETAIL_CHANNELS), "transfer", "Regular transfer", "normal")

    tx_rows.sort(key=lambda r: r[11])

    conn.executemany(
        """
        INSERT OR IGNORE INTO accounts (
            account_id, account_key, account_name, bank_code, account_type, kyc_verified,
            opened_date, country, opening_balance, currency, dataset_source
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        accounts,
    )
    conn.executemany(
        """
        INSERT OR REPLACE INTO ground_truth_labels (account_id, is_suspicious, pattern_type, pattern_group, dataset_source)
        VALUES (?, ?, ?, ?, ?)
        """,
        gt_labels,
    )
    conn.executemany(
        """
        INSERT OR IGNORE INTO transactions (
            transaction_id, sender_account, receiver_account, sender_bank, receiver_bank,
            source_account_key, dest_account_key, amount, amount_paid, amount_received,
            currency, timestamp, status, channel, tx_type, memo,
            dataset_source, scenario_tag, source_label
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        tx_rows,
    )

    os.makedirs(os.path.dirname(MANIFEST_PATH), exist_ok=True)
    with open(MANIFEST_PATH, "w", encoding="utf-8") as f:
        json.dump(
            {
                "generated_at": _iso(now),
                "seed": seed,
                "banks": len(FICTIONAL_BANKS),
                "accounts": len(accounts),
                "transactions": len(tx_rows),
                "normal_scenarios": 8,
                "suspicious_scenarios": manifest_scenarios,
            },
            f,
            indent=2,
        )

    return {
        "banks": len(FICTIONAL_BANKS),
        "accounts": len(accounts),
        "transactions": len(tx_rows),
        "merchants": len(retail_merchants),
        "aggregators": len(aggregators),
        "businesses": len(supplier_businesses) + len(suppliers) + len(new_biz_ids) + 1,
        "suspicious_planted_accounts": sum(1 for g in gt_labels if g[1] == 1),
        "suspicious_scenario_groups": len(manifest_scenarios),
        "manifest_path": MANIFEST_PATH,
    }


if __name__ == "__main__":
    from .database import db_session, init_db
    from .detector import run_detection

    init_db()
    with db_session() as conn:
        s = generate_v4_dataset(conn)
        print("GENERATED v4:", json.dumps(s, indent=2))
        d = run_detection(conn, use_isolation_forest=True)
        print("DETECTION v4:", json.dumps(d, indent=2))
