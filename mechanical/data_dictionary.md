# Data Dictionary

Every generated and processed file, every field, one line each.

---

## data/raw/machine_registry.csv  (Step 1 — asset master, one row per machine)

| column | unit | meaning |
|---|---|---|
| machine_id | — | Unique ID, M001–M008. |
| machine_type | — | Equipment archetype (cnc_lathe, boiler, centrifugal_pump, …). |
| manufacturer | — | Invented but plausible OEM name. |
| model | — | Invented model designation. |
| install_date | date | Commissioning date (2–15 years ago across the fleet). |
| expected_lifespan_years | years | Typical service life for the archetype. |
| last_major_maintenance_date | date | Most recent overhaul/major service. |
| is_bottleneck | bool | True if an outage blocks the whole line (3 of 8). Gets a 2.5× multiplier in Step 3a. |
| replacement_cost_usd | USD | Cost to replace the machine outright. |
| typical_repair_cost_usd | USD | Typical corrective repair bill after a failure. |
| rated_downtime_cost_per_hour_usd | USD/h | Production value lost per hour this machine is down. |
| typical_failure_downtime_hours | hours | Typical outage length for a failure (extra column; turns the $/hr rate into dollars). |
| failure_threshold_deviation | ratio | Relative deviation from healthy baseline at which the machine is considered to fail (0.35–0.55). |
| primary_sensor | — | Which sensor stream is the canonical degradation signal for Step 2 (extra column). |

## data/raw/sensors/&lt;machine_id&gt;_sensors.csv  (Step 1 — 180 days, long format)

| column | unit | meaning |
|---|---|---|
| timestamp | ISO datetime | Reading time. Sampling interval varies by sensor (vibration 15 min, acoustic 30 min, temp/current 1 h, oil 6 h). 2–5% of rows are missing (simulated dropouts). |
| sensor | — | One of: vibration_rms_mm_s, bearing_temp_c, acoustic_emission_db, motor_current_draw_amps, oil_particle_count_ppm. 2–3 per machine, matched to archetype. |
| value | sensor unit | Reading. mm/s RMS (vibration), °C (bearing temp), dB (acoustic), A (current), ppm (oil particles). M005 vibration and M008 bearing temp contain ~5 deliberate glitch spikes each. |

## data/raw/maintenance_logs.csv  (Step 1 — historical work orders)

| column | unit | meaning |
|---|---|---|
| machine_id | — | FK to registry. |
| date | date | Work-order completion date. |
| type | — | `preventive` (scheduled) or `corrective` (after a fault). Correctives cluster in the last 12 months for risky machines. |
| description | — | Plain-English work performed, archetype-specific. |
| cost_usd | USD | Work-order cost (preventive $600–3k; corrective 0.4–1.2× typical repair). |
| duration_hours | hours | Machine downtime for the work. |
| technician | — | Assigned technician. |

## data/raw/financial_statements.json  (Step 1 — trailing 12 months, monthly)

| field | unit | meaning |
|---|---|---|
| entity / currency / basis / period | — | Metadata: single plant, USD, management accounts, TTM window. |
| months[].month | YYYY-MM | Calendar month. |
| months[].revenue | USD | Net sales; Q4 seasonal bump (+12%), mild summer dip. |
| months[].cogs | USD | Cost of goods sold (~67.5% of revenue). |
| months[].gross_profit | USD | revenue − cogs (exact). |
| months[].gross_margin_pct | % | gross_profit / revenue. |
| months[].opex.labor | USD | Indirect labor & salaries. |
| months[].opex.utilities | USD | Power/gas/water; winter bump. |
| months[].opex.maintenance | USD | Maintenance spend (parts + contractors). |
| months[].opex.insurance | USD | 1/12 of the annual equipment-breakdown premium (ties to insurance_policies.json). |
| months[].opex.admin_other | USD | Admin, IT, everything else. |
| months[].opex_total | USD | Sum of the five components (exact). |
| months[].ebitda | USD | gross_profit − opex_total (exact). |
| months[].cash_and_equivalents | USD | Month-end cash balance. |
| months[].accounts_receivable | USD | ~45 days of sales. |
| months[].inventory | USD | ~60 days of COGS. |
| months[].current_liabilities | USD | ~42 days of COGS + accrued payroll. |

## data/raw/credit_facility.json  (Step 1)

