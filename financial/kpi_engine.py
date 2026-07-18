"""KPI engine for the industrial machinery risk-financing case.

The module reads the eight standardized MVP files and generates four additional
analysis outputs:

- financial_kpis.json
- machine_kpis.csv
- strategy_evaluation.csv
- portfolio_ranking.csv

It can run independently or be called automatically after extract_to_mvp.py.
All calculations are decision-support estimates and require human review.
"""

from __future__ import annotations

import json
import math
from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd


CURRENCY = "TND"
DAYS_PER_YEAR = 365.25


def safe_div(numerator: float, denominator: float) -> float | None:
    return round(float(numerator) / float(denominator), 6) if denominator else None


def as_float(value: Any, default: float = 0.0) -> float:
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return default
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def read_inputs(output_dir: Path) -> dict[str, Any]:
    required = {
        "machine_risk": "machine_risk.csv",
        "assets": "asset_register.csv",
        "maintenance": "maintenance_history.csv",
        "production": "production_impact.csv",
        "financial": "financial_summary.json",
        "credit": "credit_lines.csv",
        "insurance": "insurance_policies.csv",
        "strategies": "strategy_quotes.csv",
    }
    missing = [name for name in required.values() if not (output_dir / name).exists()]
    if missing:
        raise FileNotFoundError(
            "The KPI engine requires the eight MVP files. Missing: " + ", ".join(missing)
        )

    result: dict[str, Any] = {}
    for key, filename in required.items():
        path = output_dir / filename
        if path.suffix == ".json":
            result[key] = json.loads(path.read_text(encoding="utf-8"))
        else:
            result[key] = pd.read_csv(path)
    return result


