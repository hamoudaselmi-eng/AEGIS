"""Basic validation test for the KPI engine."""

from pathlib import Path

import pandas as pd

from kpi_engine import run


ROOT = Path(__file__).resolve().parents[1]
OUTPUT_DIR = ROOT / "data" / "financial_processed"


def main() -> None:
    run(OUTPUT_DIR)
    expected = [
        "financial_kpis.json",
        "machine_kpis.csv",
        "strategy_evaluation.csv",
        "portfolio_ranking.csv",
        "kpi_validation_report.txt",
    ]
    for filename in expected:
        path = OUTPUT_DIR / filename
        assert path.exists() and path.stat().st_size > 0, path

    machines = pd.read_csv(OUTPUT_DIR / "machine_kpis.csv")
    ranking = pd.read_csv(OUTPUT_DIR / "portfolio_ranking.csv")
    evaluations = pd.read_csv(OUTPUT_DIR / "strategy_evaluation.csv")

    assert len(machines) == 10
    assert machines["machine_id"].is_unique
    assert len(ranking) == 10
    assert ranking["portfolio_rank"].tolist() == list(range(1, 11))
    assert set(evaluations["machine_id"]) == set(machines["machine_id"])
    assert (machines["gross_failure_loss_tnd"] >= 0).all()
    print("PASS: KPI engine generated and validated all KPI outputs.")


if __name__ == "__main__":
    main()
