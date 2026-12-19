# FlowGuard AI

> **Detect the Network. Trace the Money. Explain the Risk.**

**HACKDAY 2.0 — FIN06: Cross-Bank Mule Network Detection (Graph Demo)**

---

## 1. Project Overview
- **Project Name:** FlowGuard AI (v5.0)
- **Problem Statement:** **FIN06 — Cross-Bank Mule Network Detection (Graph Demo)**
- **Intended Users:** Bank fraud analysts, AML & compliance investigators, financial crime investigation teams, risk management teams, and banking operations teams.
- **Compliance Notice:** All data in this repository is **synthetic or Apache-2.0 licensed research data (IBM AMLSim)**. Never use real customer banking records, real credentials, or unauthorized bank APIs. Every alert is a **risk indicator requiring human review, NOT proof of criminal activity**.

## 2. Problem Explanation
Financial criminals frequently route illicit funds across multiple accounts and multiple banks in short chains, loops, or multi-day holds (**money-mule networks**). Because each bank only sees its own side of a transfer, individual institutions miss the complete network topology. Meanwhile, naive high-volume rules unfairly flag legitimate retail merchants, payment aggregators, and B2B businesses — generating heavy false-positive alert fatigue.

## 3. Proposed Solution
**FlowGuard AI** connects cross-bank transactions across **10 fictional INR banks** using composite account identities (`BANK_CODE::ACCOUNT_ID`), performs directed graph analytics and account-type-aware risk scoring, separates legitimate high-volume merchants from suspicious topologies, and equips human investigators with chronological playback, plain-English explanations, and evidence-based PDF/CSV case dossiers.

## 4. Main Features
1. **Account 360 Intelligence** — Profile, ledger-calculated balance (`opening + inflows − outflows`), `Today / 7d / 30d / 90d / Custom` IST timelines, FIFO delayed onward transfer analysis (0–1h to 31–90d), new-counterparty intelligence, 7/30/90-day baselines, **Investigator Insights**, and clickable **Transaction Detail** modal.
2. **Network Investigation Playback** — React Flow cluster graph, 5-hop Money Flow Tracer, Coordinated Groups (strictly distinguishing **Connected Accounts ≠ Potentially Coordinated Networks ≠ Verified Common Ownership**), and chronological replay (`Play / Pause / Step Back / Step Forward / 0.5×–2× Speed / Date Filter / Hop Distance`) with **`Possible Flow Relationship`** badges for pooled funds.
3. **Evidence-Based Case Reports** — Downloadable PDF dossiers (`RPT-*`, IST timestamp, risk breakdown, evidence transactions, recommended checks, missing evidence, human decision state, disclaimer), chronological **Evidence CSV export**, and print-friendly layout.
4. **Risk Threshold Simulator (Read-Only)** — `Conservative (≥68)`, `Balanced (≥38)`, `Higher Recall (≥22)` presets and custom slider (`15–90`) against segregated labels without altering production thresholds or alerts.
5. **Cross-Bank Money Corridor Intelligence** — Interactive **10-bank SVG relationship graph** and `90` directed corridors table with tx count, total/avg INR, connected accounts, alerts, baseline z-score (`elevated_alert_density` vs routine), bank selector, and weekly volume chart.
6. **Intelligent Alert Priority Queue** — `Critical / High / Medium / Low` priority pills, workflow status filters, sorting (`risk_score`, `recency`, `network_size`, `evidence_strength`, `banks_count`), safe bulk administrative status updates (never freezes/blocks accounts), and recommended next steps.
7. **Model Drift & Data Quality Monitoring** — Older 60% Reference vs newest 40% Recent comparison with **Population Stability Index (PSI)** across 6 features, Data Quality score (`100.0%`), missing/invalid/duplicate counts, weekly flagged-rate chart, and explicit distinction between data drift and unverified model degradation.
8. **Investigation Audit Trail** — Append-only `case_activity_log` capturing `previous_value → new_value`, IST timestamps, and demo actor identities for case creation, assignment, status changes, notes, evidence updates, report exports, and simulated outcomes.
9. **Normal vs Suspicious Behaviour Comparison** — Side-by-side **Why Flagged vs Not Flagged** view comparing 6 legitimate profiles (all clear) against 7 suspicious synthetic patterns.
10. **Guided Hackathon Demo Mode** — Read-only 9-step judging walkthrough via **Start Investigation Demo** on Overview (zero DB writes, zero duplicate cases).

## 5. System Architecture