def calculate_financial_kpis(inputs: dict[str, Any]) -> dict[str, Any]:
    financial = inputs["financial"]
    credit = inputs["credit"]
    insurance = inputs["insurance"]

    bs = financial["balance_sheet"]
    inc = financial["income_statement_monthly_average"]
    cf = financial["cash_flow_trailing_12_months"]
    treasury = financial.get("treasury_forecast_6_months", [])

    cash = as_float(bs.get("cash_and_cash_equivalents"))
    receivables = as_float(bs.get("accounts_receivable"))
    inventory = as_float(bs.get("inventory"))
    current_assets = as_float(bs.get("total_current_assets"))
    current_liabilities = as_float(bs.get("total_current_liabilities"))
    short_debt = as_float(bs.get("short_term_debt"))
    long_debt = as_float(bs.get("long_term_debt"))
    total_debt = short_debt + long_debt
    total_assets = as_float(bs.get("total_assets"))
    equity = as_float(bs.get("total_equity"))

    monthly_revenue = as_float(inc.get("revenue"))
    annual_revenue = monthly_revenue * 12
    gross_profit = as_float(inc.get("gross_profit"))
    ebitda = as_float(inc.get("ebitda"))
    ebit = as_float(inc.get("operating_profit_ebit"))
    net_profit = as_float(inc.get("net_profit"))
    maintenance_expense = abs(as_float(inc.get("maintenance_expense")))
    insurance_expense = abs(as_float(inc.get("insurance_expense")))
    interest_expense = abs(as_float(inc.get("interest_expense")))
    monthly_outflow = as_float(inc.get("average_monthly_operating_cash_outflow"))

    operating_cf = as_float(cf.get("net_cash_from_operating_activities"))
    capex = abs(as_float(cf.get("capital_expenditures")))
    principal_repayments = abs(as_float(cf.get("debt_principal_repayments")))
    annual_interest = interest_expense * 12
    total_debt_service = principal_repayments + annual_interest

    closing_cash_values = [as_float(row.get("closing_cash_tnd")) for row in treasury]
    min_forecast_cash = min(closing_cash_values) if closing_cash_values else cash
    average_forecast_cash = (
        sum(closing_cash_values) / len(closing_cash_values) if closing_cash_values else cash
    )

    credit_limit = float(credit["credit_limit_tnd"].sum()) if not credit.empty else 0.0
    credit_used = float(credit["amount_used_tnd"].sum()) if not credit.empty else 0.0
    credit_headroom = float(credit["available_headroom_tnd"].sum()) if not credit.empty else 0.0
    weighted_rate = (
        float((credit["amount_used_tnd"] * credit["annual_interest_rate"]).sum()) / credit_used
        if credit_used else 0.0
    )
    minimum_dscr_headroom = (
        float((credit["current_dscr"] - credit["minimum_dscr_covenant"]).min())
        if not credit.empty else None
    )

    total_premium = float(insurance["annual_premium_allocated_tnd"].sum()) if not insurance.empty else 0.0
    total_coverage = float(insurance["coverage_limit_tnd"].sum()) if not insurance.empty else 0.0
    total_uninsured_replacement = (
        float(insurance["uninsured_replacement_exposure_tnd"].sum()) if not insurance.empty else 0.0
    )

    return {
        "metadata": {
            "company_name": financial["metadata"].get("company_name", ""),
            "calculation_date": datetime.now().isoformat(timespec="seconds"),
            "currency": financial["metadata"].get("currency", CURRENCY),
            "source": "Eight generated MVP files",
            "human_review_required": True,
        },
        "liquidity_kpis": {
            "working_capital_tnd": round(current_assets - current_liabilities, 2),
            "current_ratio": safe_div(current_assets, current_liabilities),
            "quick_ratio": safe_div(cash + receivables, current_liabilities),
            "cash_ratio": safe_div(cash, current_liabilities),
            "inventory_to_current_assets_ratio": safe_div(inventory, current_assets),
            "cash_runway_months": safe_div(cash, monthly_outflow),
            "minimum_forecast_cash_tnd": round(min_forecast_cash, 2),
            "average_forecast_cash_tnd": round(average_forecast_cash, 2),
            "minimum_forecast_cash_runway_months": safe_div(min_forecast_cash, monthly_outflow),
        },
        "profitability_and_cost_kpis": {
            "gross_margin": safe_div(gross_profit, monthly_revenue),
            "ebitda_margin": safe_div(ebitda, monthly_revenue),
            "operating_margin": safe_div(ebit, monthly_revenue),
            "net_profit_margin": safe_div(net_profit, monthly_revenue),
            "maintenance_cost_ratio": safe_div(maintenance_expense, monthly_revenue),
            "insurance_cost_ratio": safe_div(insurance_expense, monthly_revenue),
        },
        "cash_flow_and_debt_kpis": {
            "free_cash_flow_tnd": round(operating_cf - capex, 2),
            "operating_cash_flow_margin": safe_div(operating_cf, annual_revenue),
            "capex_coverage_ratio": safe_div(operating_cf, capex),
            "interest_coverage_ratio": safe_div(ebit, interest_expense),
            "simplified_dscr_principal_only": safe_div(operating_cf, principal_repayments),
            "simplified_dscr_including_interest": safe_div(operating_cf, total_debt_service),
            "debt_to_assets_ratio": safe_div(total_debt, total_assets),
            "debt_to_equity_ratio": safe_div(total_debt, equity),
        },
        "credit_portfolio_kpis": {
            "total_credit_limit_tnd": round(credit_limit, 2),
            "total_credit_used_tnd": round(credit_used, 2),
            "total_credit_headroom_tnd": round(credit_headroom, 2),
            "portfolio_credit_utilization_ratio": safe_div(credit_used, credit_limit),
            "weighted_average_borrowing_rate": round(weighted_rate, 6),
            "minimum_dscr_covenant_headroom": (
                round(minimum_dscr_headroom, 4) if minimum_dscr_headroom is not None else None
            ),
        },
        "insurance_portfolio_kpis": {
            "total_annual_premium_tnd": round(total_premium, 2),
            "total_coverage_limit_tnd": round(total_coverage, 2),
            "total_uninsured_replacement_exposure_tnd": round(total_uninsured_replacement, 2),
            "premium_to_coverage_ratio": safe_div(total_premium, total_coverage),
        },
    }


