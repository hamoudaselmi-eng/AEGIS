"""
financial_normalization.py

Step 2 (financial side): read the three raw financial JSON files and
produce ONE clean, minimal, well-typed summary dict. This is the exact
input contract for Step 3b -- keep it boring.

Also written to data/processed/financial_summary.json for inspection
(extra file beyond the spec; documented in data_dictionary.md).
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = ROOT / "data" / "machinery_raw"
PROCESSED_DIR = ROOT / "data" / "machinery_processed"

TRAILING_MONTHS_FOR_OPEX = 3


def normalize_financials(raw_dir: Path = RAW_DIR) -> dict:
    statements = json.loads((raw_dir / "financial_statements.json").read_text())
    credit = json.loads((raw_dir / "credit_facility.json").read_text())
    policy = json.loads((raw_dir / "insurance_policies.json").read_text())["policies"][0]

    months = statements["months"]
    latest = months[-1]
    recent_opex = [m["opex_total"] for m in months[-TRAILING_MONTHS_FOR_OPEX:]]

    return {
        "current_cash_usd": float(latest["cash_and_equivalents"]),
        "avg_monthly_opex_usd": round(sum(recent_opex) / len(recent_opex), 2),
        "credit_limit_usd": float(credit["limit_usd"]),
        "credit_drawn_usd": float(credit["drawn_usd"]),
        "credit_interest_rate_pct": float(credit["interest_rate_pct"]),
        "coverage_limit_usd": float(policy["coverage_limit_usd"]),
        "deductible_usd": float(policy["deductible_usd"]),
        "annual_premium_usd": float(policy["annual_premium_usd"]),
        "policy_exclusions": list(policy["named_exclusions"]),
        "as_of_month": latest["month"],
    }


def run(raw_dir: Path = RAW_DIR, processed_dir: Path = PROCESSED_DIR) -> dict:
    processed_dir.mkdir(parents=True, exist_ok=True)
    summary = normalize_financials(raw_dir)
    out = processed_dir / "financial_summary.json"
    out.write_text(json.dumps(summary, indent=2))
    print(f"[step2] wrote {out}")
    return summary


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
