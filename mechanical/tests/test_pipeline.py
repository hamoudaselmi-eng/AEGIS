"""
End-to-end pipeline test: `python src/pipeline.py` runs clean, produces all
processed artifacts, ranking is correctly sorted, and the affordability
check actually BINDS somewhere (it is not a no-op).
"""
import json
import subprocess
import sys

import pandas as pd
import pytest


@pytest.fixture(scope="module")
def pipeline_run(root_dir):
    proc = subprocess.run([sys.executable, str(root_dir / "mechanical" / "pipeline.py")],
                          capture_output=True, text=True, cwd=root_dir)
    assert proc.returncode == 0, f"pipeline failed:\n{proc.stderr}"
    return proc


def test_pipeline_outputs_exist(pipeline_run, root_dir):
    processed = root_dir / "data" / "machinery_processed"
    for f in ("machine_risk_normalized.csv", "portfolio_ranking.csv",
              "financial_kpis.json", "financial_summary.json"):
        assert (processed / f).exists(), f"missing {f}"


def test_ranking_sorted_and_multiplier_applied(pipeline_run, root_dir):
    ranked = pd.read_csv(root_dir / "data" / "machinery_processed" / "portfolio_ranking.csv")
    assert list(ranked["rank"]) == list(range(1, 9))
    costs = ranked["adjusted_expected_cost_usd"].tolist()
    assert costs == sorted(costs, reverse=True), "ranking not sorted descending"
    # bottlenecks got exactly the 2.5x multiplier, others 1.0x
    ratio = ranked["adjusted_expected_cost_usd"] / ranked["expected_cost_usd"]
    assert (ratio[ranked["is_bottleneck"]].round(4) == 2.5).all()
    assert (ratio[~ranked["is_bottleneck"]].round(4) == 1.0).all()


def test_kpis_schema_and_binding_constraint(pipeline_run, root_dir):
    out = json.loads((root_dir / "data" / "machinery_processed" / "financial_kpis.json").read_text())
    assert {"kpis", "rule_parameters", "machines"} <= set(out)
    k = out["kpis"]
    for key in ("cash_runway_months", "credit_headroom_usd", "coverage_gap_usd"):
        assert key in k and k[key] >= 0

    machines = out["machines"]
    assert len(machines) == 8
    all_strategies = {"self_insure", "insure", "replace", "refinance"}
    for m in machines:
        assert {"machine_id", "rank", "expected_cost_usd", "adjusted_expected_cost_usd",
                "replacement_cost_usd", "feasible_strategies", "strategy_notes"} <= set(m)
        assert set(m["feasible_strategies"]) <= all_strategies
        assert set(m["strategy_notes"]) == all_strategies   # every strategy explained

    # THE affordability check must bind: at least one machine loses at least
    # one strategy, and at least one machine keeps all four.
    constrained = [m for m in machines if set(m["feasible_strategies"]) != all_strategies]
    unconstrained = [m for m in machines if set(m["feasible_strategies"]) == all_strategies]
    assert constrained, "affordability check is a no-op — nothing was constrained"
    assert unconstrained, "every machine constrained — thresholds implausibly tight"


def test_final_stdout_summary(pipeline_run):
    assert "PORTFOLIO RANKING" in pipeline_run.stdout
    assert "FEASIBLE FINANCING STRATEGIES" in pipeline_run.stdout
    assert "M008" in pipeline_run.stdout
