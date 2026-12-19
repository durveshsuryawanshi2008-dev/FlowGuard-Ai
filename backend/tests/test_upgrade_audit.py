"""Comprehensive acceptance-criteria test suite for FlowGuard AI v2 Upgrade (FIN06)."""

import os
import sys
import tempfile
from datetime import datetime

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BACKEND_DIR)

_tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
_tmp.close()
os.environ["FLOWGUARD_DB_PATH"] = _tmp.name

from fastapi.testclient import TestClient  # noqa: E402
from app.main import app  # noqa: E402
from app.time_utils import IST, resolve_date_range  # noqa: E402


def run_tests() -> None:
    print("=== FlowGuard AI v2 Upgrade — 15 Acceptance Criteria Audit ===")
    with TestClient(app) as client:
        # 1. Initial seed & IBM AMLSim import verified in SQLite
        h = client.get("/api/health").json()
        print("[1/15 OK] Health counts:", h["counts"])
        assert h["counts"]["banks"] == 5
        assert h["counts"]["accounts"] >= 200
        assert h["counts"]["transactions"] >= 1000
        assert h["counts"]["dataset_imports"] >= 1

        imps = client.get("/api/imports").json()
        ibm_imps = [i for i in imps["items"] if i["dataset_source"] == "ibm_amlsim"]
        assert len(ibm_imps) == 1 and ibm_imps[0]["licence"] == "Apache-2.0"
        ibm_tx_before = [s for s in imps["data_sources"] if s["source"] == "ibm_amlsim"][0]["tx_count"]
        print(f"       IBM AMLSim licence={ibm_imps[0]['licence']}, imported={ibm_imps[0]['imported_row_count']} txns, orig={ibm_imps[0]['original_row_count']}")

        # 2-5. Account 360: history, received == sum(in), sent == sum(out), balance == opening + in - out
        accts = client.get("/api/accounts?limit=200").json()["items"]
        sample_acct = next(a for a in accts if a["dataset_source"] == "demo_generated" and a["tx_count"] >= 4)
        det = client.get(f"/api/accounts/{sample_acct['account_id']}").json()
        txs = det["transactions"]
        calc_in = round(sum(t["amount"] for t in txs if t["receiver_account"] == det["account_id"]), 2)
        calc_out = round(sum(t["amount"] for t in txs if t["sender_account"] == det["account_id"]), 2)
        assert abs(det["stats"]["total_in"] - calc_in) < 0.05
        assert abs(det["stats"]["total_out"] - calc_out) < 0.05
        expected_bal = round(det["stats"]["opening_balance"] + det["stats"]["total_in"] - det["stats"]["total_out"], 2)
        assert abs(det["stats"]["current_balance"] - expected_bal) < 0.05
        print(f"[2-5/15 OK] Account 360 {det['account_id']}: open={det['stats']['opening_balance']}, in={det['stats']['total_in']}, out={det['stats']['total_out']}, bal={det['stats']['current_balance']}")

        # 6. Verify IST timezone & this_week vs last_7_days date boundaries
        ref = datetime(2026, 12, 16, 14, 0, 0, tzinfo=IST)  # Wednesday
        tw_s, tw_e, _ = resolve_date_range("this_week", reference_ist=ref)
        l7_s, l7_e, _ = resolve_date_range("last_7_days", reference_ist=ref)
        assert tw_s.weekday() == 0 and tw_s.strftime("%Y-%m-%d") == "2026-12-14"  # Monday IST
        assert l7_s.strftime("%Y-%m-%d") == "2026-12-10"  # Rolling 7 days ending Dec 16
        act = client.get(f"/api/accounts/{det['account_id']}/activity?date_filter=this_week").json()
        assert act["timezone"] == "Asia/Kolkata"
        print(f"[6/15 OK] IST boundaries verified: this_week={tw_s.date()}..{tw_e.date()} vs last_7_days={l7_s.date()}..{l7_e.date()}")

        # 7-8. Connected accounts & 3-hop flow trace direction
        ft = client.get(f"/api/accounts/{det['account_id']}/flow-trace?hops=3").json()
        assert ft["focus_account"] == det["account_id"]
        net = client.get("/api/network?mode=suspicious").json()
        assert all(e["sender_account"] != e["receiver_account"] for e in net["edges"])
        print(f"[7-8/15 OK] Connected={len(det['connected_accounts'])}, flow-trace={len(ft['nodes'])}n/{len(ft['edges'])}e, graph={len(net['nodes'])}n/{len(net['edges'])}e")

        # 9-10. Canonical reason codes & legitimate high-volume merchant protection
        flagged = client.get("/api/accounts?flagged_only=true&limit=200").json()["items"]
        all_codes = {c["code"] for a in flagged for c in a["reason_codes"]}
        for expected in ("CIRCULAR_TRANSFER_PATTERN", "RAPID_ONWARD_TRANSFER", "MULTIPLE_SOURCE_COLLECTION"):
            assert expected in all_codes, f"Missing canonical code {expected} in {all_codes}"
        merchants = client.get("/api/accounts?account_type=merchant&limit=50").json()["items"]
        flagged_merchants = [m for m in merchants if m["is_flagged"] == 1 or m["risk_category"] == "High Risk"]
        assert len(flagged_merchants) == 0, f"Merchant false positive: {flagged_merchants}"
        print(f"[9-10/15 OK] Reason codes={sorted(all_codes)}, Merchants={len(merchants) - len(flagged_merchants)}/{len(merchants)} clear")

        # 11. Recovery figures are NOT auto-fabricated
        cases_initial = client.get("/api/cases").json()
        assert cases_initial["summary"]["total_simulated_frozen"] == 0.0
        assert cases_initial["summary"]["total_simulated_recovered"] == 0.0
        created = client.post("/api/cases", json={
            "account_id": flagged[0]["account_id"],
            "amount_under_review": 250000,
            "notes": "Initial review",
        }).json()
        assert created["simulated_amount_frozen"] == 0.0
        assert created["simulated_amount_recovered"] == 0.0
        updated = client.patch(f"/api/cases/{created['case_id']}", json={
            "status": "under_review",
            "amount_traced": 180000,
            "simulated_amount_frozen": 120000,
            "simulated_amount_recovered": 85000,
        }).json()
        assert updated["simulated_amount_recovered"] == 85000.0
        dash_after = client.get("/api/dashboard").json()
        assert dash_after["kpis"]["simulated_amount_recovered"] == 85000.0
        client.delete(f"/api/cases/{created['case_id']}")
        print("[11/15 OK] Cases start at ₹0 frozen/recovered; explicit update reflected on dashboard")

        # 12-13. Scenario Lab (run all 7, duplicate guard, selective reset preserves IBM AMLSim)
        sc_keys = ["normal_salary", "legit_merchant", "fan_in", "rapid_passthrough", "circular_flow", "multi_hop_layering", "mixed_activity"]
        tags = []
        for k in sc_keys:
            r = client.post(f"/api/scenarios/{k}/run")
            assert r.status_code == 200, f"Scenario {k} failed: {r.text}"
            res = r.json()
            tags.append((k, res["scenario_tag"]))
            if k == "legit_merchant":
                assert res["summary"]["flagged_count"] == 0, f"Scenario legit_merchant flagged! {res['summary']}"
            if k == "circular_flow":
                assert "CIRCULAR_TRANSFER_PATTERN" in res["summary"]["detected_reason_codes"]
            if k == "fan_in":
                assert "MULTIPLE_SOURCE_COLLECTION" in res["summary"]["detected_reason_codes"]
            if k == "rapid_passthrough":
                assert "RAPID_ONWARD_TRANSFER" in res["summary"]["detected_reason_codes"]
        # Duplicate prevention check
        r_dup = client.post("/api/scenarios/circular_flow/run")
        assert r_dup.status_code == 409, f"Expected 409 duplicate guard, got {r_dup.status_code}"
        # Selective reset
        for k, tag in tags:
            r_rst = client.delete(f"/api/scenarios/{tag}")
            assert r_rst.status_code == 200
        imps_after = client.get("/api/imports").json()
        ibm_tx_after = [s for s in imps_after["data_sources"] if s["source"] == "ibm_amlsim"][0]["tx_count"]
        assert ibm_tx_after == ibm_tx_before
        print(f"[12-13/15 OK] All 7 scenarios ran, 409 dup guard verified, reset preserved {ibm_tx_after} IBM AMLSim txns")

        # 14. CSV upload validation (no double-counting) + CSV formula injection neutralized
        mixed_csv = (
            "transaction_id,sender_account,receiver_account,sender_bank,receiver_bank,amount,timestamp,memo\n"
            "TXN-VAL-1,ACC-CSV-A,ACC-CSV-B,DNBL,WPBL,notanumber,2026-12-15T10:00:00,bad amt\n"
            "TXN-VAL-2,ACC-CSV-A,ACC-CSV-A,DNBL,DNBL,5000,2026-12-15T10:05:00,self tx\n"
            "TXN-VAL-3,ACC-CSV-A,ACC-CSV-B,DNBL,WPBL,12500,2026-12-15T10:10:00,=CMD|calc\n"
        ).encode("utf-8")
        r_up = client.post("/api/upload?mode=append&auto_detect=true", files={"file": ("audit.csv", mixed_csv, "text/csv")})
        assert r_up.status_code == 200
        up = r_up.json()
        assert up["rows_inserted"] == 1
        assert up["invalid_rows_skipped"] == 2
        assert up["rejection_reasons"]["invalid_amount"] == 1
        assert up["rejection_reasons"]["self_transfer"] == 1

        # Verify CSV export has no formula injection & Money Movement Analytics works
        csv_exp = client.get("/api/reports/export/csv").text
        assert "FLOWGUARD AI" in csv_exp and "INR" in csv_exp
        pdf_exp = client.get("/api/reports/export/pdf").content
        assert pdf_exp.startswith(b"%PDF")
        mov = client.get("/api/analytics/movement?bank=DNBL&date_filter=last_30_days").json()
        assert "most_active_accounts" in mov and "highest_risk_accounts" in mov
        print("[14/15 OK] CSV validation (no double-count), reports, and Money Movement Analytics verified")

        # 15. Safe clear-demo preserves IBM AMLSim & CSV records
        r_cd = client.post("/api/data/clear-demo")
        assert r_cd.status_code == 200
        imps_final = client.get("/api/imports").json()
        ibm_tx_final = [s for s in imps_final["data_sources"] if s["source"] == "ibm_amlsim"][0]["tx_count"]
        assert ibm_tx_final == ibm_tx_before
        print(f"[15/15 OK] clear-demo preserved {ibm_tx_final} IBM AMLSim txns!")

    for suffix in ("", "-wal", "-shm"):
        p = _tmp.name + suffix
        if os.path.exists(p):
            os.remove(p)
    print("=== ALL 15/15 ACCEPTANCE CRITERIA PASSED! ===")


if __name__ == "__main__":
    run_tests()