```text
React 18 + TypeScript + Vite (Route-level React.lazy, Port 5173)
  │  Recharts · React Flow (@xyflow/react) · Tailwind CSS · Lucide Icons
  ▼  (/api proxy)
FastAPI Backend (Python 3.9+, Port 8000)
  ├── detector.py          (NetworkX directed graph + rules + Isolation Forest)
  ├── intelligence.py      (FIFO delayed flow, coordination, new counterparties)
  ├── v5_intelligence.py   (Simulator, corridors, alert queue, PSI drift, comparison)
  ├── ml_pipeline.py       (RandomForest, GroupShuffleSplit, val threshold tuning)
  ├── reports.py           (ReportLab Evidence PDF & CSV exports)
  └── importer.py          (IBM AMLSim reproducible Apache-2.0 importer)
  ▼
SQLite Database (WAL mode, FK constraints ON)
  ├── Operational tables:  banks, accounts, transactions, clusters, alerts, ...
  └── Segregated labels:   ground_truth_labels (evaluation only — never model input)
```

## 6. Technology Stack
- **Frontend:** React 18, TypeScript, Vite (`manualChunks` + `React.lazy`), Tailwind CSS, React Router, Recharts, React Flow (`@xyflow/react`), Lucide React.
- **Backend:** Python 3.9+, FastAPI, Uvicorn, Pydantic, Pandas, NumPy, NetworkX, Scikit-learn, ReportLab (`>=4.0,<5.0`), Joblib.
- **Database:** SQLite (`WAL` mode, foreign keys enabled).
- **Containerization:** `Dockerfile.backend`, `Dockerfile.frontend`, `docker-compose.yml`.

