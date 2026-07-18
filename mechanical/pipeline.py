"""
pipeline.py — one command, end to end:

    python mechanical/pipeline.py            # reuses data/machinery_raw/ if it exists
    python mechanical/pipeline.py --force    # regenerate raw data first

1. Step 1  generation (skipped if data/raw/ already populated)
2. Step 2  risk + financial normalization
3. Step 3a portfolio ranking
4. Step 3b financial KPIs + feasibility
5. Final stdout summary in the shape a Streamlit dashboard would consume.
"""
import argparse
import sys
from pathlib import Path

SRC = Path(__file__).resolve().parent
ROOT = SRC.parent
RAW_DIR = ROOT / "data" / "machinery_raw"
sys.path.insert(0, str(SRC))

from step1_data_generation import run_generation                    # noqa: E402
from step2_normalization import risk_normalization                  # noqa: E402
from step2_normalization import financial_normalization             # noqa: E402
from step3a_ranking import portfolio_ranking                        # noqa: E402
from step3b_financial_kpis import kpi_extraction                    # noqa: E402


def raw_data_present() -> bool:
    return (RAW_DIR / "machine_registry.csv").exists() and \
           any((RAW_DIR / "sensors").glob("*_sensors.csv")) if (RAW_DIR / "sensors").exists() else False


def main(force: bool = False) -> None:
    # --- Step 1 ---
    if force or not raw_data_present():
        print("== Step 1: generating raw data ==")
        run_generation.run_all()
    else:
        print("== Step 1: data/raw/ already populated -- reusing ==")

    # --- Step 2 ---
    print("\n== Step 2: normalization ==")
    risk_normalization.run()
    financial_normalization.run()

    # --- Step 3a ---
    print("\n== Step 3a: portfolio ranking ==")
    ranked = portfolio_ranking.run()

    # --- Step 3b ---
    print("\n== Step 3b: financial KPIs & feasibility ==")
    result = kpi_extraction.run()

    # --- Final summary (dashboard-shaped) ---
    print("\n" + "=" * 78)
    print("PORTFOLIO RANKING (by risk-adjusted expected cost)")
    print("=" * 78)
    print(portfolio_ranking.format_table(ranked))

    kpis = result["kpis"]
    print("\n" + "=" * 78)
    print("FINANCIAL KPIs")
    print("=" * 78)
    print(f"  cash runway          : {kpis['cash_runway_months']:.2f} months "
          f"(${kpis['current_cash_usd']:,.0f} cash / ${kpis['avg_monthly_opex_usd']:,.0f} avg opex)")
    print(f"  credit headroom      : ${kpis['credit_headroom_usd']:,.0f}")
    print(f"  coverage gap         : ${kpis['coverage_gap_usd']:,.0f} "
          f"(fleet expected exposure ${kpis['total_adjusted_expected_cost_usd']:,.0f} "
          f"vs ${kpis['coverage_limit_usd']:,.0f} blanket limit)")

    print("\n" + "=" * 78)
    print("FEASIBLE FINANCING STRATEGIES — TOP 3 MACHINES")
    print("=" * 78)
    for m in result["machines"][:3]:
        print(f"\n#{m['rank']} {m['machine_id']}  "
              f"(adj. expected cost ${m['adjusted_expected_cost_usd']:,.0f}, "
              f"P(fail,90d) {m['p_failure_90d']:.0%}, RUL {m['rul_days']:.0f}d)")
        for strategy in ("self_insure", "insure", "replace", "refinance"):
            mark = "[x]" if strategy in m["feasible_strategies"] else "[ ]"
            print(f"   {mark} {strategy:<12} {m['strategy_notes'][strategy]}")
    print("\npipeline complete. outputs in data/processed/")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--force", action="store_true",
                        help="regenerate raw data even if data/raw/ exists")
    main(force=parser.parse_args().force)