def maintenance_kpis(maintenance: pd.DataFrame, production: pd.DataFrame) -> pd.DataFrame:
    production_map = production.set_index("machine_id").to_dict("index")
    rows: list[dict[str, Any]] = []

    maintenance = maintenance.copy()
    maintenance["event_date"] = pd.to_datetime(maintenance["event_date"], errors="coerce")

    for machine_id, group in maintenance.groupby("machine_id", sort=False):
        prod = production_map.get(machine_id, {})
        dates = group["event_date"].dropna()
        if dates.empty:
            observation_days = 365.25
        else:
            observation_days = max((dates.max() - dates.min()).days + 1, 30)

        event_count = len(group)
        planned_mask = group["planned_or_unplanned"].astype(str).str.lower().eq("planned")
        unplanned_mask = ~planned_mask
        planned_count = int(planned_mask.sum())
        unplanned_count = int(unplanned_mask.sum())
        total_downtime = float(group["downtime_hours"].sum())
        unplanned_downtime = float(group.loc[unplanned_mask, "downtime_hours"].sum())
        total_cost = float(group["total_maintenance_cost_tnd"].sum())
        annualization_factor = DAYS_PER_YEAR / observation_days
        annualized_cost = total_cost * annualization_factor
        annualized_failure_frequency = unplanned_count * annualization_factor
        operating_hours_per_day = as_float(prod.get("normal_operating_hours_per_day"), 8.0)
        scheduled_hours = observation_days * operating_hours_per_day
        uptime_hours = max(scheduled_hours - total_downtime, 0)
        mttr = unplanned_downtime / unplanned_count if unplanned_count else 0.0
        mtbf = uptime_hours / unplanned_count if unplanned_count else uptime_hours
        technical_availability = uptime_hours / scheduled_hours if scheduled_hours else 0.0
        annual_revenue_supported = as_float(prod.get("monthly_revenue_supported_tnd")) * 12

        rows.append({
            "machine_id": machine_id,
            "maintenance_observation_days": int(observation_days),
            "maintenance_event_count": event_count,
            "planned_maintenance_event_count": planned_count,
            "unplanned_failure_count": unplanned_count,
            "planned_maintenance_ratio": safe_div(planned_count, event_count),
            "unplanned_maintenance_ratio": safe_div(unplanned_count, event_count),
            "total_downtime_hours": round(total_downtime, 2),
            "unplanned_downtime_hours": round(unplanned_downtime, 2),
            "mttr_hours": round(mttr, 2),
            "estimated_mtbf_operating_hours": round(mtbf, 2),
            "annualized_failure_frequency": round(annualized_failure_frequency, 3),
            "technical_availability_ratio": round(technical_availability, 6),
            "total_maintenance_cost_tnd": round(total_cost, 2),
            "annualized_maintenance_cost_tnd": round(annualized_cost, 2),
            "maintenance_cost_to_supported_revenue_ratio": safe_div(
                annualized_cost, annual_revenue_supported
            ),
        })
    return pd.DataFrame(rows)


def select_quote(group: pd.DataFrame, keyword: str) -> pd.Series | None:
    match = group[group["strategy_type"].astype(str).str.lower().str.contains(keyword, regex=False)]
    if match.empty:
        return None
    return match.sort_values("upfront_cost_tnd").iloc[0]


