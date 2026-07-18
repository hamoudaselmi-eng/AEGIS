"""
generate_maintenance_logs.py

Step 1.3 — historical work orders per machine -> data/raw/maintenance_logs.csv

Consistency rules (tie back to plant_config stories):
- Every machine gets 1-2 preventive work orders per year-ish of life,
  capped to 3-8 total entries.
- Machines whose sensor story is risky (accelerating/critical, plus the
  slowly-degrading boiler) get 2-3 CORRECTIVE work orders clustered in the
  last 12 months — a maintenance history that foreshadows the sensor trend.
- Corrective cost ~ 0.4-1.2x the machine's typical_repair_cost_usd;
  preventive work is cheap ($600-$3,000).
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
RAW_DIR = ROOT / "data" / "machinery_raw"

TECHNICIANS = ["J. Okafor", "M. Reyes", "T. Nguyen", "S. Patel", "R. Kowalski", "D. Fontaine"]

PREVENTIVE_DESC = {
    "cnc_lathe": ["Spindle alignment check and way lubrication", "Turret indexing calibration"],
    "hydraulic_stamping_press": ["Hydraulic fluid and filter change", "Ram gib adjustment and slide lube"],
    "conveyor_system": ["Belt tracking adjustment and roller lube", "Drive chain tension check"],
    "injection_molder": ["Barrel/screw inspection and platen lube", "Hydraulic oil analysis and top-up"],
    "industrial_air_compressor": ["Air/oil separator and filter service", "Valve plate inspection"],
    "robotic_welding_cell": ["TCP recalibration and cable dress check", "Wire feeder and liner replacement"],
    "boiler": ["Annual inspection: tubes, refractory, safety valves", "Burner tune-up and combustion analysis"],
    "centrifugal_pump": ["Mechanical seal inspection and coupling alignment", "Impeller clearance check"],
}
CORRECTIVE_DESC = {
    "cnc_lathe": ["Replaced worn spindle bearing", "Repaired chuck actuator leak"],
    "hydraulic_stamping_press": ["Replaced cracked hydraulic hose under load", "Rebuilt main cylinder seals after pressure loss"],
    "conveyor_system": ["Replaced seized idler roller", "Spliced torn belt section"],
    "injection_molder": ["Replaced check ring after short shots", "Repaired heater band failure on zone 3"],
    "industrial_air_compressor": ["Replaced failing airend bearing (high vibration)", "Repaired unloader valve fault"],
    "robotic_welding_cell": ["Replaced axis-3 servo motor after fault codes", "Repaired torch collision damage"],
    "boiler": ["Plugged leaking fire tube", "Replaced feedwater regulator after low-water trips"],
    "centrifugal_pump": ["Replaced degraded bearing and mechanical seal (high vibration)", "Corrected shaft misalignment after coupling wear"],
}
RISKY_STORIES = {"accelerating", "critical"}


def generate(raw_dir: Path = RAW_DIR, today: date | None = None) -> pd.DataFrame:
    raw_dir.mkdir(parents=True, exist_ok=True)
    today = today or date.today()
    rng = np.random.default_rng(cfg.GLOBAL_SEED + 500)
    rows = []
    for m in cfg.MACHINES:
        install = date.fromisoformat(m["install_date"])
        life_days = (today - install).days
        risky = m["story"] in RISKY_STORIES or m["machine_id"] == "M007"

        n_prev = int(np.clip(rng.integers(3, 6), 3, 8))
        n_corr = int(rng.integers(2, 4)) if risky else int(rng.integers(0, 2))
        n_prev = min(n_prev, 8 - n_corr)

        # Preventive: spread across the machine's whole life
        for _ in range(n_prev):
            d = install + timedelta(days=int(rng.uniform(90, max(life_days - 30, 120))))
            rows.append(dict(
                machine_id=m["machine_id"], date=min(d, today - timedelta(days=7)).isoformat(),
                type="preventive",
                description=str(rng.choice(PREVENTIVE_DESC[m["machine_type"]])),
                cost_usd=round(float(rng.uniform(600, 3000)), 2),
                duration_hours=round(float(rng.uniform(2, 8)), 1),
                technician=str(rng.choice(TECHNICIANS)),
            ))
        # Corrective: risky machines cluster in the last 12 months
        for _ in range(n_corr):
            back = int(rng.uniform(20, 365)) if risky else int(rng.uniform(200, min(life_days - 30, 1500)))
            d = today - timedelta(days=back)
            rows.append(dict(
                machine_id=m["machine_id"], date=d.isoformat(),
                type="corrective",
                description=str(rng.choice(CORRECTIVE_DESC[m["machine_type"]])),
                cost_usd=round(float(m["typical_repair_cost_usd"] * rng.uniform(0.4, 1.2)), 2),
                duration_hours=round(float(m["typical_failure_downtime_hours"] * rng.uniform(0.3, 0.9)), 1),
                technician=str(rng.choice(TECHNICIANS)),
            ))
    df = pd.DataFrame(rows).sort_values(["machine_id", "date"]).reset_index(drop=True)
    out = raw_dir / "maintenance_logs.csv"
    df.to_csv(out, index=False)
    print(f"[step1] wrote {out} ({len(df)} work orders)")
    return df


if __name__ == "__main__":
    generate()
