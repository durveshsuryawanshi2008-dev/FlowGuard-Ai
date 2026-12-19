"""FlowGuard AI v5.0 end-to-end verification suite.

Verifies all 10 v5.0 features against the live Vite-proxied API (http://127.0.0.1:5173/api)
without deleting or permanently mutating existing user records.
"""

import json
import sqlite3
import urllib.request

BASE = "http://127.0.0.1:5173/api"
LIVE_DB = "/Users/admin/Project/FlowGuard-AI/backend/data/flowguard.db"


def get_json(path: str):
    with urllib.request.urlopen(BASE + path) as r:
        assert r.status == 200, (path, r.status)
        return json.loads(r.read().decode())


def post_json(path: str, body: dict):
    req = urllib.request.Request(
        BASE + path,
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req) as r:
        assert r.status == 200, (path, r.status)
        return json.loads(r.read().decode())


def patch_json(path: str, body: dict):
    req = urllib.request.Request(
        BASE + path,
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json"},
        method="PATCH",
    )
    with urllib.request.urlopen(req) as r:
        assert r.status == 200, (path, r.status)
        return json.loads(r.read().decode())


def delete_url(path: str):
    req = urllib.request.Request(BASE + path, method="DELETE")
    with urllib.request.urlopen(req) as r:
        assert r.status == 200, (path, r.status)
        return json.loads(r.read().decode())


def get_bytes(path: str) -> bytes:
    with urllib.request.urlopen(BASE + path) as r:
        assert r.status == 200, (path, r.status)
        return r.read()


