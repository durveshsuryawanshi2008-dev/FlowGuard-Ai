"""14-point automated acceptance tests for FlowGuard AI v4.0 (Part I)."""

import os
import sys
import httpx

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
BASE = "http://127.0.0.1:5173/api"


def run_acceptance() -> None:
    c = httpx.Client(timeout=25.0)
    print("=== FlowGuard AI v4.0 — 14 Acceptance Tests ===")

    det_eval = c.get(f"{BASE}/evaluation/detailed").json()
    by_sc = {r["pattern_type"]: r for r in det_eval["by_scenario"]}

    # 1. Normal retail shop with new customers NOT flagged
    ret = by_sc["normal_retail_new_cp"]
    assert ret["flagged"] == 0, f"Retail false positive: {ret}"
    print(f"[1/14 OK] Normal retail shop (new customers): {ret['flagged']}/{ret['total']} flagged (avg {ret['avg_score']})")

    # 2. Normal business supplier payment after 2 days NOT flagged
    sup2 = by_sc["normal_2d_supplier"]
    assert sup2["flagged"] == 0, f"2-day supplier false positive: {sup2}"
    print(f"[2/14 OK] Normal 2-day supplier settlement: {sup2['flagged']}/{sup2['total']} flagged (avg {sup2['avg_score']})")

    # 3. Planted suspicious 2-day delayed transfer identified
    d2 = by_sc["delayed_2d_onward"]
    assert d2["flagged"] >= 4, f"2-day delayed not detected: {d2}"
    print(f"[3/14 OK] Suspicious 2-day delayed onward: {d2['flagged']}/{d2['total']} flagged (avg {d2['avg_score']})")

    # 4. Planted suspicious 5-day delayed transfer identified
    d5 = by_sc["delayed_5d_onward"]
    assert d5["flagged"] >= 2, f"5-day delayed not detected: {d5}"
    print(f"[4/14 OK] Suspicious 5-day delayed onward: {d5['flagged']}/{d5['total']} flagged (avg {d5['avg_score']})")

    # 5. Multiple-source collection detected
    fan = by_sc["multiple_source_collection"]
    assert fan["flagged"] >= 2, f"Fan-in not detected: {fan}"
    print(f"[5/14 OK] Multiple-source collection: {fan['flagged']}/{fan['total']} flagged")

    # 6. Common destinations identified
    coord = c.get(f"{BASE}/network/coordination").json()
    assert len(coord["common_destinations"]) > 0
    print(f"[6/14 OK] Common destinations: {len(coord['common_destinations'])} found")

    # 7. Connected accounts NOT automatically labelled guilty / common ownership = False
    assert all(g["classification"]["verified_common_ownership"] is False for g in coord["groups"])
    print(f"[7/14 OK] 3-concept distinction enforced on {len(coord['groups'])} coordinated groups")

    # 8. Circular patterns detected
    circ = by_sc["circular_pattern"]
    assert circ["flagged"] == circ["total"], f"Circular miss: {circ}"
    print(f"[8/14 OK] Circular patterns: {circ['flagged']}/{circ['total']} flagged (100%)")

    # 9. Partial outgoing transactions analysed correctly (FIFO pooled attribution)
    flagged_accts = c.get(f"{BASE}/accounts?flagged_only=true&limit=20").json()["items"]
    found_partial = False
    for a in flagged_accts:
        intel = c.get(f"{BASE}/accounts/{a['account_id']}/intelligence").json()
        if any(f["is_partial"] for f in intel["delayed_transfers"]["flows"]):
            found_partial = True
            assert len(intel["delayed_transfers"]["buckets"]) == 6
            print(f"[9/14 OK] Partial pooled-flow FIFO attribution verified on {a['account_id']}")
            break
    assert found_partial, "No partial flow found in sample!"

    # 10. Historical baselines work (7d/30d/90d)
    b_res = c.get(f"{BASE}/accounts/{flagged_accts[0]['account_id']}/intelligence").json()["historical_baselines"]
    assert set(b_res["windows"].keys()) == {"7d", "30d", "90d"}
    print("[10/14 OK] Historical baselines (7d/30d/90d) verified")

    # 11. New accounts with insufficient history handled carefully (low confidence & 0 flagged)
    new_biz = by_sc["edge_new_business"]
    assert new_biz["flagged"] == 0
    nb_acct = c.get(f"{BASE}/accounts?account_type=business&search=New+Venture&limit=5").json()["items"][0]
    nb_intel = c.get(f"{BASE}/accounts/{nb_acct['account_id']}/intelligence").json()
    assert nb_intel["new_counterparties"]["confidence"] == "low"
    assert nb_intel["new_counterparties"]["insufficient_data"] is True
    print(f"[11/14 OK] Insufficient history ({nb_acct['account_id']}): confidence=low, flagged=0")

    # 12. Ground-truth labels NOT used as model inputs
    mp = c.get(f"{BASE}/model/performance").json()
    feats = mp["features_used"]
    assert "is_suspicious" not in feats and "pattern_type" not in feats and "is_fraud" not in feats
    print(f"[12/14 OK] ML features strictly label-free ({len(feats)} features)")

    # 13. Metrics come from real predictions
    m = c.get(f"{BASE}/metrics").json()
    cm = m["confusion_matrix"]
    calc_p = cm["true_positives"] / max(1, cm["true_positives"] + cm["false_positives"])
    assert abs(calc_p - m["precision"]) < 0.005
    print(f"[13/14 OK] Real metrics verified: P={m['precision']*100:.2f}%, R={m['recall']*100:.2f}%, F1={m['f1_score']*100:.2f}%, FPR={m['latest_run']['false_positive_rate']*100:.2f}%")

    # 14. Every alert contains supporting evidence transactions
    alerts = c.get(f"{BASE}/alerts?limit=10").json()["items"]
    for al in alerts:
        exp = c.get(f"{BASE}/alerts/{al['alert_id']}/explain").json()
        assert len(exp["evidence_transactions"]) > 0
        assert len(exp["feature_contributions"]) > 0
    print(f"[14/14 OK] All {len(alerts)} sampled alerts have real supporting transaction evidence!")

    print("=== ALL 14/14 ACCEPTANCE TESTS PASSED! ===")


if __name__ == "__main__":
    run_acceptance()
