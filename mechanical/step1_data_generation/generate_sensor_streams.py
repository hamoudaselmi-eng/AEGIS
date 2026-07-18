"""
generate_sensor_streams.py

Step 1.2 — 180 days of multi-sensor time series per machine, written to
data/raw/sensors/<machine_id>_sensors.csv in long format
(timestamp, sensor, value).

Realism mechanics (each is deliberate and called out inline):

1. Degradation profile per machine story:
       deg(t) in [0, ~1.2] = fraction of the failure-threshold deviation
       reached at time t. flat ~ no trend, linear ~ steady drift,
       accel ~ (t/T)^3 "hockey stick".
2. Random walk on top of the profile: a small cumulative Gaussian walk is
   added to deg(t) so the trend wanders like a real condition indicator
   instead of tracing a formula.
3. AR(1) (Ornstein-Uhlenbeck-style) measurement noise per sensor:
   autocorrelated noise looks like real sensor jitter; white noise looks
   synthetic.
4. Cross-sensor correlation with lag: secondary sensors follow the SAME
   deg(t) curve, attenuated (x0.7) and lagged by a few days — rising
   vibration drags bearing temperature up behind it, which is what a
   physically-coupled machine does.
5. Dropouts: 2–5% of rows per sensor are deleted (missing timestamps, not
   zeros) to mimic real IoT gaps.
6. Glitch spikes: on M005 (vibration) and M008 (bearing temp) a handful of
   physically-implausible one-sample spikes are injected ON PURPOSE.
   Step 2 must survive them (it does, via daily-median resampling +
   rolling median). Spikes are clipped to the sensor's hard physical
   bound, which conveniently looks like a transducer railing at full scale.
7. Sampling frequency differs per sensor type (vibration 15 min,
   temp/current hourly, acoustic 30 min, oil analysis 6 h).
"""
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

try:
    from . import plant_config as cfg
except ImportError:
    import plant_config as cfg

ROOT = Path(__file__).resolve().parents[2]
SENSOR_DIR = ROOT / "data" / "machinery_raw" / "sensors"

SECONDARY_ATTENUATION = 0.7   # secondary sensors see 70% of the primary's degradation
N_GLITCHES = 5                # implausible spikes per glitchy sensor


def _ar1_noise(rng: np.random.Generator, n: int, sigma: float, phi: float = 0.95) -> np.ndarray:
    """AR(1) noise with stationary std `sigma` — autocorrelated like real sensors."""
    eps = rng.normal(0.0, sigma * np.sqrt(1.0 - phi**2), size=n)
    out = np.empty(n)
    out[0] = rng.normal(0.0, sigma)
    for i in range(1, n):
        out[i] = phi * out[i - 1] + eps[i]
    return out


def _degradation_curve(shape: str, end_deg: float, t_days: np.ndarray,
                       total_days: int, rng: np.random.Generator) -> np.ndarray:
    """deg(t): fraction of failure-threshold deviation reached at each timestamp."""
    x = np.clip(t_days / total_days, 0.0, 1.0)
    if shape == "flat":
        base = end_deg * x            # end_deg is tiny for healthy machines
    elif shape == "linear":
        base = end_deg * x
    elif shape == "accel":
        base = end_deg * x**3         # hockey stick: drift rate itself increases
    else:
        raise ValueError(f"unknown shape {shape!r}")
    # Random-walk modulation so the trend wanders (point 2 above). Scaled by
    # sqrt(dt) so different sampling frequencies wander comparably per day.
    dt = np.diff(t_days, prepend=t_days[0])
    # sigma 0.004/sqrt(day): ~0.05 std in deg units over 180 days — visible
    # wander without drowning the story separation between machines.
    walk = np.cumsum(rng.normal(0.0, 0.004, size=len(t_days)) * np.sqrt(np.maximum(dt, 1e-6)))
    return np.clip(base + walk, 0.0, 1.5)


def _one_sensor_series(machine: dict, sensor: str, spec: dict, end_date: date,
                       rng: np.random.Generator) -> pd.DataFrame:
    freq_min = cfg.SENSOR_FREQ_MIN[sensor]
    total_days = cfg.SENSOR_DAYS
    n = int(total_days * 24 * 60 / freq_min)
    idx = pd.date_range(end=pd.Timestamp(end_date), periods=n, freq=f"{freq_min}min")
    t_days = (idx - idx[0]) / pd.Timedelta(days=1)
    t_days = np.asarray(t_days, dtype=float)

    # Degradation, lagged + attenuated for secondary sensors (point 4)
    lag = spec.get("lag_days", 0) if spec["role"] == "secondary" else 0
    atten = 1.0 if spec["role"] == "primary" else SECONDARY_ATTENUATION
    deg = _degradation_curve(machine["shape"], machine["end_deg"],
                             np.maximum(t_days - lag, 0.0), total_days, rng) * atten

    # value = baseline * (1 + deg * threshold_deviation + AR(1) noise)
    baseline = spec["baseline"]
    rel = deg * machine["failure_threshold_deviation"] + _ar1_noise(rng, n, spec["noise"])
    values = baseline * (1.0 + rel)

    # Glitch spikes (point 6) — deliberate, Step 2 must be robust to these
    if machine.get("glitch_sensor") == sensor:
        spike_idx = rng.choice(n, size=N_GLITCHES, replace=False)
        values[spike_idx] *= rng.uniform(4.0, 7.0, size=N_GLITCHES)

    lo, hi = cfg.PHYS_BOUNDS[sensor]
    values = np.clip(values, lo, hi)

    df = pd.DataFrame({"timestamp": idx, "sensor": sensor, "value": np.round(values, 3)})

    # Dropouts (point 5): delete rows, don't zero them
    drop_rate = rng.uniform(0.02, 0.05)
    keep = rng.random(n) >= drop_rate
    return df[keep]


def generate(sensor_dir: Path = SENSOR_DIR, end_date: date | None = None) -> None:
    sensor_dir.mkdir(parents=True, exist_ok=True)
    end_date = end_date or (date.today() - timedelta(days=1))
    for i, machine in enumerate(cfg.MACHINES):
        rng = np.random.default_rng(cfg.GLOBAL_SEED + 100 + i)
        frames = [
            _one_sensor_series(machine, sensor, spec, end_date, rng)
            for sensor, spec in machine["sensors"].items()
        ]
        df = pd.concat(frames).sort_values(["sensor", "timestamp"])
        out = sensor_dir / f"{machine['machine_id']}_sensors.csv"
        df.to_csv(out, index=False)
        print(f"[step1] wrote {out} ({len(df)} rows, {df['sensor'].nunique()} sensors, "
              f"story={machine['story']})")


if __name__ == "__main__":
    generate()
