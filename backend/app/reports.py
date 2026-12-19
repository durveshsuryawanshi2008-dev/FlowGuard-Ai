"""CSV and PDF report generation for FlowGuard AI."""

import csv
import io
import json
import sqlite3
from datetime import datetime
from typing import Any, Dict, List

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


import uuid
from .risk_config import DISCLAIMER_TEXT, ENGINE_VERSION, OWNERSHIP_DISTINCTION_NOTICE, RULE_FORMULAS
from .time_utils import now_ist, now_utc_iso, parse_to_ist


def _safe_csv_cell(val: Any) -> Any:
    """Neutralize spreadsheet formula injection in exported CSV cells."""
    if isinstance(val, str) and val and val[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + val
    return val


def _safe_row(row: List[Any]) -> List[Any]:
    return [_safe_csv_cell(v) for v in row]


def gather_report_data(conn: sqlite3.Connection) -> Dict[str, Any]:
    total_accounts = conn.execute("SELECT COUNT(*) FROM accounts").fetchone()[0]
    total_tx = conn.execute("SELECT COUNT(*) FROM transactions").fetchone()[0]
    total_vol = conn.execute("SELECT COALESCE(SUM(amount), 0) FROM transactions").fetchone()[0]
    flagged_accounts = conn.execute(
        """
        SELECT account_id, account_name, bank_code, account_type, risk_score,
               rule_score, anomaly_score, risk_category, cluster_id, reason_codes
        FROM accounts
        WHERE is_flagged = 1
        ORDER BY risk_score DESC
        """
    ).fetchall()
    clusters = conn.execute(
        """
        SELECT cluster_id, cluster_name, cluster_type, risk_level, avg_risk_score,
               account_count, transaction_count, total_volume, banks_involved, summary
        FROM clusters
        ORDER BY avg_risk_score DESC
        """
    ).fetchall()
    latest_run = conn.execute(
        "SELECT * FROM detection_runs ORDER BY executed_at DESC LIMIT 1"
    ).fetchone()

    flagged_list: List[Dict[str, Any]] = []
    for row in flagged_accounts:
        codes = json.loads(row["reason_codes"] or "[]")
        flagged_list.append({
            "account_id": row["account_id"],
            "account_name": row["account_name"],
            "bank_code": row["bank_code"],
            "account_type": row["account_type"],
            "risk_score": row["risk_score"],
            "rule_score": row["rule_score"],
            "anomaly_score": row["anomaly_score"],
            "risk_category": row["risk_category"],
            "cluster_id": row["cluster_id"] or "—",
            "reasons": "; ".join(c.get("label", "") for c in codes),
            "reason_details": codes,
        })

    cluster_list: List[Dict[str, Any]] = []
    for row in clusters:
        cluster_list.append({
            "cluster_id": row["cluster_id"],
            "cluster_name": row["cluster_name"],
            "cluster_type": row["cluster_type"],
            "risk_level": row["risk_level"],
            "avg_risk_score": row["avg_risk_score"],
            "account_count": row["account_count"],
            "transaction_count": row["transaction_count"],
            "total_volume": row["total_volume"],
            "banks_involved": ", ".join(json.loads(row["banks_involved"] or "[]")),
            "summary": row["summary"],
        })

    return {
        "generated_at": now_utc_iso(),
        "total_accounts": total_accounts,
        "total_transactions": total_tx,
        "total_volume": round(float(total_vol or 0.0), 2),
        "flagged_count": len(flagged_list),
        "cluster_count": len(cluster_list),
        "latest_run": dict(latest_run) if latest_run else None,
        "flagged_accounts": flagged_list,
        "clusters": cluster_list,
    }


def build_csv_report(conn: sqlite3.Connection) -> str:
    data = gather_report_data(conn)
    buf = io.StringIO()
    writer = csv.writer(buf)

    writer.writerow(["FLOWGUARD AI — CROSS-BANK MULE NETWORK ANALYSIS REPORT"])
    writer.writerow(["Generated At", data["generated_at"]])
    writer.writerow(["Currency", "INR (Simulated)"])
    writer.writerow(["Notice", "Simulated educational risk indicators — not proof of criminal activity."])
    writer.writerow([])
    writer.writerow(["SUMMARY METRICS"])
    writer.writerow(["Total Monitored Accounts", data["total_accounts"]])
    writer.writerow(["Total Transactions", data["total_transactions"]])
    writer.writerow(["Total Transaction Volume (INR)", data["total_volume"]])
    writer.writerow(["Flagged Accounts", data["flagged_count"]])
    writer.writerow(["Suspicious Clusters", data["cluster_count"]])

    run = data["latest_run"]
    if run and run.get("has_ground_truth"):
        tp = int(run["true_positives"] or 0)
        fp = int(run["false_positives"] or 0)
        tn = int(run["true_negatives"] or 0)
        fn = int(run["false_negatives"] or 0)
        writer.writerow([])
        writer.writerow(["DETECTION PERFORMANCE (HELD-OUT GROUND-TRUTH LABELS)"])
        writer.writerow(["Evaluation Unit", run.get("evaluation_unit") or "accounts"])
        writer.writerow(["Dataset Scope", run.get("dataset_scope") or "combined"])
        writer.writerow(["Engine Version", run.get("engine_version") or ENGINE_VERSION])
        writer.writerow(["Thresholds (Medium / High)", f"{run.get('medium_threshold', 38.0)} / {run.get('high_threshold', 68.0)}"])
        writer.writerow(["Test-Set Size (Accounts)", tp + fp + tn + fn])
        writer.writerow(["Positive / Negative Accounts", f"{tp + fn} / {tn + fp}"])
        writer.writerow(["Precision", run["precision_score"]])
        writer.writerow(["Recall", run["recall_score"]])
        writer.writerow(["F1-Score", run["f1_score"]])
        writer.writerow(["False-Positive Rate", run.get("false_positive_rate")])
        writer.writerow(["True Positives", tp])
        writer.writerow(["False Positives", fp])
        writer.writerow(["True Negatives", tn])
        writer.writerow(["False Negatives", fn])

    writer.writerow([])
    writer.writerow(["SUSPICIOUS NETWORK CLUSTERS"])
    writer.writerow([
        "Cluster ID", "Cluster Name", "Type", "Risk Level", "Avg Risk Score",
        "Accounts", "Transactions", "Total Volume (INR)", "Banks Involved", "Summary"
    ])
    for c in data["clusters"]:
        writer.writerow(_safe_row([
            c["cluster_id"], c["cluster_name"], c["cluster_type"], c["risk_level"],
            c["avg_risk_score"], c["account_count"], c["transaction_count"],
            c["total_volume"], c["banks_involved"], c["summary"],
        ]))

    writer.writerow([])
    writer.writerow(["FLAGGED ACCOUNTS & EXPLAINABLE REASON CODES"])
    writer.writerow([
        "Account ID", "Account Name", "Bank", "Type", "Risk Score",
        "Rule Score", "Anomaly Score", "Risk Category", "Cluster ID", "Detection Reasons"
    ])
    for a in data["flagged_accounts"]:
        writer.writerow(_safe_row([
            a["account_id"], a["account_name"], a["bank_code"], a["account_type"],
            a["risk_score"], a["rule_score"], a["anomaly_score"], a["risk_category"],
            a["cluster_id"], a["reasons"],
        ]))

    return buf.getvalue()


def build_pdf_report(conn: sqlite3.Connection) -> bytes:
    data = gather_report_data(conn)
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=letter,
        rightMargin=0.55 * inch,
        leftMargin=0.55 * inch,
        topMargin=0.55 * inch,
        bottomMargin=0.55 * inch,
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "FGTitle",
        parent=styles["Heading1"],
        fontSize=20,
        textColor=colors.HexColor("#0f172a"),
        spaceAfter=4,
    )
    subtitle_style = ParagraphStyle(
        "FGSub",
        parent=styles["Normal"],
        fontSize=9,
        textColor=colors.HexColor("#475569"),
        spaceAfter=14,
    )
    h2_style = ParagraphStyle(
        "FGH2",
        parent=styles["Heading2"],
        fontSize=12,
        textColor=colors.HexColor("#0284c7"),
        spaceBefore=12,
        spaceAfter=6,
    )
    body_style = ParagraphStyle(
        "FGBody",
        parent=styles["Normal"],
        fontSize=8,
        textColor=colors.HexColor("#1e293b"),
        leading=11,
    )

    story = []
    story.append(Paragraph("FLOWGUARD AI — Risk Intelligence Report", title_style))
    story.append(
        Paragraph(
            f"FIN06 Cross-Bank Mule Network Detection &nbsp;|&nbsp; Generated {data['generated_at']}<br/>"
            "<i>Disclaimer: Simulated risk indicators on synthetic banking data — not proof of criminal activity.</i>",
            subtitle_style,
        )
    )

    # KPI Summary table
    story.append(Paragraph("1. Executive Summary", h2_style))
    summary_rows = [
        ["Monitored Accounts", "Transactions", "Total Volume", "Flagged Accounts", "Clusters"],
        [
            str(data["total_accounts"]),
            f"{data['total_transactions']:,}",
            f"INR {data['total_volume']:,.2f}",
            str(data["flagged_count"]),
            str(data["cluster_count"]),
        ],
    ]
    t_sum = Table(summary_rows, colWidths=[1.42 * inch] * 5)
    t_sum.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f172a")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor("#38bdf8")),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, 0), 8),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("FONTNAME", (0, 1), (-1, 1), "Helvetica-Bold"),
        ("FONTSIZE", (0, 1), (-1, 1), 11),
        ("BACKGROUND", (0, 1), (-1, 1), colors.HexColor("#f1f5f9")),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
        ("TOPPADDING", (0, 0), (-1, -1), 7),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
    ]))
    story.append(t_sum)

    # Model Evaluation
    run = data["latest_run"]
    if run and run.get("has_ground_truth"):
        tp = int(run["true_positives"] or 0)
        fp = int(run["false_positives"] or 0)
        tn = int(run["true_negatives"] or 0)
        fn = int(run["false_negatives"] or 0)
        ev_unit = run.get("evaluation_unit") or "accounts"
        scope = run.get("dataset_scope") or "combined"
        story.append(Paragraph("2. Detection Performance (Evaluation Unit: Accounts)", h2_style))
        story.append(
            Paragraph(
                f"Unit: <b>{ev_unit}</b> &nbsp;|&nbsp; Scope: <b>{scope}</b> &nbsp;|&nbsp; "
                f"Evaluated: <b>{tp + fp + tn + fn}</b> accounts (pos: {tp + fn}, neg: {tn + fp}) &nbsp;|&nbsp; "
                f"Engine: <b>{run.get('engine_version') or ENGINE_VERSION}</b> &nbsp;|&nbsp; "
                f"Thresholds: Med &ge; {run.get('medium_threshold', 38.0)}, High &ge; {run.get('high_threshold', 68.0)}<br/>"
                f"<i>Note: {data['total_transactions']:,} transactions feed account-level graph features; ground-truth labels are evaluated per account.</i>",
                body_style,
            )
        )
        story.append(Spacer(1, 5))
        eval_rows = [
            ["Precision", "Recall", "F1-Score", "FPR", "TP", "FP", "FN", "TN"],
            [
                f"{(run['precision_score'] or 0) * 100:.1f}%",
                f"{(run['recall_score'] or 0) * 100:.1f}%",
                f"{(run['f1_score'] or 0) * 100:.1f}%",
                f"{(run.get('false_positive_rate') or 0) * 100:.2f}%",
                str(tp),
                str(fp),
                str(fn),
                str(tn),
            ],
        ]
        t_eval = Table(eval_rows, colWidths=[0.89 * inch] * 8)
        t_eval.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0369a1")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 8),
            ("ALIGN", (0, 0), (-1, -1), "CENTER"),
            ("BACKGROUND", (0, 1), (-1, 1), colors.HexColor("#e0f2fe")),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#bae6fd")),
            ("TOPPADDING", (0, 0), (-1, -1), 6),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ]))
        story.append(t_eval)

    # Clusters
    story.append(Paragraph("3. Suspicious Network Clusters", h2_style))
    if data["clusters"]:
        c_rows = [["ID", "Cluster Name", "Risk", "Avg Score", "Accts", "Banks", "Volume"]]
        for c in data["clusters"][:15]:
            c_rows.append([
                c["cluster_id"],
                Paragraph(c["cluster_name"], body_style),
                c["risk_level"],
                f"{c['avg_risk_score']:.1f}",
                str(c["account_count"]),
                c["banks_involved"],
                f"INR {c['total_volume']:,.0f}",
            ])
        t_clu = Table(c_rows, colWidths=[0.65 * inch, 1.9 * inch, 0.85 * inch, 0.72 * inch, 0.5 * inch, 1.48 * inch, 1.0 * inch])
        t_clu.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f172a")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 7.5),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ]))
        story.append(t_clu)
    else:
        story.append(Paragraph("No suspicious clusters detected in the current dataset.", body_style))

    # Flagged Accounts
    story.append(Spacer(1, 8))
    story.append(Paragraph("4. Top Flagged Accounts & Explainable Reason Codes", h2_style))
    if data["flagged_accounts"]:
        a_rows = [["Account", "Bank", "Score", "Category", "Cluster", "Reason Codes"]]
        for a in data["flagged_accounts"][:35]:
            a_rows.append([
                Paragraph(f"<b>{a['account_id']}</b><br/>{a['account_name']}", body_style),
                a["bank_code"],
                f"{a['risk_score']:.1f}",
                a["risk_category"],
                a["cluster_id"],
                Paragraph(a["reasons"] or "—", body_style),
            ])
        t_acc = Table(a_rows, colWidths=[1.4 * inch, 0.55 * inch, 0.55 * inch, 0.9 * inch, 0.7 * inch, 3.0 * inch])
        t_acc.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f172a")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 7.5),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ]))
        story.append(t_acc)
        if len(data["flagged_accounts"]) > 35:
            story.append(Spacer(1, 4))
            story.append(
                Paragraph(
                    f"Showing top 35 of {len(data['flagged_accounts'])} flagged accounts. Export CSV for the full register.",
                    body_style,
                )
            )
    else:
        story.append(Paragraph("No accounts currently flagged.", body_style))

    doc.build(story)
    return buf.getvalue()