def main():
    print("=== FlowGuard AI v5.0 — Live Verification Suite ===")

    h = get_json("/health")
    assert h["version"] == "5.0.0", h["version"]
    assert h["counts"]["accounts"] == 1113 and h["counts"]["transactions"] == 22075
    print(f"[OK] Health v{h['version']}: {h['counts']['accounts']} accts, {h['counts']['transactions']} txns")

    # Feature 1: Account 360 Insights
    ins = get_json("/accounts/ACC-10275/insights")
    assert ins["connected_banks_count"] >= 2 and len(ins["insights"]) >= 1
    assert ins["first_transaction_ist"] and ins["last_transaction_ist"]
    print(f"[1 OK] Account 360 Insights: {ins['unique_counterparties']} peers, {ins['connected_banks_count']} banks, confidence={ins['risk_confidence']}")

    # Feature 2: Network Playback (with hop_distance, IST timestamp, date filter, pooled label)
    pb = get_json("/network/playback?date_filter=all&limit=40")
    assert len(pb["steps"]) > 0
    s0 = pb["steps"][0]
    assert "timestamp_ist" in s0 and "hop_distance" in s0 and "attribution_type" in s0
    print(f"[2 OK] Network Playback: {pb['scope']} ({len(pb['steps'])} steps, seed={pb['seed_account']})")

    # Feature 4: Risk Threshold Simulator (read-only)
    sim_bal = get_json("/simulator/threshold?threshold=38&dataset_scope=demo_generated&score_mode=risk_score")
    sim_con = get_json("/simulator/threshold?threshold=68&dataset_scope=demo_generated&score_mode=risk_score")
    sim_rec = get_json("/simulator/threshold?threshold=22&dataset_scope=demo_generated&score_mode=risk_score")
    assert sim_bal["evaluation_unit"] == "accounts" and sim_bal["test_set_size"] == 1000
    assert sim_con["metrics"]["total_alerts"] <= sim_bal["metrics"]["total_alerts"] <= sim_rec["metrics"]["total_alerts"]
    print(
        f"[4 OK] Threshold Simulator: Cons={sim_con['metrics']['total_alerts']} | Bal={sim_bal['metrics']['total_alerts']} | HighRec={sim_rec['metrics']['total_alerts']} alerts"
    )

    # Feature 5: Cross-Bank Money Corridors (all 10 banks)
    cor = get_json("/analytics/corridors?date_filter=all&bank=DNBL")
    assert cor["banks_count"] == 10 and cor["total_corridors"] >= 50 and cor["selected_bank_detail"] is not None
    print(f"[5 OK] Cross-Bank Corridors: {cor['banks_count']} banks, {cor['total_corridors']} directed corridors")

    # Feature 6: Intelligent Alert Priority Queue
    q = get_json("/alerts/queue?sort_by=evidence_strength&sort_dir=desc")
    assert q["total"] >= 40 and sum(q["priority_counts"].values()) == q["total"]
    assert "recommended_next_step" in q["items"][0] and "banks_involved" in q["items"][0]
    print(f"[6 OK] Alert Priority Queue: {q['total']} alerts, priorities={q['priority_counts']}")

    # Feature 7: Model Drift & Data Quality Monitoring
    dr = get_json("/monitoring/drift")
    assert dr["available"] is True and dr["data_quality"]["score"] > 95.0 and len(dr["feature_drift"]) == 6
    print(f"[7 OK] Drift & Quality: quality={dr['data_quality']['score']}%, status={dr['overall_drift_status']}, recent_labels_verified={dr['recent_labels_verified']}")

    # Feature 3 & 8: Case Report PDF/CSV + Append-Only Audit Trail (temp case cleaned up after)
    case = post_json("/cases", {
        "account_id": "ACC-10275",
        "assigned_investigator": "Demo Analyst",
        "amount_under_review": 250000,
        "notes": "Initial v5.0 review note.",
    })
    cid = case["case_id"]
    try:
        patch_json(f"/cases/{cid}", {"status": "escalated", "simulated_amount_frozen": 50000})
        pdf_bytes = get_bytes(f"/cases/{cid}/report/pdf")
        csv_bytes = get_bytes(f"/cases/{cid}/evidence/csv")
        assert pdf_bytes.startswith(b"%PDF-") and len(pdf_bytes) > 2500
        assert b"CASE EVIDENCE TRANSACTIONS" in csv_bytes

        det = get_json(f"/cases/{cid}")
        actions = [a["action"] for a in det["activity_log"]]
        assert "case_created" in actions and "case_escalated" in actions and "simulated_outcome_recorded" in actions and "report_generated" in actions
        has_diff = any(a.get("previous_value") or a.get("new_value") for a in det["activity_log"])
        assert has_diff, "Audit log missing before/after values!"
        print(f"[3 & 8 OK] Case PDF ({len(pdf_bytes)}B) + CSV ({len(csv_bytes)}B) + Audit Trail actions={sorted(set(actions))}")
    finally:
        delete_url(f"/cases/{cid}")

    # Feature 9: Normal vs Suspicious Behaviour Comparison
    cmp = get_json("/comparison/behaviour")
    assert len(cmp["legitimate_examples"]) == 6 and len(cmp["suspicious_examples"]) == 7
    assert all(not x["is_flagged"] for x in cmp["legitimate_examples"])
    print(f"[9 OK] Behaviour Comparison: {len(cmp['legitimate_examples'])} legitimate (all clear) vs {len(cmp['suspicious_examples'])} suspicious")

    # Feature 10: 9-Step Guided Hackathon Demo Mode (read-only)
    gd = get_json("/demo/guided")
    assert len(gd["steps"]) == 9 and gd["environment_stats"]["banks_count"] == 10 and gd["environment_stats"]["transactions_count"] == 22075
    assert gd["merchant_counter_example"]["is_flagged"] is False
    print(f"[10 OK] Guided Demo: {len(gd['steps'])} steps, env={gd['environment_stats']}, merchant={gd['merchant_counter_example']['account_id']} clear")

    # Verify DB untouched and zero FK violations
    conn = sqlite3.connect(LIVE_DB)
    assert conn.execute("PRAGMA foreign_key_check").fetchall() == []
    assert conn.execute("SELECT COUNT(*) FROM investigation_cases").fetchone()[0] == 0
    assert conn.execute("SELECT COUNT(*) FROM accounts").fetchone()[0] == 1113
    assert conn.execute("SELECT COUNT(*) FROM transactions").fetchone()[0] == 22075
    print("[DB OK] Zero FK errors, zero leftover cases, 1113 accts & 22075 txns intact!")
    print("=== ALL v5.0 VERIFICATION CHECKS PASSED! ===")


if __name__ == "__main__":
    main()
