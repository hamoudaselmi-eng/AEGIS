# Risk-Financing Agent — Data, Normalization & Ranking Layer

The data + math backbone of an AI Risk-Financing Agent for industrial machinery.
It generates realistic synthetic plant data (IoT sensor streams + company
financials), normalizes it into clean per-machine risk numbers, ranks the
machine portfolio by risk-adjusted expected cost, and checks which financing
strategies the company can actually afford per machine.

**In scope:** Step 1 (data generation), Step 2 (normalization), Step 3a
(portfolio ranking), Step 3b (financial KPIs + affordability).
**Out of scope (built separately):** Step 4 decision engine, Step 5 dashboard.
No ML frameworks, no database — honest expected-value math over files on disk.

## Quickstart

```bash
pip install -r requirements.txt
python src/pipeline.py          # generates data if missing, runs 2 -> 3a -> 3b
python -m pytest tests/         # sanity checks on data + pipeline
python src/pipeline.py --force  # regenerate raw data from scratch
```

`pipeline.py` prints the ranked machine table and per-machine feasibility
flags — the same shape a Streamlit dashboard would later consume.

## Folder guide

```
data/raw/               "as if from real systems" synthetic inputs (Step 1)
  machine_registry.csv    asset master: 8 machines, cost profiles
  sensors/M00x_sensors.csv  180 days of multi-sensor time series per machine
  maintenance_logs.csv    historical work orders
  financial_statements.json / credit_facility.json / insurance_policies.json
data/processed/         pipeline outputs (Steps 2, 3a, 3b)
  machine_risk_normalized.csv   health index, P(failure), RUL, expected cost
  portfolio_ranking.csv         ranked by risk-adjusted expected cost
  financial_kpis.json           KPIs + feasible_strategies per machine (Step 4's input)
src/step1_data_generation/   generators (plant_config.py is the single source of truth)
src/step2_normalization/     risk_normalization.py, financial_normalization.py
src/step3a_ranking/          portfolio_ranking.py
src/step3b_financial_kpis/   kpi_extraction.py
tests/                       pytest sanity checks
data_dictionary.md           every file, every column, in plain English
```

## How the risk math works (auditable, no black box)

1. **Health index** `H` = current deviation of the machine's primary sensor
   from its own 14-day baseline, divided by the machine's failure-threshold
   deviation. `H = 1.0` means "at the level where this archetype fails".
2. **P(failure, 90d)** = logistic curve over `H` (low until H ≈ 0.6, then
   rises sharply).
3. **RUL** = linear extrapolation of the last 14 days of deviation to the
   failure threshold.
4. **Expected cost** = `P(failure) × (downtime_hours × downtime_cost/hr +
   repair_cost)`.
5. **Ranking** multiplies expected cost by **2.5×** for bottleneck machines.
6. **Affordability** applies four explicit rules (see `evaluate_strategies()`
   in `kpi_extraction.py` — all rules in one readable function, thresholds
   echoed into the output JSON).

## Assumptions log

Every invented number, and why it is defensible.

### Machines & costs (Step 1)
- **8 machines, one mid-size plant.** Archetypes: CNC lathe, hydraulic
  stamping press, conveyor, injection molder, air compressor, robotic welding
  cell, boiler, centrifugal pump. Manufacturers/models are invented but
  plausible-sounding; no real trademarked model numbers.
- **Replacement costs** span $95k (pump) to $2.1M (large-tonnage injection
  molder) — consistent with used/new industrial equipment price bands. Repair
  costs, downtime rates, and outage durations scale with the archetype (a
  boiler failure = 120h outage; a conveyor belt = 8h).
- **The pump (M008) carries a $4,000/hr downtime rate and 60h outage** despite
  being cheap to replace: it is the single process-cooling pump feeding the
  whole line (hence also flagged bottleneck), and rebuild kits have multi-day
  lead times. This is deliberate — cheap machine, expensive failure is exactly
  the kind of exposure a blanket policy misprices.
- **Bottlenecks (3 of 8):** stamping press, injection molder, pump.
- **failure_threshold_deviation** (0.35–0.55): relative deviation from healthy
  baseline at which the archetype is considered to fail. Tighter for the
  boiler (0.35 — low tolerance) and press; looser for the conveyor (0.55).
- Registry carries two columns beyond the spec: `typical_failure_downtime_hours`
  (a $/hr rate needs a duration to become dollars) and `primary_sensor`
  (tells Step 2 which stream is the canonical degradation signal).

### Sensor streams (Step 1)
- **Stories:** 2 healthy (M001, M003), 3 slowly degrading (M004, M006, M007),
  2 accelerating (M002, M005), 1 past soft warning threshold (M008 — the demo
  hero, current health index ≈ 1.14).
- Signals are **random walks with drift + AR(1) noise**, not clean formulas;
  accelerating machines use a cubic drift (hockey stick).
