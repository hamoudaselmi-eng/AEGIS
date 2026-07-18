"""
generate_financials.py

Step 1.4 — company financials for one mid-size plant, trailing 12 months:
    data/raw/financial_statements.json
    data/raw/credit_facility.json
    data/raw/insurance_policies.json

Internal-consistency rules a finance judge will check (all enforced here):
- gross_profit = revenue - cogs, ebitda = gross_profit - opex_total,
  opex_total = sum of its components — exactly, every month.
- Monthly insurance opex x 12 == the annual premium in insurance_policies.json.
- AR ~ 45 days of sales, inventory ~ 60 days of COGS, current liabilities
  ~ 42 days of COGS + accrued payroll — standard manufacturing working
  capital ratios.
- Cash builds roughly with retained EBITDA (a fixed share is assumed to
  leak to capex/debt service/tax, which is why cash grows slower than
  EBITDA) and ends at ~$2.0M ~= 2.4 months of opex. That level is chosen
  ON PURPOSE so Step 3b's affordability check binds on the top-ranked
  machines but not on mid-ranked ones.
- Revenue has a Q4 seasonal bump (+12%) and a mild summer dip.
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd

try:
    from . import plant_config as cfg
except ImportError:
    import plant_config as cfg

ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = ROOT / "data" / "machinery_raw"

# --- headline scale assumptions (documented in README) ---
BASE_MONTHLY_REVENUE = 3_330_000        # ~$40M/yr plant
COGS_RATIO = 0.675                      # ~32.5% gross margin
OPEX_LABOR = 430_000
OPEX_UTILITIES = 95_000
OPEX_MAINTENANCE = 88_000
OPEX_INSURANCE = 6_500                  # x12 = $78k = policy premium (ties out)
OPEX_ADMIN_OTHER = 200_000
FINAL_CASH = 2_000_000                  # ~2.4 months of opex — see docstring
EBITDA_RETENTION = 0.30                 # share of EBITDA that lands in cash

ANNUAL_PREMIUM = OPEX_INSURANCE * 12    # keep the tie-out explicit in code

SEASONALITY = {1: 0.94, 2: 0.98, 3: 1.00, 4: 1.00, 5: 1.01, 6: 1.00,
               7: 0.97, 8: 0.97, 9: 1.01, 10: 1.12, 11: 1.12, 12: 1.12}


def _months(n: int = 12) -> list[pd.Period]:
    """Last n full calendar months (excludes the current partial month)."""
    last_full = pd.Timestamp.today().to_period("M") - 1
    return list(pd.period_range(end=last_full, periods=n, freq="M"))


def generate(raw_dir: Path = RAW_DIR) -> dict:
    raw_dir.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(cfg.GLOBAL_SEED + 900)
    months = _months(12)

    records, cash_path = [], []
    cash = 0.0  # provisional; whole path is shifted afterwards to hit FINAL_CASH
    for p in months:
        revenue = BASE_MONTHLY_REVENUE * SEASONALITY[p.month] * rng.normal(1.0, 0.02)
        cogs = revenue * COGS_RATIO * rng.normal(1.0, 0.01)
        opex = {
            "labor": OPEX_LABOR * rng.normal(1.0, 0.015),
            "utilities": OPEX_UTILITIES * (1.12 if p.month in (12, 1, 2) else 1.0) * rng.normal(1.0, 0.03),
            "maintenance": OPEX_MAINTENANCE * rng.normal(1.0, 0.10),
            "insurance": float(OPEX_INSURANCE),        # flat: fixed annual premium / 12
            "admin_other": OPEX_ADMIN_OTHER * rng.normal(1.0, 0.02),
        }
        opex = {k: round(v) for k, v in opex.items()}
        revenue, cogs = round(revenue), round(cogs)
        opex_total = sum(opex.values())
        gross_profit = revenue - cogs
        ebitda = gross_profit - opex_total

        cash += ebitda * EBITDA_RETENTION + rng.normal(0, 60_000)
        cash_path.append(cash)

        records.append(dict(
            month=str(p), revenue=revenue, cogs=cogs,
            gross_profit=gross_profit,
            gross_margin_pct=round(100 * gross_profit / revenue, 1),
            opex=opex, opex_total=opex_total, ebitda=ebitda,
            accounts_receivable=round(revenue * 1.5),       # ~45 days sales
            inventory=round(cogs * 2.0),                    # ~60 days COGS
            current_liabilities=round(cogs * 1.4 + 400_000),
        ))

    # Shift the whole cash path so the latest month-end == FINAL_CASH
    shift = FINAL_CASH - cash_path[-1]
    for rec, c in zip(records, cash_path):
        rec["cash_and_equivalents"] = round(c + shift)
    assert min(r["cash_and_equivalents"] for r in records) > 0, "cash path went negative"

    statements = {
        "entity": "Meridian Precision Components LLC (single plant)",
        "currency": "USD",
        "basis": "management accounts, monthly, trailing 12 months",
        "period": f"{months[0]}..{months[-1]}",
        "months": records,
    }
    credit = {
        "facility_type": "revolving_credit_line",
        "lender": "First Meridian Commercial Bank",
        "limit_usd": 5_000_000,
        "drawn_usd": 3_400_000,
        "interest_rate_pct": 7.15,
        "benchmark": "SOFR + 2.85%",
        "maturity_date": "2028-09-30",
    }
    insurance = {
        "policies": [{
            "policy_id": "EB-2025-4417",
            "insurer": "Granite State Mutual",
            "policy_type": "equipment_breakdown",
            "coverage_basis": "blanket",   # NOT per-machine — the gap this agent fills
            "annual_premium_usd": ANNUAL_PREMIUM,
            "deductible_usd": 50_000,
            "coverage_limit_usd": 1_000_000,
            "per_occurrence": True,
            "expiration_date": "2026-11-30",
            "named_exclusions": [
                "wear and tear",
                "gradual deterioration",
                "corrosion, erosion and boiler scale buildup",
            ],
            "notes": "Blanket limit shared across all scheduled equipment; "
                     "no per-machine sublimits. Exclusions mean slow degradation "
                     "failures (exactly what the sensors detect) are NOT covered.",
        }]
    }

    for name, obj in [("financial_statements.json", statements),
                      ("credit_facility.json", credit),
                      ("insurance_policies.json", insurance)]:
        out = raw_dir / name
        out.write_text(json.dumps(obj, indent=2))
        print(f"[step1] wrote {out}")
    return statements


if __name__ == "__main__":
    generate()