def calculate_machine_and_strategy_kpis(inputs: dict[str, Any]) -> tuple[pd.DataFrame, pd.DataFrame]:
    risk = inputs["machine_risk"]
    assets = inputs["assets"]
    maintenance = inputs["maintenance"]
    production = inputs["production"]
    financial = inputs["financial"]
    credit = inputs["credit"]
    insurance = inputs["insurance"]
    strategies = inputs["strategies"]

    maint = maintenance_kpis(maintenance, production)
    merged = (
        risk.merge(assets, on=["machine_id", "machine_name"], how="left", suffixes=("", "_asset"))
        .merge(production, on=["machine_id", "machine_name"], how="left", suffixes=("", "_production"))
        .merge(insurance, on=["machine_id", "machine_name"], how="left", suffixes=("", "_insurance"))
        .merge(maint, on="machine_id", how="left")
    )

    bs = financial["balance_sheet"]
    inc = financial["income_statement_monthly_average"]
    policy = financial.get("risk_financing_policy_assumptions", {})
    cash = as_float(bs.get("cash_and_cash_equivalents"))
    monthly_outflow = as_float(inc.get("average_monthly_operating_cash_outflow"))
    minimum_reserve_months = as_float(policy.get("minimum_cash_reserve_months"), 0.35)
    preferred_reserve_months = as_float(policy.get("preferred_cash_reserve_months"), 0.50)
    max_cash_commitment_pct = as_float(
        policy.get("maximum_single_machine_cash_commitment_pct_of_cash"), 0.35
    )
    minimum_savings_pct = as_float(policy.get("minimum_recommendation_savings_pct"), 0.08)
    decision_horizon_days = int(as_float(policy.get("decision_horizon_days"), 90))
    total_credit_headroom = float(credit["available_headroom_tnd"].sum()) if not credit.empty else 0.0
    equipment_headroom = float(
        credit.loc[
            credit["eligible_uses"].astype(str).str.lower().str.contains("replacement|equipment", regex=True),
            "available_headroom_tnd",
        ].sum()
    )
    if equipment_headroom <= 0:
        equipment_headroom = total_credit_headroom
    existing_annual_debt_payments = (
        float(credit["existing_monthly_payment_tnd"].sum()) * 12 if not credit.empty else 0.0
    )
    operating_cash_flow = as_float(
        financial.get("cash_flow_trailing_12_months", {}).get("net_cash_from_operating_activities")
    )
    minimum_dscr = as_float(
        policy.get("minimum_simplified_debt_service_coverage_ratio"), 1.35
    )

    quote_groups = {mid: grp.copy() for mid, grp in strategies.groupby("machine_id")}
    machine_rows: list[dict[str, Any]] = []
    evaluation_rows: list[dict[str, Any]] = []

    for _, row in merged.iterrows():
        machine_id = str(row["machine_id"])
        quotes = quote_groups.get(machine_id, pd.DataFrame(columns=strategies.columns))
        major_repair = select_quote(quotes, "major repair")
        preventive = select_quote(quotes, "preventive")
        replacement = select_quote(quotes, "replacement purchase")

        p90 = as_float(row.get("failure_probability_90d"))
        criticality = as_float(row.get("criticality_1_5"), 3)
        cascade = as_float(row.get("cascade_loss_score_1_5"), 3)
        normal_hours = max(as_float(row.get("normal_operating_hours_per_day"), 8), 1)
        buffer_hours = as_float(row.get("finished_goods_inventory_buffer_hours"))
        maximum_tolerable = as_float(row.get("maximum_tolerable_downtime_hours"))
        threshold_candidates = [x for x in (buffer_hours, maximum_tolerable) if x > 0]
        disruption_threshold = min(threshold_candidates) if threshold_candidates else 0.0
        mttr = as_float(row.get("mttr_hours"))
        repair_quote_downtime = as_float(major_repair.get("planned_downtime_hours")) if major_repair is not None else 0.0
        estimated_failure_downtime = max(mttr, repair_quote_downtime, normal_hours)
        exposed_downtime = max(estimated_failure_downtime - disruption_threshold, 0.0)
        downtime_loss = exposed_downtime * as_float(row.get("effective_downtime_cost_per_hour_tnd"))
        penalty_days = math.ceil(exposed_downtime / normal_hours) if exposed_downtime > 0 else 0
        penalty_loss = penalty_days * as_float(row.get("contractual_penalty_per_day_tnd"))
        restart_and_quality = as_float(row.get("restart_cost_tnd")) + as_float(
            row.get("quality_rejection_loss_after_restart_tnd")
        )
        repair_cost = (
            as_float(major_repair.get("upfront_cost_tnd"))
            if major_repair is not None
            else max(as_float(row.get("annualized_maintenance_cost_tnd")), 0.0)
        )
        gross_failure_loss = repair_cost + downtime_loss + penalty_loss + restart_and_quality

        deductible = as_float(row.get("deductible_tnd"))
        coverage_limit = as_float(row.get("coverage_limit_tnd"))
        bi_covered = str(row.get("business_interruption_coverage", "")).strip().lower() == "yes"
        covered_loss_basis = gross_failure_loss if bi_covered else repair_cost
        recoverable_amount = min(max(covered_loss_basis - deductible, 0.0), coverage_limit)
        net_failure_loss = max(gross_failure_loss - recoverable_amount, 0.0)
        coverage_ratio = safe_div(recoverable_amount, gross_failure_loss) or 0.0
        premium_90d = as_float(row.get("annual_premium_allocated_tnd")) * decision_horizon_days / DAYS_PER_YEAR

        expected_gross_loss = p90 * gross_failure_loss
        expected_insurance_recovery = p90 * recoverable_amount
        expected_uninsured_loss = p90 * net_failure_loss
        expected_cost_with_existing_insurance = premium_90d + expected_uninsured_loss
        criticality_multiplier = 1 + 0.10 * max(criticality - 1, 0) + 0.05 * max(cascade - 1, 0)
        risk_priority_score = expected_uninsured_loss * criticality_multiplier

        post_failure_cash = cash - net_failure_loss
        post_failure_runway = safe_div(post_failure_cash, monthly_outflow)
        required_min_cash = minimum_reserve_months * monthly_outflow
        required_preferred_cash = preferred_reserve_months * monthly_outflow
        self_insurance_feasible = (
            post_failure_cash >= required_min_cash
            and net_failure_loss <= max_cash_commitment_pct * cash
        )

        baseline_cost = expected_gross_loss

        def add_evaluation(
            strategy_type: str,
            expected_cost: float,
            immediate_cash_cost: float,
            residual_probability: float,
            feasible: bool,
            reason: str,
            quote_id: str = "",
            provider: str = "",
            decision_layer: str = "Risk treatment",
            funding_method: str = "",
            funding_offer_id: str = "",
            financed_amount: float = 0.0,
            new_monthly_payment: float = 0.0,
            post_financing_dscr: float | None = None,
        ) -> None:
            post_cash = cash - immediate_cash_cost
            evaluation_rows.append({
                "machine_id": machine_id,
                "machine_name": row["machine_name"],
                "strategy_type": strategy_type,
                "quote_id": quote_id,
                "provider": provider,
                "decision_layer": decision_layer,
                "decision_horizon_days": decision_horizon_days,
                "expected_total_cost_tnd": round(expected_cost, 2),
                "immediate_cash_cost_tnd": round(immediate_cash_cost, 2),
                "post_action_cash_tnd": round(post_cash, 2),
                "post_action_cash_runway_months": safe_div(post_cash, monthly_outflow),
                "residual_failure_probability_90d": round(residual_probability, 6),
                "feasible": "Yes" if feasible else "No",
                "feasibility_reason": reason,
                "funding_method": funding_method,
                "funding_offer_id": funding_offer_id,
                "financed_amount_tnd": round(financed_amount, 2),
                "new_monthly_payment_tnd": round(new_monthly_payment, 2),
                "post_financing_dscr": round(post_financing_dscr, 6) if post_financing_dscr is not None else None,
                "savings_vs_self_insure_tnd": round(baseline_cost - expected_cost, 2),
                "savings_vs_self_insure_ratio": safe_div(baseline_cost - expected_cost, baseline_cost),
            })

        add_evaluation(
            "Self-insure / retain risk",
            baseline_cost,
            0.0,
            p90,
            self_insurance_feasible,
            "Post-failure liquidity remains above policy minimum" if self_insurance_feasible
            else "Potential retained loss exceeds liquidity policy",
        )

        insurance_feasible = coverage_limit > 0 and str(row.get("coverage_status", "")).lower() == "covered"
        add_evaluation(
            "Existing insurance coverage",
            expected_cost_with_existing_insurance,
            premium_90d,
            p90,
            insurance_feasible,
            "Existing active policy" if insurance_feasible else "No active usable policy",
            quote_id=str(row.get("policy_id", "")),
            provider=str(row.get("insurer", "")),
            decision_layer="Risk transfer",
        )

        for quote, label in ((preventive, "Preventive maintenance"), (major_repair, "Major repair")):
            if quote is None:
                continue
            upfront = as_float(quote.get("upfront_cost_tnd"))
            planned_downtime = as_float(quote.get("planned_downtime_hours"))
            planned_loss = planned_downtime * as_float(row.get("effective_downtime_cost_per_hour_tnd"))
            residual_p = as_float(quote.get("expected_post_action_failure_probability_90d"), p90)
            expected_cost = upfront + planned_loss + residual_p * gross_failure_loss
            feasible = upfront <= (cash - required_min_cash + total_credit_headroom)
            reason = "Cash and available credit can fund action" if feasible else "Insufficient cash and credit headroom"
            add_evaluation(
                label,
                expected_cost,
                upfront,
                residual_p,
                feasible,
                reason,
                quote_id=str(quote.get("quote_id", "")),
                provider=str(quote.get("provider", "")),
            )

        selected_funding_method = ""
        selected_funding_offer_id = ""
        selected_financed_amount = 0.0
        selected_monthly_payment = 0.0
        selected_post_financing_dscr: float | None = None

        if replacement is not None:
            replacement_upfront = as_float(replacement.get("upfront_cost_tnd"))
            resale = as_float(row.get("estimated_resale_value_tnd"))
            net_capital_cost = max(replacement_upfront - resale, 0.0)
            useful_life_remaining = max(as_float(row.get("expected_useful_life_years"), 10.0), 1.0)
            annualized_capital_cost = net_capital_cost / useful_life_remaining
            horizon_capital_cost = annualized_capital_cost * decision_horizon_days / DAYS_PER_YEAR
            planned_loss = as_float(replacement.get("planned_downtime_hours")) * as_float(
                row.get("effective_downtime_cost_per_hour_tnd")
            )
            residual_p = as_float(replacement.get("expected_post_action_failure_probability_90d"), 0.015)

            funding_offers = quotes[quotes["decision_layer"].astype(str).eq("Funding method")].copy()
            funding_options: list[dict[str, Any]] = []
            for _, offer in funding_offers.iterrows():
                down_payment = as_float(offer.get("upfront_cost_tnd"))
                financed = as_float(offer.get("financed_amount_tnd"))
                monthly_payment = as_float(offer.get("estimated_monthly_payment_tnd"))
                rate = as_float(offer.get("annual_interest_rate"))
                post_dscr = safe_div(
                    operating_cash_flow,
                    existing_annual_debt_payments + monthly_payment * 12,
                )
                cash_ok = cash - down_payment >= required_min_cash
                headroom_ok = financed <= equipment_headroom
                dscr_ok = post_dscr is not None and post_dscr >= minimum_dscr
                feasible_offer = cash_ok and headroom_ok and dscr_ok
                horizon_interest = financed * rate * decision_horizon_days / DAYS_PER_YEAR
                funding_options.append({
                    "offer": offer,
                    "down_payment": down_payment,
                    "financed": financed,
                    "monthly_payment": monthly_payment,
                    "post_dscr": post_dscr,
                    "feasible": feasible_offer,
                    "horizon_interest": horizon_interest,
                })

            feasible_funding = [option for option in funding_options if option["feasible"]]
            if feasible_funding:
                selected = min(
                    feasible_funding,
                    key=lambda option: option["horizon_interest"] + option["down_payment"] * 0.01,
                )
                offer = selected["offer"]
                immediate_cash = selected["down_payment"]
                selected_funding_method = str(offer.get("strategy_type", ""))
                selected_funding_offer_id = str(offer.get("quote_id", ""))
                selected_financed_amount = selected["financed"]
                selected_monthly_payment = selected["monthly_payment"]
                selected_post_financing_dscr = selected["post_dscr"]
                financing_cost_horizon = selected["horizon_interest"]
                feasible = True
                reason = "Replacement can be funded while preserving cash reserve and minimum DSCR"
            else:
                immediate_cash = replacement_upfront
                financing_cost_horizon = 0.0
                selected_funding_method = "All cash"
                feasible = cash - immediate_cash >= required_min_cash
                reason = (
                    "All-cash replacement preserves the minimum reserve"
                    if feasible
                    else "No funding offer satisfies cash reserve, headroom and DSCR constraints"
                )

            expected_cost = (
                horizon_capital_cost
                + financing_cost_horizon
                + planned_loss
                + residual_p * gross_failure_loss
            )
            add_evaluation(
                "Replacement purchase (annualized comparison)",
                expected_cost,
                immediate_cash,
                residual_p,
                feasible,
                reason,
                quote_id=str(replacement.get("quote_id", "")),
                provider=str(replacement.get("provider", "")),
                funding_method=selected_funding_method,
                funding_offer_id=selected_funding_offer_id,
                financed_amount=selected_financed_amount,
                new_monthly_payment=selected_monthly_payment,
                post_financing_dscr=selected_post_financing_dscr,
            )

        # Select the lowest expected-cost feasible strategy, but only recommend a change
        # if it improves the self-insure baseline by the configured minimum percentage.
        current_evals = [e for e in evaluation_rows if e["machine_id"] == machine_id]
        feasible_evals = [e for e in current_evals if e["feasible"] == "Yes"]
        best = min(feasible_evals, key=lambda x: x["expected_total_cost_tnd"]) if feasible_evals else None
        if best is None:
            recommended_strategy = "Human review required"
            recommended_cost = baseline_cost
            recommendation_reason = "No strategy passed the affordability constraints"
        else:
            savings_ratio = as_float(best.get("savings_vs_self_insure_ratio"))
            if best["strategy_type"] != "Self-insure / retain risk" and savings_ratio < minimum_savings_pct:
                self_eval = next(e for e in current_evals if e["strategy_type"] == "Self-insure / retain risk")
                recommended_strategy = self_eval["strategy_type"]
                recommended_cost = self_eval["expected_total_cost_tnd"]
                recommendation_reason = "Alternative savings are below the minimum recommendation threshold"
            else:
                recommended_strategy = best["strategy_type"]
                recommended_cost = best["expected_total_cost_tnd"]
                recommendation_reason = best["feasibility_reason"]

        recommended_eval = next(
            (e for e in current_evals if e["strategy_type"] == recommended_strategy),
            None,
        )
        recommended_funding_method = (
            recommended_eval.get("funding_method", "") if recommended_eval else ""
        )
        recommended_funding_offer_id = (
            recommended_eval.get("funding_offer_id", "") if recommended_eval else ""
        )

        machine_rows.append({
            "machine_id": machine_id,
            "machine_name": row["machine_name"],
            "criticality_1_5": criticality,
            "cascade_loss_score_1_5": cascade,
            "failure_probability_90d": round(p90, 6),
            "risk_confidence_0_1": as_float(row.get("risk_confidence_0_1")),
            "condition_score_0_100": as_float(row.get("condition_score_0_100")),
            "remaining_useful_life_months": as_float(row.get("remaining_useful_life_months")),
            "maintenance_event_count": int(as_float(row.get("maintenance_event_count"))),
            "unplanned_failure_count": int(as_float(row.get("unplanned_failure_count"))),
            "mttr_hours": as_float(row.get("mttr_hours")),
            "estimated_mtbf_operating_hours": as_float(row.get("estimated_mtbf_operating_hours")),
            "technical_availability_ratio": as_float(row.get("technical_availability_ratio")),
            "annualized_maintenance_cost_tnd": as_float(row.get("annualized_maintenance_cost_tnd")),
            "maintenance_cost_to_supported_revenue_ratio": row.get("maintenance_cost_to_supported_revenue_ratio"),
            "estimated_failure_downtime_hours": round(estimated_failure_downtime, 2),
            "inventory_and_continuity_buffer_hours": round(disruption_threshold, 2),
            "downtime_hours_exposed_to_loss": round(exposed_downtime, 2),
            "estimated_repair_cost_tnd": round(repair_cost, 2),
            "estimated_downtime_loss_tnd": round(downtime_loss, 2),
            "estimated_penalty_loss_tnd": round(penalty_loss, 2),
            "restart_and_quality_loss_tnd": round(restart_and_quality, 2),
            "gross_failure_loss_tnd": round(gross_failure_loss, 2),
            "expected_gross_loss_90d_tnd": round(expected_gross_loss, 2),
            "recoverable_insurance_amount_tnd": round(recoverable_amount, 2),
            "expected_insurance_recovery_90d_tnd": round(expected_insurance_recovery, 2),
            "insurance_coverage_ratio": round(coverage_ratio, 6),
            "uninsured_failure_exposure_tnd": round(net_failure_loss, 2),
            "expected_uninsured_loss_90d_tnd": round(expected_uninsured_loss, 2),
            "criticality_multiplier": round(criticality_multiplier, 4),
            "risk_priority_score_tnd": round(risk_priority_score, 2),
            "post_failure_cash_tnd": round(post_failure_cash, 2),
            "post_failure_cash_runway_months": post_failure_runway,
            "minimum_required_cash_reserve_tnd": round(required_min_cash, 2),
            "preferred_cash_reserve_tnd": round(required_preferred_cash, 2),
            "self_insurance_feasible": "Yes" if self_insurance_feasible else "No",
            "replacement_cash_requirement_tnd": as_float(row.get("net_replacement_cash_requirement_tnd")),
            "total_credit_headroom_tnd": round(total_credit_headroom, 2),
            "equipment_finance_headroom_tnd": round(equipment_headroom, 2),
            "recommended_strategy": recommended_strategy,
            "recommended_expected_cost_90d_tnd": round(recommended_cost, 2),
            "recommended_funding_method": recommended_funding_method,
            "recommended_funding_offer_id": recommended_funding_offer_id,
            "recommendation_reason": recommendation_reason,
            "requires_human_approval": "Yes",
        })

    return pd.DataFrame(machine_rows), pd.DataFrame(evaluation_rows)


