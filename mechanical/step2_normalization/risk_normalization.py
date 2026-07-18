"""
risk_normalization.py

Step 2 of the pipeline ("risk normalization"): turn raw sensor/CV
deviation readings into clean, per-machine risk numbers:

    - P(failure within horizon)
    - RUL (days)
    - Expected Cost ($)

Implements Approach B (condition-based) from the build guide, since
it visibly uses sensor/CV-style data rather than a black-box
historical model -- more convincing for a hackathon demo.

EXTENDED (vs. the original appendix version) to read the real multi-sensor
CSVs produced by Step 1 instead of a mocked deviation series:

- One PRIMARY sensor per machine (the `primary_sensor` column in the
  registry) is used as the canonical degradation signal. Rationale: the
  primary sensor is the archetype's textbook failure signature (vibration
  for rotating equipment, acoustic emission for the press/boiler, motor
  current for conveyor/molder/robot). Secondary sensors corroborate the
  trend but fusing them adds complexity without changing the ranking, so
  we keep the model auditable. Documented in README assumptions.

- Robustness to the dirt Step 1 injects ON PURPOSE:
    * dropouts (missing timestamps)  -> daily resampling + interpolation
    * implausible glitch spikes      -> daily MEDIAN (a one-sample spike
      among ~24-96 samples/day can't move a median) + a 3-day rolling
      median as a second guard.

The five original sub-step functions keep their names and signatures --
Steps 3a/3b depend on this interface.
"""
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = ROOT / "data" / "machinery_raw"
PROCESSED_DIR = ROOT / "data" / "machinery_processed"

BASELINE_DAYS = 14      # first N days of the window define "healthy baseline"
RUL_CAP_DAYS = 3650     # report "not degrading" as a 10-year RUL instead of inf
RUL_LOOKBACK_DAYS = 14


# ---------- Sub-step 1: load the raw signal (replaces the old mock) ----------
def load_deviation_history(sensor_csv: Path, primary_sensor: str,
                            baseline_days: int = BASELINE_DAYS) -> pd.DataFrame:
    """
    Read one machine's long-format sensor CSV and reduce the primary sensor
    to a clean DAILY relative-deviation series.

    deviation(day) = (daily_value - baseline) / baseline
    where baseline = median of the first `baseline_days` days.

    Robustness (deliberate, matched to the dirt injected in Step 1):
    - resample('D').median(): collapses 24-96 raw samples into one robust
      daily point; single-sample glitch spikes cannot move a daily median.
    - interpolate(limit=3): bridges dropout gaps of up to 3 days.
    - rolling 3-day median: second guard against any residual outliers.

    Returns a DataFrame with columns: day, deviation  (matching the shape
    the original appendix code produced).
    """
    df = pd.read_csv(sensor_csv, parse_dates=["timestamp"])
    series = (df[df["sensor"] == primary_sensor]
              .set_index("timestamp")["value"]
              .sort_index())
    if series.empty:
        raise ValueError(f"{sensor_csv} has no rows for sensor {primary_sensor!r}")

    daily = series.resample("D").median()
    daily = daily.interpolate(limit=3)
    daily = daily.rolling(3, center=True, min_periods=1).median()
    daily = daily.dropna()

    baseline = daily.iloc[:baseline_days].median()
    deviation = (daily - baseline) / baseline
    return pd.DataFrame({"day": np.arange(len(daily)), "deviation": deviation.values})


# ---------- Sub-step 2: health index ----------
def compute_health_index(history_df, failure_threshold_deviation):
    """
    Normalize raw deviation readings onto a 0-1 (ish) health index.
    H = current_reading_deviation / failure_threshold_deviation
    """
    history_df = history_df.copy()
    history_df["health_index"] = (
        history_df["deviation"] / failure_threshold_deviation
    ).clip(0, 1.5)  # allow slight overshoot past threshold
    return history_df


# ---------- Sub-step 3: failure probability ----------
def failure_probability(H, H_mid=0.6, k=8):
    """
    Logistic curve: risk stays low until H approaches H_mid, then
    rises sharply. k controls steepness.
    P = 1 / (1 + exp(-k * (H - H_mid)))
    Calibrated as "P(failure within the next 90 days)" -- the horizon is
    implicit in the (H_mid, k) choice, documented in README assumptions.
    """
    return 1 / (1 + np.exp(-k * (H - H_mid)))


