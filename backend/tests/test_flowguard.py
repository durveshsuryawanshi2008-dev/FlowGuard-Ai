"""Comprehensive automated audit tests for FlowGuard AI backend & detection engine."""

import io
import os
import sys
import tempfile

# Ensure backend package imports cleanly
BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BACKEND_DIR)

# Use isolated temp SQLite DB for tests
_tmp_db = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
_tmp_db.close()
os.environ["FLOWGUARD_DB_PATH"] = _tmp_db.name

from fastapi.testclient import TestClient  # noqa: E402
from app.main import app  # noqa: E402
from app.database import clear_all_data, db_session, init_db  # noqa: E402
from app.detector import run_detection  # noqa: E402
from app.generator import generate_synthetic_dataset  # noqa: E402


def run_all_tests() -> None:
    print("=== FlowGuard AI End-to-End Backend & Detection Audit ===")
    with TestClient(app) as client:
        # 1. Health & startup seeding
        r = client.get("/api/health")
        assert r.status_code == 200, r.text
        health = r.json()
        print(f"[OK] GET /api/health -> counts={health['counts']}")
        assert health["counts"]["accounts"] >= 200
        assert health["counts"]["transactions"] >= 1000
        assert health["counts"]["banks"] >= 5

        # 2. Dashboard KPIs match raw DB
        r = client.get("/api/dashboard")
        assert r.status_code == 200, r.text
        dash = r.json()
        kpis = dash["kpis"]
        print(f"[OK] GET /api/dashboard -> accounts={kpis['total_accounts']}, txns={kpis['total_transactions']}, "
              f"suspicious={kpis['suspicious_accounts']}, clusters={kpis['suspicious_clusters']}, "
              f"merchants={kpis['merchants_flagged']}/{kpis['merchants_monitored']} flagged")
        assert kpis["total_accounts"] == health["counts"]["accounts"]
        assert kpis["total_transactions"] == health["counts"]["transactions"]
        assert kpis["merchants_flagged"] == 0, f"Merchant false positive detected! {kpis['merchants_flagged']}"

        # 3. Real metrics & ground-truth evaluation
        r = client.get("/api/metrics")
        assert r.status_code == 200, r.text
        m = r.json()
        assert m["has_ground_truth"] is True
        cm = m["confusion_matrix"]
        print(f"[OK] GET /api/metrics -> Precision={m['precision']*100:.1f}%, "
              f"Recall={m['recall']*100:.1f}%, F1={m['f1_score']*100:.1f}%, "
              f"TP={cm['true_positives']}, FP={cm['false_positives']}, "
              f"FN={cm['false_negatives']}, TN={cm['true_negatives']}")
        for p in m["pattern_recall"]:
            print(f"     - pattern={p['pattern_type']}: {p['detected']}/{p['total']} (avg_score={p['avg_score']})")

        # 4. Analytics & merchant verification
        r = client.get("/api/analytics")
        assert r.status_code == 200, r.text
        analytics = r.json()
        print(f"[OK] GET /api/analytics -> reasons={analytics['reason_breakdown'][:5]}")
        reason_names = {x["reason"] for x in analytics["reason_breakdown"]}
        assert "Circular Transaction Path" in reason_names, "Circular flows not detected!"
        assert "Rapid Fund Pass-Through" in reason_names, "Rapid pass-through not detected!"
        assert "Multi-Source Fan-In Consolidation" in reason_names, "Fan-in not detected!"

        # 5. Transactions filtering, sorting, pagination
        r = client.get("/api/transactions?page=1&page_size=15&sort_by=amount&sort_dir=desc")
        assert r.status_code == 200
        txs = r.json()
        assert len(txs["items"]) == 15
        amounts = [x["amount"] for x in txs["items"]]
        assert amounts == sorted(amounts, reverse=True), "Amount sorting failed!"

        r_cross = client.get("/api/transactions?cross_bank_only=true&status=flagged&page_size=25")
        assert r_cross.status_code == 200
        flagged_cross = r_cross.json()["items"]
        assert all(x["sender_bank"] != x["receiver_bank"] for x in flagged_cross)
        print(f"[OK] GET /api/transactions -> sorting + cross-bank flagged filter ({r_cross.json()['total']} hits)")

        # 6. Accounts & forensics detail
        r = client.get("/api/accounts?flagged_only=true")
        assert r.status_code == 200
        flagged_accts = r.json()["items"]
        assert len(flagged_accts) > 0
        top_id = flagged_accts[0]["account_id"]

        r_detail = client.get(f"/api/accounts/{top_id}")
        assert r_detail.status_code == 200
        detail = r_detail.json()
        assert len(detail["reason_codes"]) > 0
        assert len(detail["transactions"]) > 0
        print(f"[OK] GET /api/accounts/{top_id} -> score={detail['risk_score']}, reasons={[x['code'] for x in detail['reason_codes']]}")

        r_404 = client.get("/api/accounts/DOES-NOT-EXIST")
        assert r_404.status_code == 404

        # 7. Network graph (suspicious, cluster, all)
        r_net = client.get("/api/network?mode=suspicious")
        assert r_net.status_code == 200
        net = r_net.json()
        assert len(net["nodes"]) > 0 and len(net["edges"]) > 0
        assert len(net["clusters"]) > 0
        cid = net["clusters"][0]["cluster_id"]
        r_clu_net = client.get(f"/api/network?mode=cluster&cluster_id={cid}")
        assert r_clu_net.status_code == 200
        assert len(r_clu_net.json()["nodes"]) > 0
        print(f"[OK] GET /api/network -> suspicious=({len(net['nodes'])}n/{len(net['edges'])}e), cluster {cid}=({len(r_clu_net.json()['nodes'])}n)")

        # 8. Clusters & alerts + PATCH status
        r_al = client.get("/api/alerts")
        assert r_al.status_code == 200
        alerts = r_al.json()["items"]
        assert len(alerts) > 0
        aid = alerts[0]["alert_id"]
        r_patch = client.patch(f"/api/alerts/{aid}", json={"status": "reviewing"})
        assert r_patch.status_code == 200 and r_patch.json()["status"] == "reviewing"
        print(f"[OK] GET/PATCH /api/alerts -> {len(alerts)} alerts, updated {aid} to reviewing")

        # 9. Re-run detection (rule-only vs Isolation Forest)
        r_det_rules = client.post("/api/detect", json={"use_isolation_forest": False, "medium_threshold": 38, "high_threshold": 68})
        assert r_det_rules.status_code == 200
        res_rules = r_det_rules.json()
        print(f"[OK] POST /api/detect (rules only) -> F1={res_rules['evaluation']['f1_score']*100:.1f}%, flagged={res_rules['flagged_accounts']}")

        r_det_ml = client.post("/api/detect", json={"use_isolation_forest": True, "medium_threshold": 38, "high_threshold": 68})
        assert r_det_ml.status_code == 200
        res_ml = r_det_ml.json()
        print(f"[OK] POST /api/detect (rules + Isolation Forest) -> F1={res_ml['evaluation']['f1_score']*100:.1f}%, flagged={res_ml['flagged_accounts']}")

        # 10. Report summary, CSV, PDF exports
        r_rep = client.get("/api/reports/summary")
        assert r_rep.status_code == 200
        r_csv = client.get("/api/reports/export/csv")
        assert r_csv.status_code == 200 and "FLOWGUARD AI" in r_csv.text
        r_pdf = client.get("/api/reports/export/pdf")
        assert r_pdf.status_code == 200 and r_pdf.content.startswith(b"%PDF")
        print(f"[OK] Reports -> CSV ({len(r_csv.text)} chars), PDF ({len(r_pdf.content)} bytes)")

        # 11. Synthetic data generation with custom params
        r_gen = client.post("/api/generate-data", json={"num_accounts": 260, "num_transactions": 1600, "seed": 42, "auto_detect": True})
        assert r_gen.status_code == 200
        gen = r_gen.json()
        print(f"[OK] POST /api/generate-data -> {gen['dataset']['accounts']} accts, {gen['dataset']['transactions']} txns, "
              f"F1={gen['detection']['evaluation']['f1_score']*100:.1f}%, FP={gen['detection']['evaluation']['false_positives']}")

        # 12. CSV Upload validation (bad CSV rejected, valid CSV accepted)
        bad_csv = b"wrong_col,foo\n1,2\n"
        r_bad = client.post("/api/upload", files={"file": ("bad.csv", bad_csv, "text/csv")})
        assert r_bad.status_code == 400
        good_csv = (
            "transaction_id,sender_account,receiver_account,sender_bank,receiver_bank,amount,timestamp,status,channel,memo\n"
            "TXN-UP-1,UP-A,UP-B,AURB,MRCB,4200.50,2026-12-10T10:00:00,completed,WIRE,Test hop 1\n"
            "TXN-UP-2,UP-B,UP-C,MRCB,CRSB,4100.00,2026-12-10T10:25:00,completed,INSTANT,Test hop 2\n"
            "TXN-UP-3,UP-C,UP-A,CRSB,AURB,4020.00,2026-12-10T10:50:00,completed,WIRE,Test cycle\n"
        ).encode("utf-8")
        r_up = client.post("/api/upload?mode=append&auto_detect=true", files={"file": ("good.csv", good_csv, "text/csv")})
        assert r_up.status_code == 200 and r_up.json()["rows_inserted"] == 3
        # Verify uploaded cycle was detected!
        r_upa = client.get("/api/accounts/UP-A")
        assert r_upa.status_code == 200
        up_codes = [c["code"] for c in r_upa.json()["reason_codes"]]
        print(f"[OK] POST /api/upload -> inserted 3 txns, UP-A codes={up_codes}")
        assert "CIRCULAR_FLOW" in up_codes, f"Uploaded circular flow not caught! codes={up_codes}"

        # 13. Clear demo data & verify empty resilience
        r_clr = client.post("/api/data/clear")
        assert r_clr.status_code == 200
        assert client.get("/api/dashboard").json()["kpis"]["total_transactions"] == 0
        assert client.get("/api/network?mode=suspicious").json()["nodes"] == []
        assert client.get("/api/reports/export/pdf").content.startswith(b"%PDF")
        r_empty_det = client.post("/api/detect")
        assert r_empty_det.status_code == 200 and r_empty_det.json()["flagged_accounts"] == 0
        print("[OK] Clear data & empty-state resilience passed")

        # 14. Reload canonical sample dataset
        r_rel = client.post("/api/data/reload-sample")
        assert r_rel.status_code == 200
        assert r_rel.json()["dataset"]["accounts"] == 220
        print("[OK] POST /api/data/reload-sample passed")

    # Clean up temp DB
    for suffix in ("", "-wal", "-shm"):
        p = _tmp_db.name + suffix
        if os.path.exists(p):
            os.remove(p)

    print("=== ALL 14 END-TO-END AUDIT CHECKS PASSED! ===")


if __name__ == "__main__":
    run_all_tests()