| field | unit | meaning |
|---|---|---|
| facility_type / lender | — | Revolving credit line, invented bank. |
| limit_usd | USD | Total revolver commitment ($5.0M). |
| drawn_usd | USD | Currently drawn ($3.4M) → $1.6M headroom. |
| interest_rate_pct | %/yr | All-in rate (7.15%). |
| benchmark | — | Pricing basis (SOFR + 2.85%). |
| maturity_date | date | Facility maturity. |

## data/raw/insurance_policies.json  (Step 1)

| field | unit | meaning |
|---|---|---|
| policies[].policy_id / insurer / policy_type | — | Existing equipment-breakdown policy. |
| policies[].coverage_basis | — | `blanket` — one shared limit, no per-machine scheduling (the gap this agent fills). |
| policies[].annual_premium_usd | USD/yr | $78k; ties exactly to the monthly insurance opex ×12. |
| policies[].deductible_usd | USD | Per-occurrence deductible ($50k). |
| policies[].coverage_limit_usd | USD | Blanket per-occurrence limit ($1.0M). |
| policies[].expiration_date | date | Policy renewal date. |
| policies[].named_exclusions | — | Wear and tear; gradual deterioration; corrosion/boiler scale — i.e. slow sensor-detectable failures are NOT covered. |

## data/processed/machine_risk_normalized.csv  (Step 2 — one row per machine)

| column | unit | meaning |
|---|---|---|
| machine_id | — | FK to registry. |
| health_index | 0–1.5 | Current deviation of primary sensor from own baseline ÷ failure threshold. 1.0 = at failure level. |
| p_failure_90d | 0–1 | Logistic failure probability over the next ~90 days. |
| rul_days | days | Remaining useful life: linear extrapolation of last 14 days to the threshold; 0 = already past it; capped at 3650 (= "not degrading"). |
| expected_cost_usd | USD | p_failure × (downtime_hours × $/hr + repair cost). No criticality multiplier yet. |

## data/processed/financial_summary.json  (Step 2 — clean financial summary; input contract for Step 3b)

| field | unit | meaning |
|---|---|---|
| current_cash_usd | USD | Latest month-end cash. |
| avg_monthly_opex_usd | USD | Trailing-3-month average opex. |
| credit_limit_usd / credit_drawn_usd | USD | Revolver limit / drawn. |
| credit_interest_rate_pct | %/yr | Revolver rate. |
| coverage_limit_usd / deductible_usd / annual_premium_usd | USD | Existing blanket policy terms. |
| policy_exclusions | — | Named exclusions carried through for Step 4. |
| as_of_month | YYYY-MM | Latest statement month. |

## data/processed/portfolio_ranking.csv  (Step 3a — sorted descending)

| column | unit | meaning |
|---|---|---|
| rank | — | 1 = highest risk-adjusted expected cost. |
| machine_id / machine_type | — | Machine identity. |
| is_bottleneck | bool | Whether the 2.5× multiplier applied. |
| expected_cost_usd | USD | From Step 2. |
| adjusted_expected_cost_usd | USD | expected_cost × 2.5 for bottlenecks, ×1.0 otherwise. Ranking key. |
| p_failure_90d | 0–1 | From Step 2. |
| rul_days | days | From Step 2. |

## data/processed/financial_kpis.json  (Step 3b — Step 4's exact input)

| field | unit | meaning |
|---|---|---|
| kpis.cash_runway_months | months | cash ÷ avg monthly opex. |
| kpis.credit_headroom_usd | USD | limit − drawn. |
| kpis.coverage_gap_usd | USD | max(0, fleet total adjusted expected cost − blanket limit). |
| kpis.total_adjusted_expected_cost_usd | USD | Sum of adjusted expected costs across all 8 machines. |
| kpis.current_cash_usd / avg_monthly_opex_usd / coverage_limit_usd / deductible_usd | USD | Echoed inputs for convenience. |
| rule_parameters.* | — | The exact thresholds used by the feasibility rules (audit trail). |
| machines[] | — | All 8 machines, ordered by rank. |
| machines[].machine_id / rank | — | Identity + rank from Step 3a. |
| machines[].expected_cost_usd / adjusted_expected_cost_usd | USD | Exposure numbers. |
| machines[].replacement_cost_usd | USD | From registry (needed by replace/refinance rules). |
| machines[].p_failure_90d / rul_days | — | Risk numbers carried through. |
| machines[].feasible_strategies | — | Subset of {self_insure, insure, replace, refinance} passing the rules. |
| machines[].strategy_notes | — | One plain-English sentence per strategy explaining pass/fail with the actual numbers. |