# ---------- Sub-step 4: remaining useful life ----------
def estimate_rul(history_df, failure_threshold_deviation,
                 lookback_days=RUL_LOOKBACK_DAYS):
    """
    Fit a line to the most recent `lookback_days` of deviation readings
    and extrapolate to the failure threshold. Returns days until
    threshold is reached (urgency), np.inf if not degrading.
    """
    recent = history_df.tail(lookback_days)
    if len(recent) < 2:
        return np.nan
    slope, _ = np.polyfit(recent["day"], recent["deviation"], 1)
    current_deviation = recent["deviation"].iloc[-1]
    if slope <= 0:
        return np.inf  # not degrading -> no near-term concern
    days_to_threshold = (failure_threshold_deviation - current_deviation) / slope
    return round(max(days_to_threshold, 0), 1)


# ---------- Sub-step 5: expected cost ----------
def expected_cost(p_failure, downtime_hours, cost_per_hour,
                  repair_cost, criticality_multiplier=1.0):
    """
    Expected Cost = P(failure) x (downtime cost + repair cost) x criticality
    This is the single number Step 3a ranks machines by.
    """
    downtime_cost = downtime_hours * cost_per_hour
    total_failure_cost = downtime_cost + repair_cost
    return round(p_failure * total_failure_cost * criticality_multiplier, 2)


# ---------- Full per-machine pipeline ----------
def normalize_machine_risk(machine_id, history_df, failure_threshold_deviation,
                           downtime_hours, cost_per_hour, repair_cost,
                           criticality_multiplier=1.0, H_mid=0.6, k=8):
    """
    Runs all 5 sub-steps for ONE machine: raw history -> clean risk summary.
    Returns a dict matching the build guide's "Outputs" table:
    P(failure), RUL (days), Expected Cost ($).
    """
    health_df = compute_health_index(history_df, failure_threshold_deviation)
    current_H = health_df["health_index"].iloc[-1]
    p_fail = failure_probability(current_H, H_mid=H_mid, k=k)
    rul_days = estimate_rul(health_df, failure_threshold_deviation)
    cost = expected_cost(p_fail, downtime_hours, cost_per_hour,
                         repair_cost, criticality_multiplier)
    return {
        "machine_id": machine_id,
        "health_index": round(current_H, 3),
        "p_failure_90d": round(p_fail, 3),
        "rul_days": rul_days,
        "expected_cost_usd": cost,
    }


# ---------- Batch runner over all Step 1 output ----------
def run(raw_dir: Path = RAW_DIR, processed_dir: Path = PROCESSED_DIR) -> pd.DataFrame:
    """
    Normalize every machine in the registry and write
    data/processed/machine_risk_normalized.csv.

    Note: criticality_multiplier stays 1.0 here -- the bottleneck
    multiplier is Step 3a's job, applied on top of this output.
    """
    processed_dir.mkdir(parents=True, exist_ok=True)
    registry = pd.read_csv(raw_dir / "machine_registry.csv")
    rows = []
    for _, m in registry.iterrows():
        history = load_deviation_history(
            raw_dir / "sensors" / f"{m.machine_id}_sensors.csv", m.primary_sensor)
        result = normalize_machine_risk(
            machine_id=m.machine_id,
            history_df=history,
            failure_threshold_deviation=m.failure_threshold_deviation,
            downtime_hours=m.typical_failure_downtime_hours,
            cost_per_hour=m.rated_downtime_cost_per_hour_usd,
            repair_cost=m.typical_repair_cost_usd,
        )
        # Cap "not degrading" (inf) at a finite, obviously-non-urgent value
        if not np.isfinite(result["rul_days"]) or result["rul_days"] > RUL_CAP_DAYS:
            result["rul_days"] = float(RUL_CAP_DAYS)
        rows.append(result)

    out = pd.DataFrame(rows)
    out_path = processed_dir / "machine_risk_normalized.csv"
    out.to_csv(out_path, index=False)
    print(f"[step2] wrote {out_path}")
    return out


if __name__ == "__main__":
    print(run().to_string(index=False))