## 7. Dataset Information & Sources
1. **IBM AMLSim Sample (`20K_fanin200cycle200`)**
   - **Source:** [IBM-Labs/AMLSim](https://github.com/IBM-Labs/AMLSim/blob/master/sample/20K_fanin200cycle200.tgz)
   - **Licence:** **Apache License 2.0** (safe to redistribute with attribution; extracted CSVs included under `sample_data/ibm_amlsim/20K_fanin200cycle200/`).
   - **Content:** Synthetic graph nodes (`nodeid, isFraud, init_balance, fraudStep`) and edges (`sourceNodeId, targetNodeId, value, time`) — **zero real customer or personal data**.
   - **Imported Subset in Demo DB:** `113` accounts, `75` transactions (closed induced subgraph).
2. **FlowGuard Synthetic Banking Dataset (`demo_generated`)**
   - **Generator:** [backend/app/generator_v4.py](backend/app/generator_v4.py) (reproducible seeded synthetic generator, fictional INR banks & synthetic entities only).
   - **Active Demo DB:** `10` fictional banks, `1,000` accounts, `22,000` transactions spanning 90 days.
   - **Sample Files:** `sample_data/sample_transactions.csv`, `sample_data/scenario_manifest.json`.
   - **Privacy:** Contains zero real names, account numbers, IFSC codes, or credentials.

## 8. Detection Methodology & Verified Metrics
- **Zero-Leakage Guarantee:** `ground_truth_labels` resides in a segregated table and is never read by feature extraction, scoring rules, Isolation Forest, or RandomForest training inputs.
- **Account-Level Evaluation (`RUN-25B53BE0`, Engine `v4.1.0`, thresholds Med `≥ 38.0` / High `≥ 68.0`):**
  - **Evaluation Unit:** **Accounts** (transactions feed graph features; ground truth is per account).

| Scope | Accounts (Pos/Neg) | TP / FP / FN / TN | Precision | Recall | F1-Score | FPR |
|---|---|---|---|---|---|---|
| `combined` | `1,113` (`132`/`981`) | `64 / 0 / 68 / 981` | **100.0%** | **48.5%** | **65.3%** | **0.00%** |
| `demo_generated` | `1,000` (`103`/`897`) | `64 / 0 / 39 / 897` | **100.0%** | **62.1%** | **76.7%** | **0.00%** |
| `ibm_amlsim` | `113` (`29`/`84`) | `0 / 0 / 29 / 84` | `0.0%` | `0.0%` | `0.0%` | `0.00%` |

- **Normal & Tough Normal Edge Cases:** `0 / 981` false positives (`0.00%` FPR across retail new customers, 2-day delayed suppliers, wholesale, payment aggregators, new businesses, salary accounts, and IBM AMLSim normal accounts).
- **Held-Out Supervised RandomForest (`MOD-64D2FABC`, `demo_generated`, Train `602` / Val `196` / Test `202`):**
  - **Rule-Based (`≥ 38.0`):** P `100.0%` | R `64.0%` | F1 `78.1%` | FPR `0.00%`
  - **RandomForest (`≥ 67.5`, val-tuned):** P `86.2%` | R `100.0%` | F1 `92.6%` | FPR `2.26%` | ROC-AUC `1.0` | PR-AUC `1.0` *(see Known Limitations — synthetic separability artifact, NOT real-world accuracy)*.

## 9. Installation Instructions
### Prerequisites
- Python `3.9+`
- Node.js `18+` and `npm`

### Backend Setup
```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate        # macOS/Linux (Windows: .venv\Scripts\activate)
pip install -r requirements.txt
```

### Frontend Setup
```bash
cd frontend
npm install
```

## 10. Running Frontend & Backend
```bash
# Terminal 1 — Backend (FastAPI on http://127.0.0.1:8000)
cd backend
.venv/bin/python run.py

# Terminal 2 — Frontend (Vite dev server on http://127.0.0.1:5173)
cd frontend
npm run dev -- --host 127.0.0.1 --port 5173
```
Open **`http://127.0.0.1:5173`**. On a fresh clone (where runtime `*.db` is excluded from Git), FastAPI initializes the SQLite schema and seeds a starter synthetic dataset + IBM AMLSim sample automatically on startup.

## 11. Demo Instructions
See the complete ~2-minute live walkthrough in [docs/DEMO_SCRIPT.md](docs/DEMO_SCRIPT.md):
1. Click **`Start Investigation Demo`** on **Overview** (`/`).
2. Open **Network Analysis → Network Playback** and press **Play** (check `Possible Flow Relationship` badges).
3. Open **Accounts → `ACC-10275`** for Investigator Insights & click any transaction row for its detail modal.
4. Open **`/suspicious` → Why Flagged vs Not Flagged** to contrast legitimate vs suspicious profiles.
5. Open **Analytics** for the **Risk Threshold Simulator**, **10-Bank Corridor Map**, and **PSI Drift Monitor**.
6. Open **Investigations** to test status updates, append-only audit trail, and **Evidence PDF / CSV** downloads.

## 12. Known Limitations
Full forensic details are documented in [docs/KNOWN_LIMITATIONS.md](docs/KNOWN_LIMITATIONS.md):
- **RF `ROC-AUC / PR-AUC = 1.0`:** Verified zero label/group leakage, but planted synthetic motifs lack intra-bank background noise (`cross_bank_ratio` univariate test AUC `0.9802`, `graph_degree` `0.9224`, `34` duplicate motif vectors across train/test). **Do not treat as production banking accuracy.**
- **IBM AMLSim slice (`0/29` fraud recall):** The 75-tx closed induced subgraph omits out-of-sample laundering edges.
- **Drift window duration:** Reference (60%, ~54d) vs Recent (40%, ~36d) causes cumulative-window PSI elevation on degree/counterparty counts; production requires equal-length rolling windows and verified recent labels.
- **Missing production controls:** No real bank API feeds, device/IP telemetry, authentication/RBAC, encryption at rest, or tamper-proof SIEM logging.
- **Simulated outcomes:** Frozen/recovered amounts default to `₹0` and change only via explicit demo investigator entry.

## 13. Documentation & Automated Verification
- [docs/PRESENTATION.md](docs/PRESENTATION.md) — 7-slide hackathon pitch deck
- [docs/DEMO_SCRIPT.md](docs/DEMO_SCRIPT.md) — ~2-minute judge demo script
- [docs/KNOWN_LIMITATIONS.md](docs/KNOWN_LIMITATIONS.md) — Honest technical & ML audit limitations
- [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) — Docker deployment instructions

```bash
# Run automated verification suites
backend/.venv/bin/python backend/tests/test_v41_unit.py
backend/.venv/bin/python backend/tests/test_v4_acceptance.py   # requires running servers
backend/.venv/bin/python backend/tests/test_v5_features.py     # requires running servers
```

## 14. Team Information
- **Team Name:** `[Your Team Name]`
- **Event:** HACKDAY 2.0 — FIN06 (Cross-Bank Mule Network Detection)
- **Team Members:**
  - `[Member 1 Name]` — `[Role, e.g., Full-Stack & Architecture]`
  - `[Member 2 Name]` — `[Role, e.g., Graph Analytics & ML]`
  - `[Member 3 Name]` — `[Role, e.g., UI/UX & Product]`
  - `[Member 4 Name]` — `[Role, e.g., Data Engineering & Testing]`