def build_portfolio_ranking(machine_kpis: pd.DataFrame) -> pd.DataFrame:
    ranking = machine_kpis.sort_values(
        ["risk_priority_score_tnd", "expected_uninsured_loss_90d_tnd"],
        ascending=False,
    ).reset_index(drop=True)
    ranking.insert(0, "portfolio_rank", range(1, len(ranking) + 1))
    selected = [
        "portfolio_rank",
        "machine_id",
        "machine_name",
        "criticality_1_5",
        "failure_probability_90d",
        "gross_failure_loss_tnd",
        "expected_gross_loss_90d_tnd",
        "insurance_coverage_ratio",
        "expected_uninsured_loss_90d_tnd",
        "criticality_multiplier",
        "risk_priority_score_tnd",
        "self_insurance_feasible",
        "recommended_strategy",
        "recommended_expected_cost_90d_tnd",
        "recommended_funding_method",
        "recommended_funding_offer_id",
        "recommendation_reason",
        "requires_human_approval",
    ]
    return ranking[selected]


def validate_kpis(
    financial_kpis: dict[str, Any],
    machine_kpis: pd.DataFrame,
    strategy_evaluation: pd.DataFrame,
    portfolio_ranking: pd.DataFrame,
) -> list[str]:
    messages: list[str] = []
    if machine_kpis.empty:
        raise ValueError("machine_kpis.csv would be empty")
    if machine_kpis["machine_id"].duplicated().any():
        raise ValueError("Duplicate machine IDs in machine KPI output")
    messages.append(f"{len(machine_kpis)} machine KPI rows generated.")

    probabilities = machine_kpis["failure_probability_90d"]
    if not probabilities.between(0, 1).all():
        raise ValueError("Out-of-range failure probability")
    messages.append("Failure probabilities remain within [0, 1].")

    if (machine_kpis["gross_failure_loss_tnd"] < 0).any():
        raise ValueError("Negative gross failure loss detected")
    messages.append("All calculated failure losses are non-negative.")

    if strategy_evaluation.empty:
        raise ValueError("strategy_evaluation.csv would be empty")
    messages.append(f"{len(strategy_evaluation)} strategy evaluations generated.")

    if portfolio_ranking["portfolio_rank"].tolist() != list(range(1, len(portfolio_ranking) + 1)):
        raise ValueError("Portfolio ranking sequence is invalid")
    messages.append("Portfolio ranking is sequential and complete.")

    liquidity = financial_kpis["liquidity_kpis"]
    if liquidity["current_ratio"] is None:
        raise ValueError("Current ratio could not be calculated")
    messages.append("Financial KPI groups calculated successfully.")
    return messages


