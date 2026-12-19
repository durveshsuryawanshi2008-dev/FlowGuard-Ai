# FlowGuard AI v5.0 — 2-Minute Judge Demo Script

**Goal:** Deliver a crisp, memorable, completely live walkthrough in **~120 seconds** using `http://127.0.0.1:5173`.

---

### [0:00–0:15] Hook & Guided Demo Launch (`Overview`)
- **Action:** Stand on `Overview` (`/`). Point briefly at the 6 KPIs (`1,113` accounts, `22,075` transactions across `10` fictional INR banks) and click **`Start Investigation Demo`**.
- **Say:** *"When mule networks move money across banks, no single bank sees the full picture — while busy merchants get falsely flagged. FlowGuard AI connects cross-bank flows, traces funds chronologically, and explains every risk score without ever auto-accusing an account."*

### [0:15–0:40] 9-Step Guided Walkthrough (Alert → Evidence → Protected Merchant)
- **Action:** Click smoothly through Steps 1–4 (`Alert ACC-10275`, real rule contributions & transaction evidence), glance at Steps 5–7, pause briefly on Step 8 (**Protected Merchant `MER-20009`**).
- **Say:** *"Notice this read-only 9-step walkthrough pulls live SQLite records — zero hardcoded numbers. Every alert cites exact transaction IDs and limitations. And on Step 8, `MER-20009` handles high volume yet stays Low Risk because volume alone never triggers a mule alert."*
- **Action:** Close modal.

### [0:40–1:05] Chronological Network Playback (`Network Analysis`)
- **Action:** Click **`Network Analysis` → `Network Playback`**. Select a circular ring or collection cluster, click **Play**, then **Step Forward**.
- **Say:** *"Instead of dumping a hairball graph, investigators replay money movement step-by-step in IST, seeing sender, receiver, bank, hop count, and amount. When funds are pooled inside an account, we honestly label it a **Possible Flow Relationship** — never claiming proven tracing or common ownership."*

### [1:05–1:25] Why Flagged vs Not Flagged (`Alert Priority Queue`)
- **Action:** Open `/suspicious` → **`Why Flagged vs Not Flagged`**.
- **Say:** *"Here we put 6 legitimate profiles — retail with new customers, 2-day delayed suppliers, aggregators — right beside 7 suspicious patterns so anyone can see **why** the engine separates normal commerce from mule topologies."*

### [1:25–1:45] Simulator, 10-Bank Corridors & Drift (`Analytics`)
- **Action:** Open **`Analytics`**. Toggle `Conservative → Balanced → Higher Recall` on the **Risk Threshold Simulator**, click a bank node on the **10-Bank Corridor Map**, and briefly show **Model Drift (PSI)**.
- **Say:** *"Every metric explicitly states its evaluation unit — **accounts**, not transactions — with zero false positives across all 981 clean accounts in our current benchmark. Analysts can test thresholds read-only, inspect alert density across all 10 banks, and monitor PSI drift. We even audited our Random Forest's `1.0` AUC and disclose openly that it stems from clean synthetic motif separability."*

### [1:45–2:00] Evidence PDF & Audit Trail (`Investigations`)
- **Action:** Open **`Investigations`**, open a case (or explain briefly if empty), highlight **`Evidence PDF`**, **`Evidence CSV`**, and the **append-only `before → after` audit trail**.
- **Say:** *"Finally, human investigators own the decision. Every status change, note, simulated recovery figure — defaulting to ₹0 — and report export logs to an append-only audit trail with a downloadable Evidence PDF dossier. Thank you — happy to take questions."*
