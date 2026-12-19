"""FlowGuard AI v4.1 unit & non-destructive regression tests.

Runs strictly against a TEMPORARY COPY of backend/data/flowguard.db so live
database records are NEVER modified or deleted.
"""

import json
import os
import shutil
import sqlite3
import sys
import tempfile
import unittest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
BACKEND_DIR = os.path.join(REPO_ROOT, "backend")
LIVE_DB = os.path.join(BACKEND_DIR, "data", "flowguard.db")
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)


class TestFlowGuardV41(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._tmpdir = tempfile.mkdtemp(prefix="fg_v41_test_")
        cls._tmp_db = os.path.join(cls._tmpdir, "flowguard_test.db")
        shutil.copy2(LIVE_DB, cls._tmp_db)
        os.environ["FLOWGUARD_DB_PATH"] = cls._tmp_db

        # Re-bind database module path safely
        from app import database, detector, ml_pipeline, reports, risk_config

        database.DB_PATH = cls._tmp_db
        cls.database = database
        cls.detector = detector
        cls.ml_pipeline = ml_pipeline
        cls.reports = reports
        cls.risk_config = risk_config

        database.init_db()
        with database.db_session() as conn:
            cls.det_res = detector.run_detection(conn, use_isolation_forest=True)
            cls.ml_res = ml_pipeline.train_and_evaluate_model(conn, dataset_source="demo_generated")

    @classmethod
    def tearDownClass(cls) -> None:
        shutil.rmtree(cls._tmpdir, ignore_errors=True)

    def test_version_alignment(self) -> None:
        self.assertEqual(self.detector.ENGINE_VERSION, self.risk_config.ENGINE_VERSION)
        self.assertEqual(self.det_res["engine_version"], self.risk_config.ENGINE_VERSION)

    def test_evaluation_unit_and_breakdown(self) -> None:
        ev = self.det_res["evaluation"]
        self.assertEqual(self.det_res["evaluation_unit"], "accounts")
        self.assertEqual(ev["evaluation_unit"], "accounts")
        total_cm = ev["true_positives"] + ev["false_positives"] + ev["true_negatives"] + ev["false_negatives"]
        self.assertEqual(total_cm, ev["test_set_size"])
        self.assertEqual(ev["test_set_size"], self.det_res["accounts_analyzed"])
        self.assertEqual(ev["positive_count"], ev["true_positives"] + ev["false_negatives"])
        self.assertEqual(ev["negative_count"], ev["true_negatives"] + ev["false_positives"])
        self.assertIn("combined", ev["breakdown"])
        self.assertIn("demo_generated", ev["breakdown"])
        self.assertIn("ibm_amlsim", ev["breakdown"])

    def test_tough_normal_protection_and_recall(self) -> None:
        with self.database.db_session() as conn:
            rows = conn.execute(
                """
                SELECT g.pattern_type, g.is_suspicious, COUNT(*) AS tot,
                       SUM(CASE WHEN a.is_flagged = 1 THEN 1 ELSE 0 END) AS flg
                FROM ground_truth_labels g
                JOIN accounts a ON a.account_id = g.account_id
                GROUP BY g.pattern_type, g.is_suspicious
                """
            ).fetchall()
        by_pat = {r["pattern_type"]: (int(r["flg"]), int(r["tot"])) for r in rows}

        # Zero false positives on all normal and tough normal edge cases
        for normal_pat in (
            "normal",
            "normal_salary",
            "normal_retail_new_cp",
            "normal_2d_supplier",
            "normal_wholesale_suppliers",
            "edge_new_business",
            "normal_aggregator",
            "ibm_amlsim_normal",
        ):
            flg, tot = by_pat[normal_pat]
            self.assertEqual(flg, 0, f"Unexpected false positive in {normal_pat}: {flg}/{tot}")

        # Strong detection on suspicious topologies without lowering thresholds
        self.assertEqual(by_pat["circular_pattern"], (13, 13))
        self.assertEqual(by_pat["common_destination"], (14, 14))
        self.assertGreaterEqual(by_pat["partial_distribution"][0], 2)
        self.assertGreaterEqual(by_pat["multiple_source_collection"][0], 9)
        self.assertGreaterEqual(by_pat["multi_hop_chain"][0], 9)
        self.assertGreaterEqual(by_pat["delayed_2d_onward"][0], 8)
        self.assertGreaterEqual(by_pat["delayed_5d_onward"][0], 3)

    def test_alerts_store_real_evidence_tx_ids(self) -> None:
        with self.database.db_session() as conn:
            rows = conn.execute("SELECT alert_id, evidence_tx_ids, engine_version FROM alerts LIMIT 10").fetchall()
            self.assertGreater(len(rows), 0)
            for r in rows:
                self.assertEqual(r["engine_version"], self.risk_config.ENGINE_VERSION)
                ev_ids = json.loads(r["evidence_tx_ids"] or "[]")
                self.assertGreater(len(ev_ids), 0)
                exists = conn.execute(
                    "SELECT 1 FROM transactions WHERE transaction_id = ?", (ev_ids[0],)
                ).fetchone()
                self.assertIsNotNone(exists)

    def test_ml_pipeline_no_label_leakage_and_val_tuning(self) -> None:
        banned = {"is_suspicious", "pattern_type", "pattern_group", "source_label", "avg_tx_amount", "total_in", "total_out"}
        self.assertTrue(banned.isdisjoint(set(self.ml_pipeline.ML_FEATURES)))
        self.assertEqual(self.ml_res["evaluation_unit"], "accounts")
        self.assertIn("val_threshold", self.ml_res)
        self.assertEqual(self.ml_res["rule_threshold"], self.det_res["medium_threshold"])
        self.assertGreater(self.ml_res["val_count"], 0)
        self.assertEqual(
            self.ml_res["comparison"]["rule_based"]["test_set_size"],
            self.ml_res["test_count"],
        )

    def test_csv_and_case_pdf_reports(self) -> None:
        with self.database.db_session() as conn:
            csv_text = self.reports.build_csv_report(conn)
            self.assertIn("Evaluation Unit,accounts", csv_text)
            self.assertIn(self.risk_config.ENGINE_VERSION, csv_text)

            agg_pdf = self.reports.build_pdf_report(conn)
            self.assertTrue(agg_pdf.startswith(b"%PDF-"))
            self.assertGreater(len(agg_pdf), 1500)

            # Create a temporary test case inside the temp DB only
            acct_id = conn.execute("SELECT account_id FROM alerts LIMIT 1").fetchone()[0]
            conn.execute(
                """
                INSERT INTO investigation_cases (
                    case_id, account_id, related_transactions, assigned_investigator,
                    notes, status, amount_under_review, amount_traced,
                    simulated_amount_frozen, simulated_amount_recovered, created_at, updated_at
                ) VALUES ('CASE-TEST01', ?, '[]', 'QA Tester', 'Unit test note', 'under_review', 120000, 95000, 0, 0, '2026-12-20T00:00:00Z', '2026-12-20T00:00:00Z')
                """,
                (acct_id,),
            )
            case_pdf = self.reports.build_case_pdf_report(conn, "CASE-TEST01")
            self.assertTrue(case_pdf.startswith(b"%PDF-"))
            self.assertGreater(len(case_pdf), 2000)

    def test_db_integrity(self) -> None:
        with self.database.db_session() as conn:
            self.assertEqual(conn.execute("PRAGMA foreign_key_check").fetchall(), [])
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM accounts WHERE account_key IS NULL OR account_key=''").fetchone()[0], 0)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM transactions WHERE source_account_key IS NULL OR dest_account_key IS NULL").fetchone()[0], 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