def run(output_dir: Path) -> None:
    inputs = read_inputs(output_dir)
    financial_kpis = calculate_financial_kpis(inputs)
    machine_kpis, strategy_evaluation = calculate_machine_and_strategy_kpis(inputs)
    portfolio_ranking = build_portfolio_ranking(machine_kpis)

    (output_dir / "financial_kpis.json").write_text(
        json.dumps(financial_kpis, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    machine_kpis.to_csv(output_dir / "machine_kpis.csv", index=False, encoding="utf-8-sig")
    strategy_evaluation.to_csv(
        output_dir / "strategy_evaluation.csv", index=False, encoding="utf-8-sig"
    )
    portfolio_ranking.to_csv(
        output_dir / "portfolio_ranking.csv", index=False, encoding="utf-8-sig"
    )

    messages = validate_kpis(
        financial_kpis, machine_kpis, strategy_evaluation, portfolio_ranking
    )
    with (output_dir / "kpi_validation_report.txt").open("w", encoding="utf-8") as handle:
        handle.write("KPI Calculation Validation Report\n")
        handle.write("=" * 33 + "\n")
        handle.write(f"Run date: {datetime.now().isoformat(timespec='seconds')}\n\n")
        for message in messages:
            handle.write(f"PASS - {message}\n")
        handle.write("\nGenerated KPI files:\n")
        handle.write("- financial_kpis.json\n")
        handle.write("- machine_kpis.csv\n")
        handle.write("- strategy_evaluation.csv\n")
        handle.write("- portfolio_ranking.csv\n")

    print(f"KPI calculation complete: {output_dir}")
    for filename in (
        "financial_kpis.json",
        "machine_kpis.csv",
        "strategy_evaluation.csv",
        "portfolio_ranking.csv",
        "kpi_validation_report.txt",
    ):
        print(f"  - {filename}")


if __name__ == "__main__":
    repo_root = Path(__file__).resolve().parents[1]
    run(repo_root / "data" / "financial_processed")
