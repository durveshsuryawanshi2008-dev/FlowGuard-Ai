"""Reproducible large-scale synthetic INR banking generator for FlowGuard AI v3.0.

Generates (configurable, default seed=2026):
  - 10 fictional Indian banks
  - 2,000 fictional accounts (individual, salary, business, merchant)
  - 25,000 synthetic INR transactions (configurable up to 100,000)
  - Composite account identity (`BANK_CODE::ACCOUNT_ID`)
  - Legitimate high-volume profiles: grocery merchant, online marketplace,
    salary processing company, utility payment company
  - 8 labelled suspicious patterns: fan-in, fan-out, rapid forwarding,
    circular transactions, scatter-gather, gather-scatter, multi-hop transfers,
    and structured transactions (stored strictly in `ground_truth_labels`)
"""

import os
import random
import sqlite3
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional, Tuple

import pandas as pd

from .database import clear_demo_data

FICTIONAL_BANKS = [
    {"bank_code": "DNBL", "bank_name": "Demo National Bank", "country": "IN", "color": "#2563eb"},
    {"bank_code": "UCBL", "bank_name": "Unity Commercial Bank", "country": "IN", "color": "#0284c7"},
    {"bank_code": "HDBL", "bank_name": "Horizon Digital Bank", "country": "IN", "color": "#4f46e5"},
    {"bank_code": "MCBL", "bank_name": "Metro Cooperative Bank", "country": "IN", "color": "#059669"},
    {"bank_code": "WPBL", "bank_name": "Western Payments Bank", "country": "IN", "color": "#0891b2"},
    {"bank_code": "ABCL", "bank_name": "Apex Bharat Commercial", "country": "IN", "color": "#7c3aed"},
    {"bank_code": "NGBL", "bank_name": "NorthGrid Bank", "country": "IN", "color": "#0d9488"},
    {"bank_code": "SPBL", "bank_name": "Summit Payments Bank", "country": "IN", "color": "#d97706"},
    {"bank_code": "CSBL", "bank_name": "Crestline Savings Bank", "country": "IN", "color": "#64748b"},
    {"bank_code": "VFBL", "bank_name": "Vector Financial Bank", "country": "IN", "color": "#dc2626"},
]

SPECIAL_MERCHANTS = [
    ("CityFresh Grocery Merchant (Demo)", "merchant"),
    ("BharatKart Online Marketplace (Demo)", "merchant"),
    ("PayBridge Salary Processing Co (Demo)", "business"),
    ("GridSpark Utility Payments Co (Demo)", "merchant"),
    ("CarePlus Pharmacy Chain (Demo)", "merchant"),
    ("MetroRail Transit Pass (Demo)", "merchant"),
    ("CloudGrid SaaS India (Demo)", "merchant"),
    ("UrbanBite Food Delivery (Demo)", "merchant"),
    ("BrightNet Telecom (Demo)", "merchant"),
    ("EcoFuel Stations (Demo)", "merchant"),
]

FIRST_NAMES = [
    "Aarav", "Anaya", "Rohan", "Meera", "Ishaan", "Kavya", "Vikram", "Diya",
    "Arjun", "Sana", "Kabir", "Neha", "Dev", "Riya", "Siddharth", "Pooja",
    "Karan", "Tara", "Nikhil", "Isha", "Manav", "Shreya", "Varun", "Aisha",
    "Pranav", "Nandini", "Harsh", "Simran", "Yash", "Aditi", "Tanmay", "Kritika",
]
LAST_NAMES = ["Demo-K", "Demo-R", "Demo-S", "Demo-M", "Demo-P", "Demo-N", "Demo-V", "Demo-T", "Demo-B", "Demo-D"]
RETAIL_CHANNELS = ["UPI", "IMPS", "CARD", "NEFT"]
NORMAL_MEMOS = [
    "Monthly utility bill", "Grocery checkout", "UPI merchant payment", "Rent payment",
    "Pharmacy purchase", "Online shopping", "Mobile recharge", "Transit pass",
    "Supplier payment", "Household expense", "Family transfer", "Recurring transfer",
]


def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).replace(microsecond=0, tzinfo=None).isoformat()


