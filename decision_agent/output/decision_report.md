# Risk-Financing Decision Report (rule-based fallback — LLM offline)

## 1. Executive summary
The fleet of 8 machines carries a total risk-adjusted expected
cost of **4,677,652 TND** over the next 90 days,
against cash of 1,850,000 TND (0.47 months runway)
and usable credit headroom of 3,900,000 TND.
Critical machines: M008, M002, M005. The most urgent exposure is **M008
(centrifugal pump)** at 1,903,347 TND.

## 2. Decision table
| Machine | Risk | P(fail, 90d) | Expected exposure | Decision | Rationale |
|---|---|---|---|---|---|
| M008 centrifugal pump | critical | 99% | 1,903,347 TND | replace | imminent failure of a bottleneck machine and replacement is cheaper than the expected loss |
| M002 hydraulic stamping press | critical | 87% | 1,855,472 TND | insure | transfers a large exposure for a small certain premium |
| M004 injection molder | elevated | 28% | 664,455 TND | insure | transfers a large exposure for a small certain premium |
| M007 boiler | moderate | 18% | 168,190 TND | insure | transfers a large exposure for a small certain premium |
| M005 industrial air compressor | critical | 78% | 55,733 TND | self_insure | exposure below deductible; cheapest to retain the risk |
| M006 robotic welding cell | moderate | 10% | 27,786 TND | self_insure | exposure below deductible; cheapest to retain the risk |
| M001 cnc lathe | low | 2% | 2,135 TND | self_insure | exposure below deductible; cheapest to retain the risk |
| M003 conveyor system | low | 1% | 535 TND | self_insure | exposure below deductible; cheapest to retain the risk |

## 3. Top risk deep-dive
**M008 (centrifugal pump)** — P(failure, 90d)
99%, RUL 0.0 days, expected exposure
1,903,347 TND, replacement cost
294,500 TND.
Chosen cover: **replace** — imminent failure of a bottleneck machine and replacement is cheaper than the expected loss.
Strategy feasibility:
- **self_insure**: NOT feasible: reserving 1,903,347 TND leaves 0.00 months runway (minimum 0.35)
- **insure**: feasible: indicative premium 4,418 TND/yr vs expected exposure 1,903,347 TND
- **replace**: feasible: replacement 294,500 TND vs usable credit headroom 3,900,000 TND
- **refinance**: feasible: needs 88,350 TND (30% of asset) of 3,900,000 TND headroom

## 4. Portfolio coverage gap
Total expected exposure 4,677,652 TND vs insurance
coverage limit 10,170,000 TND → **coverage gap
0 TND**. Close it by raising policy limits on the top-ranked
machines and reserving cash only where exposure sits below the deductible.

## 5. Action plan
1. (30d) Address M008 via replace — owner: finance + maintenance.
2. (30d) Get standalone quotes for all machines marked "insure" — owner: insurance broker.
3. (60d) Re-run sensor risk pipeline; verify RUL trends on critical machines — owner: maintenance.
4. (90d) Renegotiate blanket policy limit to close the 0 TND gap — owner: finance.

## 6. Caveats
Rule-based output (no LLM review). Figures are decision-support estimates from
synthetic/extracted documents. **All decisions require human approval.**
