# FlowGuard AI v5.0 — Known Limitations & Forensic Audit Findings

This document transparently reports verified technical, dataset, and ML limitations discovered during the final hackathon readiness audit.

## 1. Random Forest `ROC-AUC = 1.0` / `PR-AUC = 1.0` Forensic Finding
- **Split Integrity:** **Verified clean.** `GroupShuffleSplit` by `pattern_group` produces:
  - Train: `602` accounts (`64` positive)
  - Validation (threshold tuning only, `val_threshold = 67.5`): `196` accounts (`14` positive)
  - Held-Out Test: `202` accounts (`25` positive, `177` negative)
  - Group overlap: `train ∩ val = 0`, `train ∩ test = 0`, `val ∩ test = 0`, account overlap = `0`.
  - Label leakage: **None.** `ground_truth_labels` columns (`is_suspicious`, `pattern_type`, `pattern_group`, `source_label`, `rule_score`) are strictly excluded from `ML_FEATURES`.
- **Root Cause of `1.0` AUC — Synthetic Construction Separability:**
  - Planted suspicious motifs in the 90-day synthetic generator were constructed cleanly **without mixing normal intra-bank background transactions**, creating artificial univariate separability:
    - `cross_bank_ratio` alone achieves **univariate test AUC = `0.9802`** (every suspicious account has `min = median = max = 1.000`, vs normal `median = 0.884`, `mean = 0.826`).
    - `graph_degree` alone achieves **univariate test AUC = `0.9224`** (suspicious `1–6`, median `1`; normal `1–180`, median `55`).
    - `in_tx_count` test AUC = `0.8972` (suspicious mean `2.1` vs normal `24.3`).
    - `tx_per_day` test AUC = `0.8577` (suspicious median `0.033` vs normal `0.622`).
  - **Duplicate motif vectors:** `34` exact rounded feature-vector duplicates appear across `train ∩ test` because identically constructed planted roles (e.g., 1-hop endpoints, uniform 4-leg splits) yield identical feature values.
- **Implication:** `ROC-AUC = 1.0` and `PR-AUC = 1.0` demonstrate internal consistency on clean synthetic motifs — they **MUST NOT** be claimed as real-world banking accuracy. Real production training requires background-blended motifs, temporal rolling splits, and verified bank investigation labels.

## 2. IBM AMLSim Research Sample (`0 / 29` Fraud Recall)
- The imported `ibm_amlsim` subset (`113` accounts, `75` transactions, `Apache-2.0`) is a sparse closed induced subgraph. Its `29` labelled laundering accounts lack their out-of-sample laundering edges inside that 75-tx slice, so `0 / 29` are recalled. This is reported transparently in the per-scope breakdown table rather than hidden inside combined metrics.

## 3. Terminal Endpoints & Partial Recall
- Rule-based recall is `62.1%` on `demo_generated` (`48.5%` combined). The remaining `39` demo false negatives are mostly 1-transaction terminal sink or feeder endpoints intentionally **not** auto-flagged solely by 1-hop adjacency to prevent guilt-by-association false positives.

## 4. Model Drift Monitoring vs Verified Performance Degradation
- The PSI drift monitor compares older `60%` Reference (`13,245` txns, ~54 days) vs newest `40%` Recent (`8,830` txns, ~36 days) transactions. Because those two windows differ in duration, cumulative per-window **Counterparty Diversity** and **Network Degree** naturally show elevated PSI (`2.3195`) even under stationary traffic; production drift monitoring should compare equal-length rolling windows (e.g., `30d vs 30d`).
- Because recent unlabelled records have no verified investigator outcomes, `recent_labels_verified` is honestly set to `false` — distribution shift does **not** automatically indicate fraud or model failure.

## 5. Missing Evidence & Prototype Security Boundaries
- Device fingerprints, IP/ASN telemetry, verified beneficial ownership KYC records, and cross-institution SAR history are absent from synthetic datasets.
- Audit trail logging (`case_activity_log`) is append-only via application APIs using demo actor identities — it is **not** cryptographically tamper-proof SIEM logging.
- Authentication/RBAC, TLS termination, encryption at rest, secrets management, and real bank API integrations are intentionally out of scope for this hackathon prototype.

## 6. Simulated Recovery Figures
- All `simulated_amount_frozen` and `simulated_amount_recovered` values default to `₹0` and change only when explicitly entered by a demo investigator. FlowGuard AI never freezes accounts, blocks transactions, or recovers real funds.
