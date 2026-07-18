# AI Risk-Financing Agent for Industrial Machinery — Full Project Brief

*Prepared as a complete context handoff document. This covers the concept, the math, the actual codebase built so far, and the plan — everything needed to pick up work on this project without prior conversation history.*

---

## 1. Overview

We're building an AI agent that acts as an **always-on "risk CFO" for industrial machinery**. Factories lose enormous money to unplanned equipment failure — Siemens' *True Cost of Downtime 2024* report puts this at $1.4 trillion/year across the Fortune Global 500, 11% of total revenues. Today, deciding how to financially handle that risk (insure it, self-insure, replace the asset, refinance it) happens once a year via expensive human actuaries and insurance brokers. Our agent automates and continuously updates that decision, per machine, in real time.

**One-sentence pitch:** two data compartments — machine risk state, and factory financial state — feed one agent that decides, per machine, the smartest financial move and attaches a dollar figure to it.

---

## 2. The problem

- Predictive-maintenance tools (Augury, TRACTIAN, MaintainX, Senseye) predict *that* a machine might fail — they stop there.
- Insurance and risk-financing decisions (self-insure vs. transfer vs. defer) are handled through periodic, manual actuarial studies (Self-Insured Retention analysis, broker consulting via Aon/Marsh-style advisory) — expensive, infrequent, and disconnected from live machine condition.
- Nobody currently closes the loop from live sensor/CV data all the way to a continuous, automated financial decision.

---

## 3. The solution — two compartments, one agent

**Compartment 1 — Machine state**
Sensor and thermal camera data (or third-party predictive-maintenance tool output) → a risk score per machine → priced (cost if it fails) → time-stamped (how urgent, i.e. estimated time to failure).

**Compartment 2 — Financial state**
The factory's financial statements → extracted capability KPIs that show what the factory can actually afford right now (cash runway, credit headroom, existing insurance coverage).

**The agent** combines both compartments into one output: a recommended strategy per machine, with a dollar figure and a plain-language justification. A human always approves before anything is acted on — the agent recommends, it never executes.

---

## 4. Conceptual architecture (5-stage pipeline)

```
[Sensors & cameras]   [Risk tools]   [Financial systems]
         \                 |                 /
          \                |                /
      [Risk normalization]      [Financial data feed]
                |                        |
     [Portfolio risk ranking]   [Capability KPI check]
                \                       /
                 \                     /
              [Financial decision engine]
                         |
              [Recommendation output]
                         |
              (dashed feedback: human review loop back to decision engine)
```

- **Risk normalization**: turns raw sensor/CV/third-party signals into a clean per-machine failure probability + time horizon.
- **Financial data feed**: turns raw financial statements into a clean summary (cash, credit, coverage).
- **Portfolio risk ranking**: ranks machines by *expected cost* (probability × cost-if-it-fails × criticality), not raw probability — a key differentiator, since it deliberately surfaces "expensive but less likely" risks over "likely but cheap" ones.
- **Capability KPI check**: a feasibility gate — extracts liquidity/debt/coverage ratios so recommendations are constrained by what the factory can actually do, not just what's mathematically optimal.
- **Financial decision engine**: compares the 3–4 strategies (self-insure, buy targeted insurance, defer/replace, refinance) via expected-value / cost-of-capital logic, filtered by the KPI gate, and picks the best one.
- **Recommendation output**: per-machine strategy + dollar figure + explanation, with mandatory human review before action.

---

## 5. Risk assessment math (per machine)

Risk is not one number — it's three components multiplied together:

```
Risk = P(failure within time horizon) × Cost(failure) × Criticality multiplier
```

**Estimating failure probability — two approaches:**

*A. Statistical/actuarial (Weibull reliability model)* — works from historical failure records alone:
```
R(t) = exp( -(t/η)^β )     # probability of surviving past time t
F(t) = 1 - R(t)             # probability of failure by time t
```
- η (eta) = characteristic life of the machine type
- β (beta) = shape parameter: β>1 wear-out (risk grows with age), β=1 random failures, β<1 infant-mortality failures

