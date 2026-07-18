"""Step 4a — merge the two compartments into a single decision input.

- Machinery compartment (mechanical/): sensor-driven machine risk
  (health index, P(failure, 90d), RUL, expected cost, ranking). USD.
- Financial compartment (Project): document-driven financial capacity
  (cash, opex, credit headroom, insurance portfolio, policy assumptions). TND.

Output: one `decision_input.json` with per-machine risk, re-evaluated
financing-strategy feasibility against the *document-derived* financial
capacity, and portfolio-level figures. This is the exact payload the Qwen
decision head (qwen_agent.py) consumes.

All math is explicit rule-based expected-value arithmetic — no black box.
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[1]
FIN_DIR = REPO_ROOT / "data" / "financial_processed"
MACH_DIR = REPO_ROOT / "data" / "machinery_processed"
OUTPUT_DIR = Path(__file__).resolve().parent / "output"

# Default USD -> TND conversion used when machinery risk (USD) is combined
# with document-derived finances (TND). Editable from the CLI / dashboard.
DEFAULT_USD_TO_LOCAL = 3.1

# Fallback rule parameters (used only if the financial compartment does not
# supply its own policy assumptions).
DEFAULTS = {
    "min_runway_months": 2.0,
    "refinance_equity_fraction": 0.30,
    "indicative_premium_rate": 0.015,
    "insure_expensive_premium_to_exposure": 0.50,
    "max_credit_utilization": 0.80,
}


# --------------------------------------------------------------------------
# Loaders
# --------------------------------------------------------------------------

def load_financial_capacity(fin_dir: Path = FIN_DIR) -> dict[str, Any]:
    """Financial capacity from the document-driven compartment."""
    kpis = json.loads((fin_dir / "financial_kpis.json").read_text(encoding="utf-8"))
    summary = json.loads((fin_dir / "financial_summary.json").read_text(encoding="utf-8"))

    bs = summary["balance_sheet"]
    inc = summary["income_statement_monthly_average"]
    policy = summary.get("risk_financing_policy_assumptions", {})
    credit = kpis.get("credit_portfolio_kpis", {})
    ins = kpis.get("insurance_portfolio_kpis", {})

    cash = float(bs.get("cash_and_cash_equivalents", 0.0))
    monthly_outflow = abs(float(inc.get("average_monthly_operating_cash_outflow", 0.0)))
    limit = float(credit.get("total_credit_limit_tnd", 0.0))
    used = float(credit.get("total_credit_used_tnd", 0.0))
    max_util = float(policy.get("maximum_credit_utilization_ratio",
                                DEFAULTS["max_credit_utilization"]))
    usable_headroom = max(0.0, max_util * limit - used)

    deductible = 0.0
    ins_path = fin_dir / "insurance_policies.csv"
    if ins_path.exists():
        df = pd.read_csv(ins_path)
        col = "deductible_tnd"
        if col in df.columns:
            nonzero = df[df[col] > 0][col]
            if len(nonzero):
                deductible = float(nonzero.median())

    return {
        "company": summary.get("metadata", {}).get("company_name", "the company"),
        "currency": summary.get("metadata", {}).get("currency", "TND"),
        "cash": cash,
        "avg_monthly_operating_outflow": monthly_outflow,
        "cash_runway_months": round(cash / monthly_outflow, 2) if monthly_outflow else None,
        "credit_limit": limit,
        "credit_used": used,
        "credit_headroom_raw": float(credit.get("total_credit_headroom_tnd", limit - used)),
        "usable_credit_headroom": round(usable_headroom, 2),
        "max_credit_utilization": max_util,
        "insurance_total_annual_premium": float(ins.get("total_annual_premium_tnd", 0.0)),
        "insurance_total_coverage_limit": float(ins.get("total_coverage_limit_tnd", 0.0)),
        "median_deductible": deductible,
        "min_runway_months": float(policy.get("minimum_cash_reserve_months",
                                              DEFAULTS["min_runway_months"])),
        "interest_coverage_ratio": kpis.get("cash_flow_and_debt_kpis", {})
                                       .get("interest_coverage_ratio"),
        "debt_to_equity_ratio": kpis.get("cash_flow_and_debt_kpis", {})
                                    .get("debt_to_equity_ratio"),
        "ebitda_margin": kpis.get("profitability_and_cost_kpis", {}).get("ebitda_margin"),
    }


def load_machinery_risk_sensor(mach_dir: Path = MACH_DIR,
                               fx: float = DEFAULT_USD_TO_LOCAL) -> list[dict[str, Any]]:
    """Sensor-driven machine risk from the machinery compartment (USD -> local)."""
    ranking = pd.read_csv(mach_dir / "portfolio_ranking.csv")
    machines: list[dict[str, Any]] = []

    replacement: dict[str, float] = {}
    kpi_path = mach_dir / "financial_kpis.json"
    if kpi_path.exists():
        for m in json.loads(kpi_path.read_text(encoding="utf-8")).get("machines", []):
            replacement[m["machine_id"]] = float(m.get("replacement_cost_usd", 0.0))
    else:
        registry_path = mach_dir.parent / "raw" / "machine_registry.csv"  # uploaded layout
        if not registry_path.exists():
            registry_path = mach_dir.parent / "machinery_raw" / "machine_registry.csv"  # repo layout
        if registry_path.exists():
            reg = pd.read_csv(registry_path)
            if "replacement_cost_usd" in reg.columns:
                replacement = dict(zip(reg["machine_id"],
                                       reg["replacement_cost_usd"].astype(float)))

    health: dict[str, float] = {}
    risk_path = mach_dir / "machine_risk_normalized.csv"
    if risk_path.exists():
        risk_df = pd.read_csv(risk_path)
        hcol = next((c for c in risk_df.columns if "health" in c.lower()), None)
        if hcol:
            health = dict(zip(risk_df["machine_id"], risk_df[hcol]))

    for _, row in ranking.iterrows():
        mid = row["machine_id"]
        machines.append({
            "machine_id": mid,
            "machine_name": str(row.get("machine_type", mid)).replace("_", " "),
            "source": "sensor_pipeline",
            "rank": int(row["rank"]),
            "is_bottleneck": bool(row.get("is_bottleneck", False)),
            "health_index": round(float(health.get(mid)), 3) if mid in health else None,
            "p_failure_90d": float(row["p_failure_90d"]),
            "rul_days": float(row["rul_days"]),
            "expected_cost": round(float(row["expected_cost_usd"]) * fx, 2),
            "adjusted_expected_cost": round(float(row["adjusted_expected_cost_usd"]) * fx, 2),
            "replacement_cost": round(replacement.get(mid, 0.0) * fx, 2),
        })
    return machines


def load_machinery_risk_documents(fin_dir: Path = FIN_DIR) -> list[dict[str, Any]]:
    """Document-driven machine risk from the financial compartment (already local ccy)."""
    df = pd.read_csv(fin_dir / "machine_kpis.csv")
    df = df.sort_values("risk_priority_score_tnd", ascending=False).reset_index(drop=True)
    machines = []
    for i, row in df.iterrows():
        machines.append({
            "machine_id": row["machine_id"],
            "machine_name": row.get("machine_name", row["machine_id"]),
            "source": "document_pipeline",
            "rank": i + 1,
            "is_bottleneck": float(row.get("criticality_1_5", 0)) >= 5,
            "health_index": None,
            "condition_score_0_100": float(row.get("condition_score_0_100"))
                if pd.notna(row.get("condition_score_0_100")) else None,
            "p_failure_90d": float(row["failure_probability_90d"]),
            "rul_days": round(float(row["remaining_useful_life_months"]) * 30.44, 1)
                if pd.notna(row.get("remaining_useful_life_months")) else None,
            "expected_cost": float(row["expected_gross_loss_90d_tnd"]),
            "adjusted_expected_cost": float(row["risk_priority_score_tnd"])
                if pd.notna(row.get("risk_priority_score_tnd"))
                else float(row["expected_gross_loss_90d_tnd"]),
            "replacement_cost": float(row.get("replacement_cash_requirement_tnd", 0.0)),
        })
    return machines


# --------------------------------------------------------------------------
# Strategy evaluation (the actual "merge": machinery risk x document finances)
# --------------------------------------------------------------------------

def classify_risk(p_fail: float, rul_days: float | None) -> str:
    rul = rul_days if rul_days is not None else 9999
    if p_fail >= 0.5 or rul <= 30:
        return "critical"
    if p_fail >= 0.25 or rul <= 90:
        return "elevated"
    if p_fail >= 0.10:
        return "moderate"
    return "low"


def evaluate_strategies(machine: dict[str, Any], cap: dict[str, Any]) -> dict[str, Any]:
    exposure = machine["adjusted_expected_cost"]
    replacement = machine["replacement_cost"]
    cash = cap["cash"]
    opex = cap["avg_monthly_operating_outflow"]
    headroom = cap["usable_credit_headroom"]
    min_runway = cap["min_runway_months"]
    deductible = cap["median_deductible"]
    ccy = cap["currency"]

    strategies: dict[str, dict[str, Any]] = {}

    runway_after = (cash - exposure) / opex if opex else 0.0
    ok = runway_after >= min_runway
    strategies["self_insure"] = {
        "feasible": ok,
        "note": (f"{'feasible' if ok else 'NOT feasible'}: reserving "
                 f"{exposure:,.0f} {ccy} leaves {max(runway_after, 0):.2f} months runway "
                 f"(minimum {min_runway:.2f})"),
    }

    premium = DEFAULTS["indicative_premium_rate"] * replacement
    expensive = exposure > 0 and premium > DEFAULTS["insure_expensive_premium_to_exposure"] * exposure
    low_value = exposure < deductible
    note = (f"indicative premium {premium:,.0f} {ccy}/yr vs expected exposure "
            f"{exposure:,.0f} {ccy}")
    if low_value:
        note = (f"available but LOW VALUE: exposure {exposure:,.0f} {ccy} is below the "
                f"typical deductible {deductible:,.0f} {ccy}")
    elif expensive:
        note = "available but EXPENSIVE: " + note
    else:
        note = "feasible: " + note
    strategies["insure"] = {"feasible": True, "expensive": expensive,
                            "low_value": low_value, "indicative_premium": round(premium, 2),
                            "note": note}

    ok = replacement > 0 and replacement <= headroom
    strategies["replace"] = {
        "feasible": ok,
        "note": (f"{'feasible' if ok else 'NOT feasible'}: replacement "
                 f"{replacement:,.0f} {ccy} vs usable credit headroom {headroom:,.0f} {ccy}"),
    }

    equity = DEFAULTS["refinance_equity_fraction"] * replacement
    ok = replacement > 0 and equity <= headroom
    strategies["refinance"] = {
        "feasible": ok,
        "note": (f"{'feasible' if ok else 'NOT feasible'}: needs {equity:,.0f} {ccy} "
                 f"({DEFAULTS['refinance_equity_fraction']:.0%} of asset) of "
                 f"{headroom:,.0f} {ccy} headroom"),
    }
    return strategies


def recommend(machine: dict[str, Any], strategies: dict[str, Any]) -> tuple[str, str]:
    """Rule-based baseline recommendation (the LLM head may override with reasons)."""
    p = machine["p_failure_90d"]
    rul = machine.get("rul_days")
    rul = 9999 if rul is None else rul  # careful: RUL 0.0 is valid and urgent
    ins = strategies["insure"]

    if ins["low_value"] and strategies["self_insure"]["feasible"]:
        return "self_insure", "exposure below deductible; cheapest to retain the risk"
    if (p >= 0.6 and rul <= 30 and machine.get("is_bottleneck")
            and strategies["replace"]["feasible"]
            and machine["replacement_cost"] < machine["adjusted_expected_cost"]):
        return "replace", ("imminent failure of a bottleneck machine and replacement is "
                           "cheaper than the expected loss")
    if ins["feasible"] and not ins["low_value"] and not ins["expensive"]:
        return "insure", "transfers a large exposure for a small certain premium"
    if strategies["refinance"]["feasible"] and p >= 0.5:
        return "refinance", "spreads the cost of renewal without exhausting liquidity"
    if strategies["self_insure"]["feasible"]:
        return "self_insure", "affordable to retain within the liquidity policy"
    if ins["feasible"]:
        return "insure", "only remaining executable option despite its cost profile"
    return "escalate", "no strategy is feasible within current financial constraints"


# --------------------------------------------------------------------------
# Build
# --------------------------------------------------------------------------

def build(fin_dir: Path = FIN_DIR,
          mach_dir: Path = MACH_DIR,
          machinery_source: str = "sensor",
          usd_to_local: float = DEFAULT_USD_TO_LOCAL) -> dict[str, Any]:
    capacity = load_financial_capacity(fin_dir)
    if machinery_source == "documents":
        machines = load_machinery_risk_documents(fin_dir)
        fx_note = "machine figures already in local currency"
    else:
        machines = load_machinery_risk_sensor(mach_dir, fx=usd_to_local)
        fx_note = f"machinery USD figures converted at 1 USD = {usd_to_local} {capacity['currency']}"

    for m in machines:
        m["risk_level"] = classify_risk(m["p_failure_90d"], m.get("rul_days"))
        m["strategies"] = evaluate_strategies(m, capacity)
        m["baseline_recommendation"], m["baseline_reason"] = recommend(m, m["strategies"])

    total_exposure = round(sum(m["adjusted_expected_cost"] for m in machines), 2)
    coverage_limit = capacity["insurance_total_coverage_limit"]
    top = machines[0] if machines else None

    return {
        "meta": {
            "generated_at": datetime.now().isoformat(timespec="seconds"),
            "machinery_source": machinery_source,
            "currency": capacity["currency"],
            "fx_note": fx_note,
            "human_approval_required": True,
        },
        "financial_capacity": capacity,
        "machines": machines,
        "portfolio": {
            "machine_count": len(machines),
            "total_adjusted_expected_cost": total_exposure,
            "insurance_coverage_limit": coverage_limit,
            "coverage_gap": round(max(0.0, total_exposure - coverage_limit), 2),
            "top_risk_machine": top["machine_id"] if top else None,
            "critical_machines": [m["machine_id"] for m in machines
                                  if m["risk_level"] == "critical"],
        },
    }


def save(decision_input: dict[str, Any], path: Path | None = None) -> Path:
    path = path or (OUTPUT_DIR / "decision_input.json")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(decision_input, indent=2), encoding="utf-8")
    return path


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--machinery-source", choices=["sensor", "documents"],
                        default="sensor")
    parser.add_argument("--fx", type=float, default=DEFAULT_USD_TO_LOCAL,
                        help="USD -> local currency rate for sensor-pipeline figures")
    args = parser.parse_args()
    payload = build(machinery_source=args.machinery_source, usd_to_local=args.fx)
    out = save(payload)
    print(f"decision input written to {out}")
    print(f"top risk: {payload['portfolio']['top_risk_machine']}  "
          f"total exposure: {payload['portfolio']['total_adjusted_expected_cost']:,.0f} "
          f"{payload['meta']['currency']}  coverage gap: "
          f"{payload['portfolio']['coverage_gap']:,.0f}")