def build_case_pdf_report(conn: sqlite3.Connection, case_id: str) -> bytes:
    """Build a polished single-case evidence PDF dossier for investigators (DEMO/SYNTHETIC)."""
    c_row = conn.execute(
        """
        SELECT c.*, a.account_name, a.account_key, a.bank_code, b.bank_name, a.account_type,
               a.kyc_verified, a.opened_date, a.opening_balance, a.dataset_source,
               a.risk_score, a.rule_score, a.anomaly_score, a.ml_score, a.risk_category,
               a.reason_codes, a.cluster_id
        FROM investigation_cases c
        JOIN accounts a ON a.account_id = c.account_id
        LEFT JOIN banks b ON b.bank_code = a.bank_code
        WHERE c.case_id = ?
        """,
        (case_id,),
    ).fetchone()
    if not c_row:
        raise ValueError(f"Investigation case {case_id} not found.")

    c = dict(c_row)
    aid = c["account_id"]

    # Calculate ledger totals strictly from stored transactions
    in_row = conn.execute(
        "SELECT COUNT(*) AS cnt, COALESCE(SUM(amount), 0) AS s FROM transactions WHERE receiver_account = ?",
        (aid,),
    ).fetchone()
    out_row = conn.execute(
        "SELECT COUNT(*) AS cnt, COALESCE(SUM(amount), 0) AS s FROM transactions WHERE sender_account = ?",
        (aid,),
    ).fetchone()
    total_in = float(in_row["s"] or 0.0)
    total_out = float(out_row["s"] or 0.0)
    calc_balance = float(c["opening_balance"] or 0.0) + total_in - total_out

    # Related / evidence transactions (prioritize explicit related_transactions or alert evidence)
    rel_tx_ids: List[str] = []
    try:
        parsed_rel = json.loads(c.get("related_transactions") or "[]")
        if isinstance(parsed_rel, list):
            rel_tx_ids = [str(x) for x in parsed_rel if x]
    except Exception:
        rel_tx_ids = []

    if rel_tx_ids:
        ph = ",".join("?" for _ in rel_tx_ids)
        ev_txs = conn.execute(
            f"SELECT * FROM transactions WHERE transaction_id IN ({ph}) ORDER BY timestamp ASC LIMIT 25",
            tuple(rel_tx_ids),
        ).fetchall()
    else:
        ev_txs = conn.execute(
            """
            SELECT * FROM transactions
            WHERE sender_account = ? OR receiver_account = ?
            ORDER BY CASE WHEN status = 'flagged' THEN 0 ELSE 1 END, timestamp DESC
            LIMIT 18
            """,
            (aid, aid),
        ).fetchall()

    # Connected counterparties summary
    conn_accts = conn.execute(
        """
        SELECT a.account_id, a.bank_code, a.account_type, a.risk_category,
               COUNT(*) AS tx_cnt, ROUND(SUM(t.amount), 2) AS vol
        FROM transactions t
        JOIN accounts a ON a.account_id = CASE WHEN t.sender_account = ? THEN t.receiver_account ELSE t.sender_account END
        WHERE t.sender_account = ? OR t.receiver_account = ?
        GROUP BY a.account_id
        ORDER BY vol DESC
        LIMIT 10
        """,
        (aid, aid, aid),
    ).fetchall()

    # Cluster info
    cluster_info = None
    if c.get("cluster_id"):
        cl_r = conn.execute("SELECT * FROM clusters WHERE cluster_id = ?", (c["cluster_id"],)).fetchone()
        if cl_r:
            cluster_info = dict(cl_r)

    # Notes & activity log
    notes_rows = conn.execute(
        "SELECT author, note_text, created_at FROM investigation_notes WHERE case_id = ? ORDER BY created_at ASC",
        (case_id,),
    ).fetchall()
    act_rows = conn.execute(
        "SELECT actor, action, details, created_at FROM case_activity_log WHERE case_id = ? ORDER BY created_at ASC",
        (case_id,),
    ).fetchall()

    latest_run = conn.execute("SELECT run_id, engine_version, medium_threshold, high_threshold FROM detection_runs ORDER BY executed_at DESC LIMIT 1").fetchone()
    latest_mod = conn.execute("SELECT model_id, model_version FROM model_runs ORDER BY trained_at DESC LIMIT 1").fetchone()
    imp_row = conn.execute(
        "SELECT dataset_name, licence FROM dataset_imports WHERE dataset_source = ? ORDER BY imported_at DESC LIMIT 1",
        (c.get("dataset_source") or "demo_generated",),
    ).fetchone()

    reason_list = []
    try:
        reason_list = json.loads(c.get("reason_codes") or "[]")
    except Exception:
        reason_list = []

    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=letter,
        rightMargin=0.5 * inch,
        leftMargin=0.5 * inch,
        topMargin=0.5 * inch,
        bottomMargin=0.5 * inch,
    )
    styles = getSampleStyleSheet()
    title_s = ParagraphStyle("CTitle", parent=styles["Heading1"], fontSize=16.5, textColor=colors.HexColor("#0f172a"), spaceAfter=2)
    sub_s = ParagraphStyle("CSub", parent=styles["Normal"], fontSize=8.2, textColor=colors.HexColor("#475569"), spaceAfter=9, leading=11)
    h2_s = ParagraphStyle("CH2", parent=styles["Heading2"], fontSize=10.2, textColor=colors.HexColor("#1d4ed8"), spaceBefore=9, spaceAfter=4)
    body_s = ParagraphStyle("CBody", parent=styles["Normal"], fontSize=7.8, textColor=colors.HexColor("#1e293b"), leading=10.2)
    warn_s = ParagraphStyle("CWarn", parent=styles["Normal"], fontSize=7.4, textColor=colors.HexColor("#78350f"), leading=10)

    report_id = f"RPT-{uuid.uuid4().hex[:8].upper()}"
    gen_ist = now_ist().strftime("%Y-%m-%d %H:%M:%S IST")
    story = []
    story.append(Paragraph(f"FLOWGUARD AI — Evidence-Based Case Report", title_s))
    eng_v = latest_run["engine_version"] if latest_run else ENGINE_VERSION
    mod_v = f"{latest_mod['model_id']} ({latest_mod['model_version']})" if latest_mod else "Not trained"
    ds_label = (
        f"{imp_row['dataset_name']} ({imp_row['licence']})"
        if imp_row
        else f"{c.get('dataset_source', 'demo_generated')} (DEMO/SYNTHETIC)"
    )
    final_decision = (
        c["status"].replace("_", " ").upper()
        if c["status"] in ("resolved", "dismissed", "escalated")
        else "Pending Human Investigator Decision"
    )
    story.append(
        Paragraph(
            f"<b>Report ID:</b> {report_id} &nbsp;|&nbsp; <b>Case ID:</b> {case_id} &nbsp;|&nbsp; "
            f"<b>Status:</b> {c['status'].replace('_', ' ').upper()}<br/>"
            f"<b>Generated (IST):</b> {gen_ist} &nbsp;|&nbsp; <b>Investigator (Demo Identity):</b> {c['assigned_investigator']}<br/>"
            f"<b>Dataset Source:</b> {ds_label} &nbsp;|&nbsp; <b>Engine:</b> {eng_v} &nbsp;|&nbsp; <b>ML Model:</b> {mod_v}<br/>"
            f"<b>Human Decision:</b> {final_decision}<br/>"
            "<b>DATA CLASSIFICATION: SYNTHETIC / LICENSED RESEARCH DATA — NOT REAL BANKING RECORDS.</b>",
            sub_s,
        )
    )

    # 1. Account & Bank Details
    story.append(Paragraph("1. Account & Bank Profile", h2_s))
    acct_tbl = Table(
        [
            ["Account ID", aid, "Composite Key", c.get("account_key") or f"{c['bank_code']}::{aid}"],
            ["Holder / Entity", c["account_name"], "Bank", f"{c['bank_code']} — {c.get('bank_name') or ''}"],
            ["Account Type", str(c["account_type"]).title(), "KYC Verified", "Yes" if c["kyc_verified"] else "No"],
            ["Opened Date", c["opened_date"], "Calc. Balance", f"INR {calc_balance:,.2f}"],
            ["Total Received", f"INR {total_in:,.2f} ({in_row['cnt']} tx)", "Total Sent", f"INR {total_out:,.2f} ({out_row['cnt']} tx)"],
        ],
        colWidths=[1.25 * inch, 2.45 * inch, 1.2 * inch, 2.6 * inch],
    )
    acct_tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#f1f5f9")),
        ("BACKGROUND", (2, 0), (2, -1), colors.HexColor("#f1f5f9")),
        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
        ("FONTNAME", (2, 0), (2, -1), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 7.8),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    story.append(acct_tbl)

    # 2. Risk Score Breakdown & Signals
    story.append(Paragraph("2. Risk Score Breakdown & Explainable Detection Signals", h2_s))
    med_t = latest_run["medium_threshold"] if latest_run else 38.0
    high_t = latest_run["high_threshold"] if latest_run else 68.0
    score_tbl = Table(
        [
            ["Final Alert Score", "Risk Category", "Rules Score", "Iso. Forest Score", "Supervised ML Score", "Thresholds"],
            [
                f"{float(c['risk_score']):.1f} / 100",
                c["risk_category"],
                f"{float(c['rule_score']):.1f}",
                f"{float(c['anomaly_score']):.1f}",
                f"{float(c['ml_score'] or 0.0):.1f}",
                f"Med>={med_t:.0f} / High>={high_t:.0f}",
            ],
        ],
        colWidths=[1.25 * inch] * 6,
    )
    score_tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f172a")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 7.5),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("BACKGROUND", (0, 1), (-1, 1), colors.HexColor("#eff6ff")),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#bfdbfe")),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    story.append(score_tbl)
    story.append(Spacer(1, 5))

    if reason_list:
        r_rows = [["Code", "Signal", "Wt", "Explanation"]]
        for r in reason_list:
            r_rows.append([
                Paragraph(f"<font size='7'>{r.get('code', '')}</font>", body_s),
                Paragraph(f"<b>{r.get('label', '')}</b>", body_s),
                f"+{float(r.get('weight', 0.0)):.1f}",
                Paragraph(str(r.get("detail", "")), body_s),
            ])
        rt = Table(r_rows, colWidths=[1.8 * inch, 1.55 * inch, 0.55 * inch, 3.6 * inch])
        rt.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e293b")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 7.5),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
            ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#cbd5e1")),
            ("TOPPADDING", (0, 0), (-1, -1), 3.5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 3.5),
        ]))
        story.append(rt)
    else:
        story.append(Paragraph("No elevated rule signals triggered for this account.", body_s))

    # 3. Network Summary
    story.append(Paragraph("3. Network & Connected Counterparty Summary", h2_s))
    if cluster_info:
        story.append(
            Paragraph(
                f"<b>Cluster:</b> {cluster_info['cluster_id']} — {cluster_info['cluster_name']} "
                f"({cluster_info['cluster_type'].replace('_', ' ')}) &nbsp;|&nbsp; "
                f"<b>Accounts:</b> {cluster_info['account_count']} &nbsp;|&nbsp; "
                f"<b>Internal Volume:</b> INR {float(cluster_info['total_volume']):,.2f}<br/>"
                f"<i>{OWNERSHIP_DISTINCTION_NOTICE}</i>",
                body_s,
            )
        )
    else:
        story.append(Paragraph(f"No multi-account cluster assigned. <i>{OWNERSHIP_DISTINCTION_NOTICE}</i>", body_s))
    story.append(Spacer(1, 4))
    if conn_accts:
        cn_rows = [["Counterparty", "Bank", "Type", "Risk Tier", "Txns", "Total Volume (INR)"]]
        for ca in conn_accts:
            cn_rows.append([ca["account_id"], ca["bank_code"], ca["account_type"], ca["risk_category"], str(ca["tx_cnt"]), f"{float(ca['vol']):,.2f}"])
        cnt = Table(cn_rows, colWidths=[1.35 * inch, 0.8 * inch, 1.0 * inch, 1.3 * inch, 0.7 * inch, 2.35 * inch])
        cnt.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#f1f5f9")),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 7.2),
            ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#cbd5e1")),
            ("TOPPADDING", (0, 0), (-1, -1), 3),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ]))
        story.append(cnt)

    # 4. Evidence Transactions
    story.append(Paragraph(f"4. Evidence Transactions ({len(ev_txs)} shown)", h2_s))
    if ev_txs:
        tx_rows = [["Tx ID", "Timestamp (UTC)", "Sender (Bank)", "Receiver (Bank)", "Amount (INR)", "Status"]]
        for t in ev_txs:
            tx_rows.append([
                t["transaction_id"],
                str(t["timestamp"])[:19].replace("T", " "),
                f"{t['sender_account']} ({t['sender_bank']})",
                f"{t['receiver_account']} ({t['receiver_bank']})",
                f"{float(t['amount']):,.2f}",
                str(t["status"]).upper(),
            ])
        txt = Table(tx_rows, colWidths=[1.05 * inch, 1.35 * inch, 1.55 * inch, 1.55 * inch, 1.15 * inch, 0.85 * inch])
        txt.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f172a")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 6.9),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
            ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#cbd5e1")),
            ("TOPPADDING", (0, 0), (-1, -1), 3),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ]))
        story.append(txt)
    else:
        story.append(Paragraph("No transactions linked to this account.", body_s))

    # 5. Simulated Financial Outcomes
    story.append(Paragraph("5. Case Outcomes (Explicitly Entered Simulated Values)", h2_s))
    out_tbl = Table(
        [
            ["Amount Under Investigation", "Amount Traced", "Simulated Amount Frozen", "Simulated Amount Recovered"],
            [
                f"INR {float(c['amount_under_review']):,.2f}",
                f"INR {float(c['amount_traced']):,.2f}",
                f"INR {float(c['simulated_amount_frozen']):,.2f}",
                f"INR {float(c['simulated_amount_recovered']):,.2f}",
            ],
        ],
        colWidths=[1.875 * inch] * 4,
    )
    out_tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#fef3c7")),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 7.8),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#fcd34d")),
        ("TOPPADDING", (0, 0), (-1, -1), 4.5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4.5),
    ]))
    story.append(out_tbl)

    # 6. Investigator Notes & Activity Log
    story.append(Paragraph("6. Investigator Notes & Activity History", h2_s))
    if notes_rows:
        for n in notes_rows:
            story.append(Paragraph(f"• <b>{n['author']}</b> ({str(n['created_at'])[:19]}): {n['note_text']}", body_s))
    elif c.get("notes"):
        story.append(Paragraph(f"• {c['notes']}", body_s))
    else:
        story.append(Paragraph("No investigator notes recorded yet.", body_s))

    if act_rows:
        story.append(Spacer(1, 4))
        for a in act_rows[-8:]:
            story.append(Paragraph(f"<font size='7' color='#475569'>[{str(a['created_at'])[:19]}] {a['action']} by {a['actor']}: {a['details']}</font>", body_s))

    # 7. Recommended Investigation Checks & Missing Evidence
    story.append(Paragraph("7. Recommended Checks & Missing Evidence", h2_s))
    rec_checks = []
    for r in reason_list[:4]:
        chk = RULE_FORMULAS.get(str(r.get("code", "")), {}).get("recommended_check")
        if chk and chk not in rec_checks:
            rec_checks.append(chk)
    if not rec_checks:
        rec_checks = ["Confirm source of funds and beneficiary relationships with authorized bank records."]
    for rc in rec_checks:
        story.append(Paragraph(f"• {rc}", body_s))
    story.append(Spacer(1, 3))
    story.append(
        Paragraph(
            "<b>Missing Evidence:</b> Device fingerprints, IP logs, verified beneficial ownership KYC records, "
            "and cross-institution SAR history are unavailable in this synthetic prototype dataset.",
            body_s,
        )
    )

    # 8. Limitations Box
    story.append(Spacer(1, 8))
    lim_tbl = Table(
        [[Paragraph(
            "<b>DISCLAIMER & LIMITATIONS:</b> This report is generated from synthetic or licensed research data "
            "for demonstration and investigation support. Risk indicators are not proof of criminal activity. "
            "Human review and independent evidence are required. Pooled-fund multi-hop flow attributions are "
            "labelled as <i>possible_flow_relationship</i>, not proven tracing. Prototype audit entries reflect "
            "demo actor identities and are not tamper-proof production logs.",
            warn_s,
        )]],
        colWidths=[7.5 * inch],
    )
    lim_tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#fffbeb")),
        ("BOX", (0, 0), (-1, -1), 0.7, colors.HexColor("#f59e0b")),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
    ]))
    story.append(lim_tbl)

    doc.build(story)
    return buf.getvalue()