def generate_synthetic_dataset(
    conn: sqlite3.Connection,
    num_accounts: int = 2000,
    num_transactions: int = 25000,
    seed: Optional[int] = 2026,
    preserve_imported: bool = True,
) -> Dict[str, int]:
    """Generate a reproducible multi-bank synthetic INR banking dataset."""
    rng = random.Random(seed if seed is not None else 2026)
    if preserve_imported:
        clear_demo_data(conn)
    else:
        from .database import clear_all_data
        clear_all_data(conn)

    now = datetime.now(timezone.utc).replace(microsecond=0)
    start_window = now - timedelta(days=30)

    for bank in FICTIONAL_BANKS:
        conn.execute(
            """
            INSERT OR IGNORE INTO banks (bank_code, bank_name, country, color, is_demo, created_at)
            VALUES (?, ?, ?, ?, 1, ?)
            """,
            (bank["bank_code"], bank["bank_name"], bank["country"], bank["color"], _iso(start_window)),
        )

    bank_codes = [b["bank_code"] for b in FICTIONAL_BANKS]
    accounts: List[Tuple] = []
    ground_truth: List[Tuple] = []
    acct_bank: Dict[str, str] = {}

    acc_seq = 10001
    bus_seq = 15001
    mer_seq = 20001

    def make_account(
        aid: str,
        name: str,
        bank: str,
        atype: str,
        kyc: int,
        age_days: int,
        opening_bal: float,
        is_susp: int,
        pattern: str,
        group: Optional[str] = None,
    ) -> str:
        acct_bank[aid] = bank
        acct_key = f"{bank}::{aid}"
        accounts.append((
            aid, acct_key, name, bank, atype, kyc, _iso(now - timedelta(days=age_days)),
            "IN", round(opening_bal, 2), "INR", "demo_generated",
        ))
        ground_truth.append((aid, is_susp, pattern, group, "demo_generated"))
        return aid

    def next_acc() -> str:
        nonlocal acc_seq
        v = f"ACC-{acc_seq}"
        acc_seq += 1
        return v

    def next_bus() -> str:
        nonlocal bus_seq
        v = f"BUS-{bus_seq}"
        bus_seq += 1
        return v

    def next_mer() -> str:
        nonlocal mer_seq
        v = f"MER-{mer_seq}"
        mer_seq += 1
        return v

    def rand_person() -> str:
        return f"{rng.choice(FIRST_NAMES)} {rng.choice(LAST_NAMES)} (Synthetic)"

    # 1. Special high-volume legitimate merchant & payroll profiles
    merchant_ids: List[str] = []
    business_ids: List[str] = []
    num_merchants = max(10, min(40, num_accounts // 55))
    for i in range(num_merchants):
        if i < len(SPECIAL_MERCHANTS):
            mname, mtype = SPECIAL_MERCHANTS[i]
        else:
            mname, mtype = (f"Demo Merchant Store #{i+1} (Synthetic)", "merchant")
        aid = next_mer() if mtype == "merchant" else next_bus()
        make_account(aid, mname, bank_codes[i % len(bank_codes)], mtype, 1, rng.randint(500, 1800), rng.uniform(800000, 4500000), 0, "legitimate_merchant", None)
        if mtype == "merchant":
            merchant_ids.append(aid)
        else:
            business_ids.append(aid)

    # Extra normal business accounts
    num_businesses = max(12, num_accounts // 45)
    for i in range(num_businesses):
        aid = next_bus()
        make_account(aid, f"Demo Enterprise #{i+1} (Synthetic)", bank_codes[(i + 2) % len(bank_codes)], "business", 1, rng.randint(360, 1600), rng.uniform(1200000, 6000000), 0, "normal", None)
        business_ids.append(aid)

    # 2. Plant diverse labelled suspicious patterns (scaled reasonably with account count)
    scale = max(1, num_accounts // 400)  # e.g., 5x for 2,000 accounts
    ring_groups: List[List[str]] = []
    fan_in_groups: List[Dict] = []
    fan_out_groups: List[Dict] = []
    scatter_gather_groups: List[Dict] = []
    chain_groups: List[List[str]] = []
    passthrough_ids: List[str] = []
    structured_ids: List[str] = []

    # 2A. Circular rings
    for r_i in range(scale * 2):
        r_size = 4 if r_i % 2 == 0 else 5
        grp = f"RING-{r_i+1:02d}"
        sbanks = bank_codes[:]
        rng.shuffle(sbanks)
        members = [make_account(next_acc(), rand_person(), sbanks[j % len(sbanks)], "individual", 0 if j % 2 else 1, rng.randint(15, 120), rng.uniform(120000, 450000), 1, "circular_ring", grp) for j in range(r_size)]
        ring_groups.append(members)

    # 2B. Fan-in collection hubs
    for f_i in range(scale * 2):
        grp = f"FANIN-{f_i+1:02d}"
        collector = make_account(next_acc(), rand_person(), bank_codes[f_i % len(bank_codes)], "individual", 0, rng.randint(10, 75), rng.uniform(35000, 120000), 1, "fan_in_collector", grp)
        feeders = [make_account(next_acc(), rand_person(), bank_codes[(f_i + j + 1) % len(bank_codes)], "individual", 1 if j % 2 else 0, rng.randint(14, 150), rng.uniform(90000, 260000), 1, "fan_in_collector", grp) for j in range(5)]
        exit_a = make_account(next_acc(), rand_person(), bank_codes[(f_i + 6) % len(bank_codes)], "individual", 0, rng.randint(10, 60), rng.uniform(40000, 140000), 1, "rapid_forwarding", grp)
        fan_in_groups.append({"grp": grp, "collector": collector, "feeders": feeders, "exit": exit_a})

    # 2C. Fan-out dispersion
    for fo_i in range(scale):
        grp = f"FANOUT-{fo_i+1:02d}"
        hub = make_account(next_acc(), rand_person(), bank_codes[(fo_i + 3) % len(bank_codes)], "individual", 0, rng.randint(12, 65), rng.uniform(400000, 900000), 1, "fan_out", grp)
        mules = [make_account(next_acc(), rand_person(), bank_codes[(fo_i + j + 4) % len(bank_codes)], "individual", 0, rng.randint(10, 90), rng.uniform(20000, 90000), 1, "fan_out", grp) for j in range(5)]
        fan_out_groups.append({"grp": grp, "hub": hub, "mules": mules})

    # 2D. Scatter-gather / gather-scatter
    for sg_i in range(scale):
        grp = f"SCGAT-{sg_i+1:02d}"
        src = make_account(next_acc(), rand_person(), bank_codes[sg_i % len(bank_codes)], "individual", 0, rng.randint(10, 60), rng.uniform(350000, 750000), 1, "scatter_gather", grp)
        mids = [make_account(next_acc(), rand_person(), bank_codes[(sg_i + j + 1) % len(bank_codes)], "individual", 0, rng.randint(12, 75), rng.uniform(30000, 80000), 1, "scatter_gather", grp) for j in range(4)]
        sink = make_account(next_acc(), rand_person(), bank_codes[(sg_i + 5) % len(bank_codes)], "individual", 0, rng.randint(8, 45), rng.uniform(20000, 60000), 1, "gather_scatter", grp)
        scatter_gather_groups.append({"grp": grp, "src": src, "mids": mids, "sink": sink})

    # 2E. Multi-hop layering chains
    for c_i in range(scale * 2):
        grp = f"CHAIN-{c_i+1:02d}"
        clen = 5 if c_i % 2 == 0 else 4
        sbanks = bank_codes[:]
        rng.shuffle(sbanks)
        members = [make_account(next_acc(), rand_person(), sbanks[j % len(sbanks)], "individual", 0 if j in (1, 2, 3) else 1, rng.randint(14, 120), rng.uniform(120000, 420000), 1, "multi_hop_chain", grp) for j in range(clen)]
        chain_groups.append(members)

    # 2F. Rapid forwarding bridges
    for pt_i in range(scale * 2):
        aid = make_account(next_acc(), rand_person(), bank_codes[(pt_i * 2 + 1) % len(bank_codes)], "individual", 0, rng.randint(12, 100), rng.uniform(60000, 220000), 1, "rapid_forwarding", f"PT-{pt_i+1:02d}")
        passthrough_ids.append(aid)

    # 2G. Structured split-amount accounts
    for st_i in range(scale):
        aid = make_account(next_acc(), rand_person(), bank_codes[(st_i + 4) % len(bank_codes)], "individual", 1, rng.randint(15, 95), rng.uniform(90000, 280000), 1, "structured_tx", f"STR-{st_i+1:02d}")
        structured_ids.append(aid)

    # 3. Remaining normal individual & salary accounts
    salary_ids: List[str] = []
    normal_ids: List[str] = []
    remaining = max(50, num_accounts - len(accounts))
    for i in range(remaining):
        aid = next_acc()
        bcode = bank_codes[i % len(bank_codes)]
        is_sal = i % 3 == 0
        make_account(aid, rand_person(), bcode, "salary" if is_sal else "individual", 1 if rng.random() > 0.03 else 0, rng.randint(180, 1800), rng.uniform(25000, 420000), 0, "normal", None)
        if is_sal:
            salary_ids.append(aid)
        normal_ids.append(aid)

    # Batch insert accounts & segregated ground-truth labels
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
        ground_truth,
    )

    # 4. Generate transactions (vectorized Python list -> single executemany)
    tx_rows: List[Tuple] = []
    max_seq = 100000
    existing = conn.execute("SELECT transaction_id FROM transactions WHERE transaction_id LIKE 'TXN-%'").fetchall()
    for r in existing:
        try:
            max_seq = max(max_seq, int(r["transaction_id"].split("-")[1]))
        except Exception:
            pass
    tx_seq = max_seq + 1

    def add_tx(s: str, d: str, amt: float, ts: datetime, ch: str, ttype: str, memo: str, lbl: str = "normal", status: str = "completed") -> None:
        nonlocal tx_seq
        if s == d:
            return
        tid = f"TXN-{tx_seq}"
        tx_seq += 1
        sb, db = acct_bank[s], acct_bank[d]
        ramt = round(max(50.0, amt), 2)
        tx_rows.append((
            tid, s, d, sb, db, f"{sb}::{s}", f"{db}::{d}",
            ramt, ramt, ramt, "INR", _iso(ts), status, ch, ttype, memo,
            "demo_generated", None, lbl,
        ))

    # Planted suspicious patterns
    for r_i, members in enumerate(ring_groups):
        for w in range(3):
            base = now - timedelta(days=1 + (r_i % 6) * 2 + w * 4, hours=rng.randint(1, 16))
            amt = rng.uniform(190000, 420000)
            for j in range(len(members)):
                add_tx(members[j], members[(j + 1) % len(members)], amt, base + timedelta(minutes=j * rng.randint(15, 35)), "IMPS", "circular", "Circular relay transfer", "circular_ring")
                amt *= rng.uniform(0.96, 0.992)

    for fg in fan_in_groups:
        for w in range(2):
            base = now - timedelta(days=2 + w * 6, hours=rng.randint(2, 14))
            tot = 0.0
            for idx, f in enumerate(fg["feeders"]):
                a = rng.uniform(43000, 49500)
                add_tx(f, fg["collector"], a, base + timedelta(minutes=idx * 12), "UPI", "collection", "Multiple-source credit", "fan_in_collector")
                tot += a
            out_ts = base + timedelta(minutes=len(fg["feeders"]) * 12 + 22)
            add_tx(fg["collector"], fg["exit"], tot * 0.96, out_ts, "RTGS", "layering", "Rapid consolidated payout", "fan_in_collector")
            add_tx(fg["exit"], rng.choice(normal_ids), tot * 0.85, out_ts + timedelta(minutes=24), "IMPS", "layering", "Onward exit transfer", "rapid_forwarding")

    for fo in fan_out_groups:
        base = now - timedelta(days=rng.randint(2, 14), hours=rng.randint(2, 12))
        for idx, m in enumerate(fo["mules"]):
            add_tx(fo["hub"], m, rng.uniform(55000, 95000), base + timedelta(minutes=idx * 10), "IMPS", "layering", "Rapid fan-out dispersion", "fan_out")

    for sg in scatter_gather_groups:
        base = now - timedelta(days=rng.randint(2, 15), hours=rng.randint(1, 12))
        amt_each = rng.uniform(75000, 125000)
        for idx, m in enumerate(sg["mids"]):
            add_tx(sg["src"], m, amt_each, base + timedelta(minutes=idx * 10), "IMPS", "layering", "Scatter leg", "scatter_gather")
            add_tx(m, sg["sink"], amt_each * 0.96, base + timedelta(minutes=idx * 10 + 25), "NEFT", "collection", "Gather leg", "gather_scatter")

    for c_i, chain in enumerate(chain_groups):
        for w in range(3):
            base = now - timedelta(days=1 + (c_i % 5) * 2 + w * 4, hours=rng.randint(1, 12))
            amt = rng.uniform(220000, 480000)
            for hop in range(len(chain) - 1):
                add_tx(chain[hop], chain[hop + 1], amt, base + timedelta(minutes=hop * rng.randint(12, 28)), "IMPS", "layering", f"Layered hop {hop+1}", "multi_hop_chain")
                amt *= rng.uniform(0.96, 0.988)

    for pt in passthrough_ids:
        for w in range(4):
            base = now - timedelta(days=rng.randint(0, 14), hours=rng.randint(1, 18))
            a = rng.uniform(110000, 290000)
            s = rng.choice(normal_ids)
            d = rng.choice(normal_ids)
            if s != d:
                add_tx(s, pt, a, base, "IMPS", "transfer", "Inbound rapid funds", "rapid_forwarding")
                add_tx(pt, d, a * 0.96, base + timedelta(minutes=rng.randint(10, 28)), "NEFT", "layering", "Immediate onward forward", "rapid_forwarding")

    for st in structured_ids:
        base = now - timedelta(days=rng.randint(1, 12), hours=rng.randint(2, 14))
        dst = rng.choice(normal_ids)
        for k in range(6):
            add_tx(st, dst, rng.uniform(47000, 49800), base + timedelta(minutes=k * 18), "UPI", "transfer", "Structured split transfer", "structured_tx")

    # Normal salary credits & recurring rent/utilities
    payroll = business_ids[0]
    util_mer = merchant_ids[min(2, len(merchant_ids) - 1)]
    for i, sal in enumerate(salary_ids):
        add_tx(payroll, sal, rng.uniform(42000, 145000), now - timedelta(days=rng.randint(1, 24), hours=9), "NEFT", "salary", "Monthly salary credit", "normal")
        if i % 2 == 0:
            add_tx(sal, util_mer, rng.uniform(1200, 6800), now - timedelta(days=rng.randint(1, 20), hours=14), "UPI", "merchant_payment", "Recurring utility bill", "normal")

    # Regular merchant collections (high volume, small tickets, diverse shoppers)
    remaining_budget = max(500, num_transactions - len(tx_rows))
    merchant_tx_target = int(remaining_budget * 0.36)
    for _ in range(merchant_tx_target):
        mer = rng.choice(merchant_ids)
        cust = rng.choice(normal_ids)
        amt = min(max(rng.lognormvariate(6.6, 0.65), 120.0), 18500.0)
        ts = start_window + timedelta(seconds=rng.randint(0, int((now - start_window).total_seconds() - 1800)))
        add_tx(cust, mer, amt, ts, rng.choice(RETAIL_CHANNELS), "merchant_payment", "Merchant checkout", "legitimate_merchant")

    # Spaced supplier settlements from merchants
    for mer in merchant_ids:
        biz = rng.choice(business_ids)
        for wk in range(3):
            add_tx(mer, biz, rng.uniform(18000, 48000), now - timedelta(days=3 + wk * 9, hours=10), "NEFT", "business_payout", "Supplier settlement", "legitimate_merchant")

    # Normal peer-to-peer & inter-bank background transfers to hit exact target
    attempts = 0
    while len(tx_rows) < num_transactions and attempts < num_transactions * 3:
        attempts += 1
        s = rng.choice(normal_ids)
        d = rng.choice(normal_ids)
        if s == d:
            continue
        amt = min(max(rng.lognormvariate(7.5, 0.9), 250.0), 85000.0)
        ts = start_window + timedelta(seconds=rng.randint(0, int((now - start_window).total_seconds() - 600)))
        st = "pending" if rng.random() < 0.015 else "completed"
        add_tx(s, d, amt, ts, rng.choice(RETAIL_CHANNELS), "transfer", rng.choice(NORMAL_MEMOS), "normal", status=st)

    tx_rows.sort(key=lambda r: r[11])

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

    return {
        "banks": len(FICTIONAL_BANKS),
        "accounts": len(accounts),
        "transactions": len(tx_rows),
        "merchants": len(merchant_ids),
        "businesses": len(business_ids),
        "salary_accounts": len(salary_ids),
        "suspicious_planted": sum(1 for g in ground_truth if g[1] == 1),
    }


def export_sample_csv(conn: sqlite3.Connection, filepath: str) -> None:
    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    df = pd.read_sql_query(
        """
        SELECT transaction_id, sender_account, receiver_account, sender_bank, receiver_bank,
               amount, timestamp, status, channel, memo
        FROM transactions
        ORDER BY timestamp DESC
        LIMIT 250
        """,
        conn,
    )
    df.to_csv(filepath, index=False)


if __name__ == "__main__":
    import json
    from .database import db_session, init_db
    from .detector import run_detection

    init_db()
    with db_session() as conn:
        stats = generate_synthetic_dataset(conn, num_accounts=2000, num_transactions=25000, seed=2026, preserve_imported=True)
        det = run_detection(conn, use_isolation_forest=True)
        print("Generated DEMO/SYNTHETIC:", json.dumps(stats, indent=2))
        print("Detection:", json.dumps(det, indent=2))