- **2–5% dropouts per sensor** (missing timestamps, not zeros), like real IoT.
- **Deliberate glitch spikes** on M005 (vibration) and M008 (bearing temp):
  ~5 physically-implausible one-sample spikes each, some railing at the
  sensor's full-scale bound. Step 2 must (and does) survive them.
- **Correlated sensors:** secondary sensors follow the primary's degradation
  at 70% amplitude with a 3–10 day lag (rising vibration drags bearing temp
  up behind it).
- **Sampling rates** differ by sensor: vibration 15 min, acoustic 30 min,
  temperature/current hourly, oil particle count 6 h.
- Sensor suites match the archetype: the boiler has **no vibration sensor**
  (acoustic emission + burner-blower current instead); the conveyor has no
  oil particle count.

### Financials (Step 1)
- **~$40.6M annual revenue** plant ("Meridian Precision Components LLC"),
  ~32.5% gross margin, ~7.5% EBITDA margin — mid-pack for precision
  manufacturing.
- **Q4 revenue bump +12%**, mild summer dip, winter utilities bump.
- Statements tie out exactly every month: `gross_profit = revenue − COGS`,
  `opex_total = Σ components`, `EBITDA = gross_profit − opex_total`.
- **Working capital:** AR ≈ 45 days of sales, inventory ≈ 60 days of COGS,
  current liabilities ≈ 42 days of COGS + accrued payroll.
- **Cash ends at $2.0M ≈ 2.44 months of opex — chosen on purpose** so the
  Step 3b affordability check binds on the top-ranked machines (self-insuring
  a ~$600k exposure would breach the 2-month runway floor) but not on
  mid-ranked ones. Not insolvent, not flush.
- **Revolver:** $5.0M limit, $3.4M drawn → $1.6M headroom, SOFR+2.85%
  (7.15%), matures 2028. Headroom is intentionally below the injection
  molder's $2.1M replacement cost so "replace" binds there.
- **Insurance:** blanket equipment-breakdown policy, $78k/yr premium (ties
  exactly to the $6.5k/month insurance opex line), $50k deductible, **$1.0M
  blanket limit** (below the fleet's ~$1.5M expected exposure → visible
  coverage gap), excluding "wear and tear" and "gradual deterioration" — i.e.
  precisely the slow sensor-detectable failures this agent targets. That
  exclusion is the pitch.

### Normalization (Step 2)
- **One primary sensor per machine** is the canonical degradation signal
  (vibration for rotating equipment, acoustic for press/boiler, motor current
  for conveyor/molder/robot). Secondary sensors corroborate but aren't fused —
  keeps the model auditable; fusing wouldn't change the ranking.
- **Robustness:** daily-median resampling (a one-sample glitch can't move the
  median of 24–96 samples/day) + interpolation over ≤3-day gaps + 3-day
  rolling median. Verified by test: M008's health index is driven by its real
  trend, not its 150°C glitch spikes.
- **Baseline = median of the machine's first 14 days** in the window (the
  machine is its own reference).
- **Logistic calibration** `H_mid=0.6, k=8`, interpreted as P(failure within
  90 days). At H=0.6 → 50%; H=1.0 → ~96%; H=0.2 → ~4%.
- RUL of "not degrading" (∞) is capped at 3,650 days for clean CSV output.

### Ranking & affordability (Steps 3a/3b)
- **Criticality multiplier 2.5×** for bottlenecks (middle of the spec's 2–3×
  band): a bottleneck outage starves the rest of the line, so its effective
  downtime exposure is a multiple of its own rated cost.
- **Self-insure rule:** feasible only if runway stays ≥ **2.0 months** after
  reserving the machine's risk-adjusted expected cost (≈ the minimum
  liquidity buffer a lender covenant tolerates).
- **Replace rule:** full replacement cost must fit within undrawn revolver
  headroom.
- **Refinance rule:** needs **30%** of asset value in headroom (typical
  equipment-loan down payment / fees bridged by the revolver).
- **Insure rule:** always technically available; flagged *expensive* if an
  indicative standalone premium (**1.5%** of replacement value/yr, typical
  equipment-breakdown rate band) exceeds **50%** of the machine's expected
  exposure, and *low value* if the exposure sits below the $50k deductible.
- **Coverage gap** = total fleet risk-adjusted expected cost − blanket policy
  limit (floored at 0): "if expected losses materialize, how much is uninsured?"

### Reproducibility
- Global seed **42**; all generators derive sub-seeds from it. Sensor windows
  end "yesterday", so regenerating on a different day shifts timestamps but
  not the stories.

## Current headline results (seed 42)

Rank 1: **M008 centrifugal pump** — health 1.14 (past threshold), P(fail,90d)
99%, RUL 0 days, risk-adjusted exposure **$614k**. Self-insure infeasible
(runway would drop to 1.69 months); insure/replace/refinance feasible.
Fleet coverage gap vs. blanket policy: **$509k**.
