"""
Step 2 tests: risk normalization is robust to the injected dirt and
produces a believable spread; financial normalization is well-typed.
"""
import numpy as np
import pandas as pd
import pytest

from step2_normalization import risk_normalization as rn
from step2_normalization import financial_normalization as fn


@pytest.fixture(scope="module")
def risk_df(raw_dir, root_dir):
    return rn.run(raw_dir, root_dir / "data" / "machinery_processed")


def test_output_schema_and_ranges(risk_df):
    assert list(risk_df.columns) == ["machine_id", "health_index",
                                     "p_failure_90d", "rul_days", "expected_cost_usd"]
    assert len(risk_df) == 8
    assert not risk_df.isna().any().any()
    assert risk_df["health_index"].between(0, 1.5).all()
    assert risk_df["p_failure_90d"].between(0, 1).all()
    assert (risk_df["rul_days"] >= 0).all()
    assert (risk_df["expected_cost_usd"] >= 0).all()
    assert np.isfinite(risk_df["rul_days"]).all(), "inf RUL must be capped"


def test_spread_hero_vs_healthy(risk_df):
    """The critical machine (M008) must be visibly urgent; healthy ones visibly fine."""
    hero = risk_df.set_index("machine_id").loc["M008"]
    assert hero["health_index"] >= 0.95, "hero machine should be at/past threshold"
    assert hero["p_failure_90d"] >= 0.9
    assert hero["rul_days"] <= 30
    healthy = risk_df.set_index("machine_id").loc[["M001", "M003"]]
    assert (healthy["health_index"] <= 0.25).all()
    assert (healthy["p_failure_90d"] <= 0.10).all()
    # expected cost spread across the fleet: top should dwarf bottom
    assert risk_df["expected_cost_usd"].max() > 100 * risk_df["expected_cost_usd"].min()


def test_robust_to_glitch_spikes(raw_dir):
    """
    M005 carries deliberate implausible vibration spikes (up to ~7x). If the
    loader weren't robust, health index would rail at the 1.5 clip. Its true
    story ends around deg~0.72, so the cleaned H must land near that.
    """
    reg = pd.read_csv(raw_dir / "machine_registry.csv").set_index("machine_id")
    hist = rn.load_deviation_history(raw_dir / "sensors" / "M005_sensors.csv",
                                     reg.loc["M005", "primary_sensor"])
    h = rn.compute_health_index(hist, reg.loc["M005", "failure_threshold_deviation"])
    assert h["health_index"].iloc[-1] < 1.0, "glitch spikes leaked into health index"
    # daily series must also be smooth: no single-day jump anywhere near spike size
    assert h["deviation"].diff().abs().max() < 0.15


def test_dropout_gaps_do_not_break_loader(raw_dir):
    reg = pd.read_csv(raw_dir / "machine_registry.csv")
    for _, m in reg.iterrows():
        hist = rn.load_deviation_history(
            raw_dir / "sensors" / f"{m.machine_id}_sensors.csv", m.primary_sensor)
        assert len(hist) >= 170          # ~180 days survive despite dropouts
        assert not hist["deviation"].isna().any()


def test_appendix_functions_unchanged_interface():
    """3a/3b depend on these signatures; freeze them."""
    hist = pd.DataFrame({"day": np.arange(30), "deviation": np.linspace(0, 0.3, 30)})
    out = rn.normalize_machine_risk("MX", hist, 0.5, 10, 100, 1000)
    assert set(out) == {"machine_id", "health_index", "p_failure_90d",
                        "rul_days", "expected_cost_usd"}
    assert 0 <= out["p_failure_90d"] <= 1
    # not-degrading series -> inf RUL preserved at function level
    flat = pd.DataFrame({"day": np.arange(30), "deviation": np.full(30, 0.1)})
    assert rn.estimate_rul(flat, 0.5) in (np.inf,) or rn.estimate_rul(flat, 0.5) >= 0


def test_financial_normalization_schema(raw_dir):
    s = fn.normalize_financials(raw_dir)
    expected_keys = {"current_cash_usd", "avg_monthly_opex_usd", "credit_limit_usd",
                     "credit_drawn_usd", "credit_interest_rate_pct", "coverage_limit_usd",
                     "deductible_usd", "annual_premium_usd", "policy_exclusions",
                     "as_of_month"}
    assert expected_keys <= set(s)
    assert s["current_cash_usd"] > 0
    assert s["avg_monthly_opex_usd"] > 0
    assert s["credit_drawn_usd"] <= s["credit_limit_usd"]
