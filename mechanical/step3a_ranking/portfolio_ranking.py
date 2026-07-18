"""
portfolio_ranking.py

Step 3a — rank the machine portfolio by risk-adjusted expected cost.

adjusted_expected_cost = expected_cost x CRITICALITY_MULTIPLIER (bottlenecks only)

CRITICALITY_MULTIPLIER = 2.5: a bottleneck machine's failure doesn't just
cost its own downtime — it starves/blocks the rest of the line, so its
effective downtime exposure is a multiple of its rated hourly cost. 2.5x is
a deliberately conservative middle of the 2-3x range the build spec allows;
documented in README assumptions.

Writes data/processed/portfolio_ranking.csv sorted descending by adjusted
expected cost. When run directly, prints a clean table (pitch-deck
screenshot fallback).
"""
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = ROOT / "data" / "machinery_raw"
PROCESSED_DIR = ROOT / "data" / "machinery_processed"

CRITICALITY_MULTIPLIER = 2.5

OUTPUT_COLUMNS = ["rank", "machine_id", "machine_type", "is_bottleneck",
                  "expected_cost_usd", "adjusted_expected_cost_usd",
                  "p_failure_90d", "rul_days"]


def rank_portfolio(risk_df: pd.DataFrame, registry_df: pd.DataFrame) -> pd.DataFrame:
    df = risk_df.merge(
        registry_df[["machine_id", "machine_type", "is_bottleneck"]],
        on="machine_id", validate="one_to_one")
    multiplier = df["is_bottleneck"].map({True: CRITICALITY_MULTIPLIER, False: 1.0})
    df["adjusted_expected_cost_usd"] = (df["expected_cost_usd"] * multiplier).round(2)
    df = df.sort_values("adjusted_expected_cost_usd", ascending=False).reset_index(drop=True)
    df["rank"] = df.index + 1
    return df[OUTPUT_COLUMNS]


def run(raw_dir: Path = RAW_DIR, processed_dir: Path = PROCESSED_DIR) -> pd.DataFrame:
    risk_df = pd.read_csv(processed_dir / "machine_risk_normalized.csv")
    registry_df = pd.read_csv(raw_dir / "machine_registry.csv")
    ranked = rank_portfolio(risk_df, registry_df)
    out_path = processed_dir / "portfolio_ranking.csv"
    ranked.to_csv(out_path, index=False)
    print(f"[step3a] wrote {out_path}")
    return ranked


def format_table(ranked: pd.DataFrame) -> str:
    """Human-readable table for stdout / pitch-deck screenshots."""
    view = ranked.copy()
    for col in ("expected_cost_usd", "adjusted_expected_cost_usd"):
        view[col] = view[col].map(lambda v: f"${v:,.0f}")
    view["p_failure_90d"] = view["p_failure_90d"].map(lambda v: f"{v:.1%}")
    view["rul_days"] = view["rul_days"].map(lambda v: ">10y" if v >= 3650 else f"{v:.0f}d")
    view["is_bottleneck"] = view["is_bottleneck"].map({True: "YES", False: ""})
    view = view.rename(columns={
        "machine_type": "type", "is_bottleneck": "bottleneck",
        "expected_cost_usd": "expected_cost",
        "adjusted_expected_cost_usd": "adj_expected_cost",
        "p_failure_90d": "p_fail_90d", "rul_days": "RUL"})
    return view.to_string(index=False)


if __name__ == "__main__":
    ranked = run()
    print("\n=== PORTFOLIO RANKING (by risk-adjusted expected cost) ===")
    print(format_table(ranked))
