"""Generate site/site_data.js from the real outputs of both compartments.

The static demo page (site/index.html) is 100% offline — it reads one file,
site_data.js, which this script rebuilds from:

  data/machinery_raw + data/machinery_processed   (telemetry fleet, USD)
  data/financial_processed                        (document case, TND)
  decision_agent/output/decision_report.md    (latest Qwen report, if any)

Run after the pipelines:
    python site/build_site_data.py
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

import pandas as pd

REPO = Path(__file__).resolve().parents[1]
RFA_RAW = REPO / "data" / "machinery_raw"
RFA_PROC = REPO / "data" / "machinery_processed"
FIN = REPO / "data" / "financial_processed"
REPORT = REPO / "decision_agent" / "output" / "decision_report.md"
OUT = Path(__file__).resolve().parent / "site_data.js"

# Carthage (documents) asset -> Meridian (telemetry) machine with the same role
OVERLAY_MAP = {
    "M-001": "M001",  # CNC machining center      <-> cnc_lathe
    "M-002": "M002",  # hydraulic forming press   <-> hydraulic_stamping_press
    "M-003": "M005",  # central air compressor    <-> industrial_air_compressor
    "M-004": "M003",  # main conveyor drive       <-> conveyor_system
    "M-005": "M004",  # injection molding machine <-> injection_molder
    "M-006": "M006",  # welding robot cell        <-> robotic_welding_cell
    "M-009": "M007",  # steam boiler              <-> boiler
}
DISAGREE_THRESHOLD = 0.25
MAX_POINTS = 120


def deviation_series(machine_id: str, primary_sensor: str,
                     raw_dir: Path = RFA_RAW) -> list[float]:
    """Daily-median relative deviation of the primary sensor from its own
    14-day baseline — same robust recipe as step 2, simplified for display."""
    path = raw_dir / "sensors" / f"{machine_id}_sensors.csv"
    df = pd.read_csv(path, parse_dates=["timestamp"])
    df = df[df["sensor"] == primary_sensor]
    daily = (df.set_index("timestamp")["value"]
               .resample("D").median().interpolate(limit=3))
    daily = daily.rolling(3, center=True, min_periods=1).median()
    baseline = daily.iloc[:14].median()
    dev = ((daily - baseline) / abs(baseline)).clip(lower=0.0)
    values = dev.round(4).tolist()
    if len(values) > MAX_POINTS:  # downsample evenly for a light page
        step = len(values) / MAX_POINTS
        values = [values[int(i * step)] for i in range(MAX_POINTS)]
    return values


def story(health: float) -> str:
    if health >= 0.95:
        return "critical"
    if health >= 0.55:
        return "accelerating"
    if health >= 0.30:
        return "slow"
    return "healthy"


def build(fin_dir: Path = FIN,
          rfa_raw: Path = RFA_RAW,
          rfa_proc: Path = RFA_PROC) -> dict:
    registry = pd.read_csv(rfa_raw / "machine_registry.csv").set_index("machine_id")
    risk = pd.read_csv(rfa_proc / "machine_risk_normalized.csv").set_index("machine_id")
    ranking = pd.read_csv(rfa_proc / "portfolio_ranking.csv")

    sensors = []
    for mid, reg in registry.iterrows():
        r = risk.loc[mid]
        sensors.append({
            "machine_id": mid,
            "machine_type": reg["machine_type"],
            "manufacturer": reg["manufacturer"],
            "is_bottleneck": bool(reg["is_bottleneck"]),
            "threshold": float(reg["failure_threshold_deviation"]),
            "health_index": float(r["health_index"]),
            "p_failure_90d": float(r["p_failure_90d"]),
            "rul_days": float(r["rul_days"]),
            "expected_cost_usd": float(r["expected_cost_usd"]),
            "story": story(float(r["health_index"])),
            "deviation": deviation_series(mid, reg["primary_sensor"], rfa_raw),
        })
    sensors.sort(key=lambda s: -s["health_index"])

    telemetry_ranking = [{
        "rank": int(row["rank"]),
        "machine_id": row["machine_id"],
        "machine_type": row["machine_type"],
        "is_bottleneck": bool(row["is_bottleneck"]),
        "adjusted_expected_cost_usd": float(row["adjusted_expected_cost_usd"]),
        "p_failure_90d": float(row["p_failure_90d"]),
        "rul_days": float(row["rul_days"]),
    } for _, row in ranking.iterrows()]

    kpis = json.loads((fin_dir / "financial_kpis.json").read_text(encoding="utf-8"))
    summary = json.loads((fin_dir / "financial_summary.json").read_text(encoding="utf-8"))
    mk = pd.read_csv(fin_dir / "machine_kpis.csv")
    strat = pd.read_csv(fin_dir / "strategy_evaluation.csv")

    strategies = [{
        "machine_id": row["machine_id"],
        "strategy_type": row["strategy_type"],
        "expected_total_cost_tnd": float(row["expected_total_cost_tnd"]),
        "feasible": row["feasible"],
        "feasibility_reason": row.get("feasibility_reason", ""),
    } for _, row in strat.iterrows()]

    sensor_p = {s["machine_id"]: s["p_failure_90d"] for s in sensors}

    mk = mk.sort_values("risk_priority_score_tnd", ascending=False).reset_index(drop=True)
    decisions, plan_cost, plan_savings = [], 0.0, 0.0
    for i, row in mk.iterrows():
        mid = row["machine_id"]
        rows = strat[strat["machine_id"] == mid]
        chosen_type = row["recommended_strategy"]
        chosen_row = rows[rows["strategy_type"] == chosen_type]
        savings = float(chosen_row["savings_vs_self_insure_tnd"].iloc[0]) if len(chosen_row) else 0.0
        rejected = [{"strategy_type": r["strategy_type"],
                     "reason": r["feasibility_reason"]}
                    for _, r in rows[rows["feasible"] != "Yes"].iterrows()]

        overlay = None
        urgent = False
        if mid in OVERLAY_MAP and OVERLAY_MAP[mid] in sensor_p:
            tele = OVERLAY_MAP[mid]
            sp = float(sensor_p[tele])
            dp = float(row["failure_probability_90d"])
            overlay = {"telemetry_machine_id": tele,
                       "sensor_p_failure_90d": sp,
                       "document_p_failure_90d": dp,
                       "disagreement": round(sp - dp, 3)}
            urgent = abs(sp - dp) >= DISAGREE_THRESHOLD

        cost = float(row["recommended_expected_cost_90d_tnd"])
        plan_cost += cost
        plan_savings += max(savings, 0.0)
        decisions.append({
            "rank": i + 1,
            "machine_id": mid,
            "machine_name": row["machine_name"],
            "document_p_failure_90d": float(row["failure_probability_90d"]),
            "condition_score": float(row["condition_score_0_100"]),
            "chosen": {"strategy_type": chosen_type,
                       "expected_cost_90d_tnd": cost,
                       "funding_method": row.get("recommended_funding_method") or ""},
            "savings_vs_self_insure_tnd": savings,
            "rejected_infeasible": rejected,
            "plain_english_explanation": (
                f"{row['recommendation_reason']}. 90-day expected cost "
                f"{cost:,.0f} TND with P(failure) {row['failure_probability_90d']:.0%} "
                f"and condition score {row['condition_score_0_100']:.0f}/100."),
            "sensor_overlay": overlay,
            "urgent_review": bool(urgent),
        })

    mapped = set(OVERLAY_MAP.values())
    telemetry_only = [{
        "machine_id": s["machine_id"],
        "p_failure_90d": s["p_failure_90d"],
        "rul_days": s["rul_days"],
        "note": ("No matching asset in the document register — telemetry flags it "
                 "anyway. This is the blind spot a paper-only process misses."),
    } for s in sensors if s["machine_id"] not in mapped and s["p_failure_90d"] >= 0.5]

    report_md = REPORT.read_text(encoding="utf-8") if REPORT.exists() else None

    return {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "sensors": sensors,
        "telemetry_ranking": telemetry_ranking,
        "kpis": kpis,
        "summary": summary,
        "machine_count_docs": int(mk["machine_id"].nunique()),
        "strategies": strategies,
        "decisions": {
            "decisions": decisions,
            "telemetry_only_alerts": telemetry_only,
            "portfolio_totals": {
                "plan_cost_90d_tnd": round(plan_cost, 2),
                "plan_savings_90d_tnd": round(plan_savings, 2),
            },
        },
        "qwen_report_md": report_md,
    }


def write_js(data: dict, out: Path = OUT) -> Path:
    out.write_text("window.SITE_DATA = " + json.dumps(data) + ";",
                   encoding="utf-8")
    return out


if __name__ == "__main__":
    data = build()
    write_js(data)
    n = OUT.stat().st_size / 1024
    print(f"wrote {OUT}  ({n:.0f} KB)")
    print(f"  telemetry machines : {len(data['sensors'])}")
    print(f"  document decisions : {len(data['decisions']['decisions'])}")
    print(f"  urgent escalations : "
          f"{sum(d['urgent_review'] for d in data['decisions']['decisions'])}"
          f" + {len(data['decisions']['telemetry_only_alerts'])} telemetry-only")
    print(f"  qwen report        : {'embedded' if data['qwen_report_md'] else 'not found (run decision_agent first)'}")
