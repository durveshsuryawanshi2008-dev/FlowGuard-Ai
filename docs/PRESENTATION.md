# FlowGuard AI v5.0 — 7-Slide Hackathon Presentation

**Problem Statement:** FIN06 — Cross-Bank Mule Network Detection (Graph Demo)  
**Tagline:** *Detect the Network. Trace the Money. Explain the Risk.*

---

## Slide 1 — The Blind Spot Across Banks
- Suspicious funds hop across multiple banks, hiding the complete trail from any single institution.
- Meanwhile, legitimate high-volume retail merchants, aggregators, and B2B suppliers trigger massive false positives under naive volume rules.
- **Result:** Slow investigations, alert fatigue, and fragmented compliance visibility.

## Slide 2 — Our Solution: FlowGuard AI v5.0
- A unified **cross-bank transaction intelligence & investigation platform** built for fraud analysts and AML compliance teams.
- Connects transactions across **10 fictional INR banks** (`1,113` accounts, `22,075` transactions combining 90-day synthetic banking activity + Apache-2.0 IBM AMLSim).
- Keeps **human investigators in control** — risk indicators never auto-freeze accounts or prove criminal intent.

## Slide 3 — Architecture & Explainable Graph Engine
- **Stack:** React 18 + TypeScript + Vite (lazy-loaded) | FastAPI + SQLite (WAL) | NetworkX + Scikit-learn | React Flow + Recharts | ReportLab PDF.
- **Identity Safety:** Composite keys (`BANK_CODE::ACCOUNT_ID`) prevent merging same-ID accounts across different banks.
- **Zero-Leakage Design:** `ground_truth_labels` lives in a segregated table never read by features, rules, or ML training inputs.
- **Signals:** Circular rings, rapid onward relays, 1–7d delayed onward transfers, multi-source collection, partial cross-bank splits, repeated common destinations, and account-type-aware merchant protection.

## Slide 4 — Verified Detection Results (Account-Level Evaluation)
- **Evaluation Unit:** **Accounts** (transactions build graph features; labels are per account).
- **Rule-Based + Isolation Forest (`RUN-25B53BE0`, Engine `v4.1.0`, Med `≥ 38` / High `≥ 68`):**
  - Combined (`1,113` accts): **TP 64 | FP 0 | FN 68 | TN 981** — Precision **100.0%**, Recall **48.5%**, F1 **65.3%**, FPR **0.00%**.
  - Demo subset (`1,000` accts): Precision **100.0%**, Recall **62.1%**, F1 **76.7%**, FPR **0.00%**.
  - IBM AMLSim slice (`113` accts): `0/29` fraud recalled (sparse 75-tx closed induced subgraph lacks laundering edges).
- **Tough Normal Edge Cases:** **`0/981` false positives** (`0.00%` FPR across retail new customers, 2-day suppliers, wholesale, payment aggregators, new businesses, salary).
- **Held-Out RF (`MOD-64D2FABC`, 202 test accts):** F1 **92.6%**, FPR **2.26%** at val-tuned `≥ 67.5` (disclosed: `ROC-AUC = 1.0` stems from synthetic motif separability — not production accuracy).

## Slide 5 — Standout Investigator Workflows
- **Account 360 Intelligence:** Ledger-calculated balance, `7d/30d/90d` IST timelines, FIFO delayed-flow attribution, new-counterparty baselines, and **Investigator Insights**.
- **Network Playback:** Chronological replay with speed control, step back/forward, hop count, and **`Possible Flow Relationship`** badge for pooled funds.
- **Cross-Bank Corridors:** Interactive 10-bank SVG relationship graph across `90` corridors using contextual alert-density z-scores (volume ≠ suspicion).
- **Alert Priority Queue & Side-by-Side Comparison:** `Critical/High/Medium/Low` triage + **"Why Flagged vs Not Flagged"** real examples.

## Slide 6 — Governance, Calibration & Evidence Dossiers
- **Risk Threshold Simulator (Read-Only):** Live Conservative (`31` alerts) / Balanced (`64`) / Higher Recall (`85`) comparison with zero impact on production config.
- **Model Drift & Data Quality:** Real **PSI** across 6 features (older 60% vs newest 40% window), `100.0%` data quality score, and explicit warning when recent ground-truth labels are unverified.
- **Evidence-Based Reports & Audit Trail:** One-click PDF dossier (`RPT-*`, IST, missing evidence, recommended checks, disclaimer) + chronological Evidence CSV + append-only `previous_value → new_value` audit log.

## Slide 7 — Honest Limits & Path to Production
- Prototype uses synthetic/research data, demo actor identities, and simulated recovery fields (`₹0` by default).
- **Production Roadmap:** Authorized inter-bank APIs & ISO 20022 feeds, federated/encrypted identity resolution, RBAC & tamper-evident SIEM logging, realistic background-blended benchmark training, regulatory & legal sign-off.
- **Impact:** Cuts false positives on legitimate businesses while surfacing explainable, court-ready investigation leads faster.
