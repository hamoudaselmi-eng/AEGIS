"""
Sanity checks on generated raw data (Step 1 quality bar):
- no NaNs in required fields
- no negative costs / cash, no future dates
- sensor values within physically plausible bounds
- visible spread: >=1 machine clearly urgent, >=1 clearly healthy
- realism dirt actually present: dropouts and glitch spikes exist
"""
import json
from datetime import date

import pandas as pd

from step1_data_generation import plant_config as cfg

TODAY = pd.Timestamp(date.today())


def _registry(raw_dir):
    return pd.read_csv(raw_dir / "machine_registry.csv")


def test_registry_complete_and_sane(raw_dir):
    reg = _registry(raw_dir)
    assert len(reg) == 8
    assert not reg.isna().any().any(), "registry contains nulls"
    for col in ("replacement_cost_usd", "typical_repair_cost_usd",
                "rated_downtime_cost_per_hour_usd", "typical_failure_downtime_hours",
                "failure_threshold_deviation", "expected_lifespan_years"):
        assert (reg[col] > 0).all(), f"non-positive values in {col}"
    for col in ("install_date", "last_major_maintenance_date"):
        assert (pd.to_datetime(reg[col]) <= TODAY).all(), f"future dates in {col}"
    n_bottleneck = reg["is_bottleneck"].sum()
    assert 2 <= n_bottleneck <= 3, f"expected 2-3 bottlenecks, got {n_bottleneck}"


def test_sensor_streams_bounds_and_gaps(raw_dir):
    for m in cfg.MACHINES:
        df = pd.read_csv(raw_dir / "sensors" / f"{m['machine_id']}_sensors.csv",
                         parse_dates=["timestamp"])
        assert not df["value"].isna().any()
        assert (df["timestamp"] <= TODAY + pd.Timedelta(days=1)).all()
        for sensor, grp in df.groupby("sensor"):
            lo, hi = cfg.PHYS_BOUNDS[sensor]
            assert grp["value"].between(lo, hi).all(), \
                f"{m['machine_id']}/{sensor} escapes physical bounds"
            # dropouts: expected row count minus actual should be 1-8%
            freq = cfg.SENSOR_FREQ_MIN[sensor]
            expected_n = cfg.SENSOR_DAYS * 24 * 60 / freq
            missing = 1 - len(grp) / expected_n
            assert 0.01 < missing < 0.08, \
                f"{m['machine_id']}/{sensor} dropout rate {missing:.1%} not realistic"


def test_glitch_spikes_present(raw_dir):
    """The deliberate sensor glitches must exist (Step 2 robustness depends on them)."""
    for mid, sensor in [("M005", "vibration_rms_mm_s"), ("M008", "bearing_temp_c")]:
        df = pd.read_csv(raw_dir / "sensors" / f"{mid}_sensors.csv")
        v = df[df["sensor"] == sensor]["value"]
        # Spikes are rare (~5 samples) so the 99.5th percentile is still a
        # normal reading; the max must sit far above it. (Median-based checks
        # fail for temperature, whose spikes clip at the physical bound.)
        assert v.max() > 1.5 * v.quantile(0.995), \
            f"expected glitch spikes on {mid}/{sensor}"


def test_visible_health_spread(raw_dir):
    """At least one machine clearly urgent, at least one clearly healthy."""
    reg = _registry(raw_dir)
    ratios = {}
    for _, m in reg.iterrows():
        df = pd.read_csv(raw_dir / "sensors" / f"{m.machine_id}_sensors.csv",
                         parse_dates=["timestamp"])
        s = df[df["sensor"] == m.primary_sensor].set_index("timestamp")["value"]
        daily = s.resample("D").median()
        ratios[m.machine_id] = daily.iloc[-7:].median() / daily.iloc[:14].median()
    assert max(ratios.values()) > 1.35, f"no machine looks urgent: {ratios}"
    assert min(ratios.values()) < 1.05, f"no machine looks healthy: {ratios}"


def test_maintenance_logs_sane(raw_dir):
    ml = pd.read_csv(raw_dir / "maintenance_logs.csv")
    assert not ml.isna().any().any()
    assert (ml["cost_usd"] > 0).all()
    assert (ml["duration_hours"] > 0).all()
    assert (pd.to_datetime(ml["date"]) <= TODAY).all()
    counts = ml.groupby("machine_id").size()
    assert set(counts.index) == set(cfg.MACHINE_IDS)
    assert counts.between(3, 8).all(), f"entries per machine outside 3-8: {counts.to_dict()}"
    assert set(ml["type"]) == {"preventive", "corrective"}


def test_financials_internally_consistent(raw_dir):
    fs = json.loads((raw_dir / "financial_statements.json").read_text())
    months = fs["months"]
    assert len(months) == 12
    for r in months:
        assert r["gross_profit"] == r["revenue"] - r["cogs"]
        assert r["opex_total"] == sum(r["opex"].values())
        assert r["ebitda"] == r["gross_profit"] - r["opex_total"]
        assert r["cash_and_equivalents"] > 0
        assert r["revenue"] > 0 and r["cogs"] > 0
    # insurance opex ties to the policy premium
    policy = json.loads((raw_dir / "insurance_policies.json").read_text())["policies"][0]
    assert months[0]["opex"]["insurance"] * 12 == policy["annual_premium_usd"]
    assert len(policy["named_exclusions"]) >= 2
    # credit facility sane
    credit = json.loads((raw_dir / "credit_facility.json").read_text())
    assert 0 < credit["drawn_usd"] < credit["limit_usd"]
    # cash is a plausible fraction of monthly opex (1-6 months): the
    # affordability check must be able to bind without implying insolvency
    opex3 = sum(r["opex_total"] for r in months[-3:]) / 3
    runway = months[-1]["cash_and_equivalents"] / opex3
    assert 1.0 < runway < 6.0, f"cash runway {runway:.1f} months not in believable band"