def build_case_evidence_csv(conn: sqlite3.Connection, case_id: str) -> str:
    """Export chronological evidence transactions for a single case as safe CSV."""
    c_row = conn.execute("SELECT case_id, account_id, related_transactions, status FROM investigation_cases WHERE case_id = ?", (case_id,)).fetchone()
    if not c_row:
        raise ValueError(f"Investigation case {case_id} not found.")
    aid = c_row["account_id"]
    rel_tx_ids: List[str] = []
    try:
        parsed = json.loads(c_row["related_transactions"] or "[]")
        if isinstance(parsed, list):
            rel_tx_ids = [str(x) for x in parsed if x]
    except Exception:
        rel_tx_ids = []

    if rel_tx_ids:
        ph = ",".join("?" for _ in rel_tx_ids)
        txs = conn.execute(f"SELECT * FROM transactions WHERE transaction_id IN ({ph}) ORDER BY timestamp ASC", tuple(rel_tx_ids)).fetchall()
    else:
        txs = conn.execute(
            "SELECT * FROM transactions WHERE sender_account = ? OR receiver_account = ? ORDER BY timestamp ASC LIMIT 200",
            (aid, aid),
        ).fetchall()

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["FLOWGUARD AI — CASE EVIDENCE TRANSACTIONS (SYNTHETIC / RESEARCH DATA)"])
    writer.writerow(["Case ID", case_id, "Account ID", aid, "Status", c_row["status"]])
    writer.writerow(["Generated (IST)", now_ist().strftime("%Y-%m-%d %H:%M:%S IST")])
    writer.writerow([])
    writer.writerow(["Transaction ID", "Timestamp (IST)", "Sender Account", "Sender Bank", "Receiver Account", "Receiver Bank", "Amount (INR)", "Status", "Type", "Channel"])
    for t in txs:
        dt_ist = parse_to_ist(t["timestamp"])
        ts_lbl = dt_ist.strftime("%Y-%m-%d %H:%M:%S IST") if dt_ist else t["timestamp"]
        writer.writerow(_safe_row([
            t["transaction_id"], ts_lbl, t["sender_account"], t["sender_bank"],
            t["receiver_account"], t["receiver_bank"], float(t["amount"]),
            t["status"], t["tx_type"], t["channel"],
        ]))
    return buf.getvalue()