*B. Condition-based (uses live sensor/CV data — more relevant to this project's pitch):*
1. Build a health index `H` (0–1) from sensor deviation from baseline:
   `H = current_reading_deviation / failure_threshold_deviation`
2. Convert to failure probability with a logistic curve so risk rises sharply near threshold:
   `P(failure within horizon) = 1 / (1 + exp(-k × (H - H_mid)))`
3. Estimate Remaining Useful Life (RUL) by extrapolating the health index's degradation trend (even a simple linear fit works) — this gives urgency directly, in days.

Approach B is recommended for the demo — it visibly uses sensor/CV data rather than being a black-box historical model.

**Estimating cost if it fails:**
```
Cost(failure) = Downtime cost + Repair/replacement cost + Cascading cost
```
- Downtime cost = expected hours down × cost per hour of lost production (usually the dominant term)
- Repair/replacement cost = parts + labor, or full replacement cost
- Cascading cost = extra cost if this machine is a bottleneck that stops others (criticality multiplier, e.g. ×1.5–3 vs. ×1 for standalone machines)

**Combining:**
```
Expected Cost = P(failure) × Cost(failure) × Criticality multiplier
Urgency = 1 / RUL   (or report RUL directly, in days)
```
Rank machines by Expected Cost (feeds the portfolio ranking module); report RUL separately so urgency is visible alongside financial impact.

**Inputs:** sensor/CV deviation readings, historical failure ages (optional, for Weibull), downtime cost/hour, repair/replacement cost estimate, criticality flag.
**Outputs:** P(failure), RUL (days), Expected Cost ($).

---

## 6. Financial capability KPIs (the feasibility gate)

Extracted from the factory's financial statements to determine which strategies are realistic:

- **Liquidity ratio / cash runway** — months of cash reserves relative to operating expenses (tells you if self-insuring is realistic without endangering operations)
- **Debt-to-EBITDA / credit utilization** — how much borrowing headroom remains (tells you if refinancing is viable)
- **Current ratio / working capital** — general short-term financial health
- **Insurance coverage ratio** — how much existing risk is already transferred vs. exposed
- **Free cash flow margin** — whether the business generates enough surplus to build a reserve fund over time

This KPI layer constrains the decision engine's choice set to what's financially realistic for *that specific factory* — not just the mathematically optimal answer in a vacuum.

---

## 7. Financial decision engine — strategy options

For each ranked risk, compare expected cost across the available strategies (filtered by the KPI gate) and pick the best risk-adjusted option:

1. **Self-insure** — reserve cash against the expected cost
2. **Buy targeted insurance/parametric coverage** — transfer the risk
3. **Defer or replace the asset** — capex decision
4. **Refinance** — equipment financing to fund replacement/repair

Output: strategy + dollar figure + plain-language reasoning trail (needs to be explainable — finance decisions get audited).

---

## 8. Why this is novel (competitive landscape)

- **Augury + HSB (Munich Re)** — "Production Loss Guarantee for Critical Rotating Assets" (Dec 2023): a warranty/guarantee structure capped at $100K/incident, $150K/machine/year — not an automated parametric trigger, not a full retain-vs-transfer decision engine.
- **Relayr (Munich Re)** — bundled equipment-as-a-service guarantees for large OEMs, not an open, continuous, buyer-side decision tool.
- **TRACTIAN, MaintainX, Senseye** — predictive maintenance only; stop at the alert, don't touch financing.
- **Aon, Marsh, Willis Towers Watson** — offer retain-vs-transfer / Self-Insured Retention advisory, but it's broker-led, manual, and periodic (annual studies), not continuous or machine-level granular.

**The gap:** nobody automates and continuously updates the retain-vs-transfer-vs-defer-vs-refinance decision using live, per-machine condition data. That's the whitespace this project occupies.

---

## 9. Actual implementation — current codebase

A working (fictional-data) prototype exists for **Carthage Components Industries S.A.**, Sfax, Tunisia, built around 20 realistic source documents.

**Technical extraction pipeline (already built):**
```
Source documents (PDF, Excel, CSV, Word — 20 files)
        |
PDF to Excel conversion (OCR fallback for scanned PDFs)
        |
Field extraction & mapping (template-aware) → 8 MVP files
        |
KPI engine → financial & machine KPIs
```

**8 generated MVP files:**
1. `machine_risk.csv`
2. `asset_register.csv`
3. `maintenance_history.csv`
4. `production_impact.csv`
5. `financial_summary.json`
6. `credit_lines.csv`
7. `insurance_policies.csv`
8. `strategy_quotes.csv`

**KPI engine outputs:**
1. `financial_kpis.json`
2. `machine_kpis.csv`
3. `strategy_evaluation.csv`
4. `portfolio_ranking.csv`
5. `kpi_validation_report.txt`

**Codebase structure:**
```
Project/
├── data/
│   ├── source_documents/       # 20 original documents
│   ├── qa_previews/            # PNG previews for visual QA
│   └── document_manifest.json
├── output/
│   ├── generated_mvp_files/    # 8 MVP files + validation report
│   └── converted_excel/        # Excel workbooks from PDFs
├── src/
│   ├── extract_to_mvp.py       # 20 docs → 8 MVP files
│   ├── pdf_to_excel.py         # CLI PDF-to-Excel converter
│   ├── app.py                  # Streamlit PDF upload/download interface
│   ├── kpi_engine.py           # financial & machine KPI calculations
│   ├── kpi_dashboard.py        # visual KPI/strategy dashboard
│   ├── test_converter.py
│   ├── test_kpis.py
│   └── docs/KPI_REFERENCE.md   # KPI formulas & assumptions documented here
```

**Dashboard (kpi_dashboard.py) currently shows:** factory liquidity, profitability, leverage, credit headroom, machine risk ranking, MTTR, MTBF, availability, expected failure loss, insurance recovery, affordability, and strategy comparisons.

**Note on scope:** the field-mapping extraction is template-aware — real factory documents with different headings would need updates to `extract_to_mvp.py`'s field mappings. All recommendations remain subject to human approval (this is a stated design principle, not just a caveat).

---

## 10. Tech stack (hackathon-appropriate, and why)

| Layer | Tool | Why |
|---|---|---|
| Data & calculations | Python + pandas | Fast, readable, sufficient for ranking/KPI math |
| Mock/demo data | CSV/JSON files | No fragile external API integration needed for a demo |
| Decision logic | Plain Python functions (no ML framework) | Explainable expected-value math — more credible to a finance-literate jury than a black box |
| Natural-language explanation | One Claude API call per recommendation | Turns calculated numbers into readable justification without building a full agent framework |
| Dashboard/demo UI | Streamlit | Fastest path from Python script to a clickable web dashboard |
| PDF handling | `pdf_to_excel.py` + optional OCR (Tesseract) | Handles both native-text and scanned PDFs |

---

## 11. Suggested team split (adjust to actual team size)

- **Data & risk input** (CV/automation strength): mock machine dataset, optional live CV demo prop
- **Financial logic** (finance strength): KPI extraction + decision engine expected-value math
- **Ranking & integration glue** (AI/ML or general dev): portfolio ranking, pipeline wiring, the Claude API explanation call
- **Dashboard & pitch**: Streamlit dashboard, pitch narrative, slide prep, Q&A rehearsal

---

## 12. What NOT to build (keep hackathon scope realistic)

- No real sensor/camera integration — realistic mock data is enough
- No real insurance/bank API integration — simulate responses
- No custom-trained ML model for failure prediction — a transparent formula (Section 5) is more credible to this audience than a black box
- No production-grade database — CSVs/JSON files are sufficient

The demo's job is to prove one thing convincingly: risk score → cost impact → affordability check → recommendation → dollar amount, end to end.

---

## 13. Pitch summary (7-minute structure)

1. **Hook (0:30):** "$1.4 trillion a year — that's what unplanned machine failure costs the world's biggest companies. We can already predict when a machine will fail. What nobody's automated is deciding what to do about that risk financially." *(Source: Siemens, True Cost of Downtime 2024)*
2. **Problem (45s):** predictive maintenance predicts; financial risk decisions are still manual and annual; nothing connects them.
3. **Solution (1 min):** two compartments, one agent, four possible strategies, one dollar-denominated recommendation.
4. **Walkthrough (2 min):** architecture diagram, then dashboard screenshots — call out that ranking is by *expected cost*, not raw probability (the "aha" moment).
5. **Why it's new (1 min):** name Augury/TRACTIAN/insurers/brokers explicitly, state the delta — nobody automates the continuous retain-vs-transfer decision.
6. **Business case (1 min):** mid-size industrial companies, too small for a dedicated risk team, too exposed to ignore it; subscription or shared-savings pricing model.
7. **Close:** "This isn't another insurance product. It's the tool that decides whether you even need one."

---

## 14. Open questions / next steps

- How to source or simulate realistic per-machine downtime/repair cost data for the ranking demo
- Whether to attempt a live CV wear-detection demo or rely entirely on mocked data
- Finalizing the exact expected-value formula and strategy comparison logic in the decision engine
- Deciding whether `kpi_dashboard.py` should be extended into the final "recommendation output" UI, or whether a separate lightweight view is built for the decision engine's output
- Liability/explainability framing for jury Q&A: the agent recommends, a human always approves
