"""
generate_machine_registry.py

Step 1.1 — write data/raw/machine_registry.csv from plant_config.MACHINES.

The registry is the "asset master" a real plant would keep in its CMMS/ERP.
Two columns beyond the build spec are included on purpose and documented in
data_dictionary.md:
    - typical_failure_downtime_hours: needed by the expected-cost formula
      (downtime_hours x cost_per_hour); the spec's rated_downtime_cost_per_hour
      is a rate and needs a duration to become a dollar amount.
    - primary_sensor: tells Step 2 which sensor stream is the canonical
      degradation signal for this archetype.
"""
from pathlib import Path

import pandas as pd

try:
    from . import plant_config
except ImportError:  # allow `python generate_machine_registry.py` directly
    import plant_config

ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = ROOT / "data" / "machinery_raw"

REGISTRY_COLUMNS = [
    "machine_id", "machine_type", "manufacturer", "model",
    "install_date", "expected_lifespan_years", "last_major_maintenance_date",
    "is_bottleneck", "replacement_cost_usd", "typical_repair_cost_usd",
    "rated_downtime_cost_per_hour_usd", "typical_failure_downtime_hours",
    "failure_threshold_deviation", "primary_sensor",
]


def generate(raw_dir: Path = RAW_DIR) -> pd.DataFrame:
    raw_dir.mkdir(parents=True, exist_ok=True)
    rows = [{col: m[col] for col in REGISTRY_COLUMNS} for m in plant_config.MACHINES]
    df = pd.DataFrame(rows, columns=REGISTRY_COLUMNS)
    out = raw_dir / "machine_registry.csv"
    df.to_csv(out, index=False)
    print(f"[step1] wrote {out} ({len(df)} machines)")
    return df


if __name__ == "__main__":
    generate()
