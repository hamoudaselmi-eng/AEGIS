from __future__ import annotations

import json
import math
import re
from datetime import date, datetime
from pathlib import Path
from typing import Any, Iterable

import pandas as pd
import pdfplumber
from docx import Document

from kpi_engine import run as run_kpi_engine


CASE_DATE = date(2026, 7, 15)
CURRENCY = "TND"

SOURCE_FILES = {
    "risk": "01_machine_condition_risk_report.xlsx",
    "assets": "02_fixed_asset_and_machinery_register.xlsx",
    "maintenance": "03_maintenance_history_and_work_orders.csv",
    "production": "04_production_and_downtime_report.xlsx",
    "demand": "05_demand_forecast_and_confirmed_orders.xlsx",
    "balance_sheet": "06_balance_sheet.xlsx",
    "income_statement": "07_income_statement.xlsx",
    "cash_flow": "08_cash_flow_statement.xlsx",
    "treasury": "09_cash_budget_and_treasury_forecast.xlsx",
    "credit": "10_debt_and_credit_line_schedule.xlsx",
    "insurance": "11_insurance_policies_and_coverage_schedule.xlsx",
    "repair_quotes": "12_repair_and_preventive_maintenance_quotation.pdf",
    "replacement_quotes": "13_replacement_equipment_quotation.pdf",
    "financing_offers": "14_lease_loan_and_refinancing_offers.xlsx",
    "contracts": "15_customer_contracts_and_penalty_clauses.docx",
    "spares": "16_spare_parts_inventory_report.xlsx",
    "supplier_sla": "17_supplier_lead_time_and_service_agreements.docx",
    "criticality": "18_business_continuity_and_machine_criticality_matrix.xlsx",
    "equity": "19_statement_of_changes_in_equity.xlsx",
    "tax": "20_tax_and_depreciation_summary.xlsx",
}

EXPECTED_OUTPUTS = [
    "machine_risk.csv",
    "asset_register.csv",
    "maintenance_history.csv",
    "production_impact.csv",
    "financial_summary.json",
    "credit_lines.csv",
    "insurance_policies.csv",
    "strategy_quotes.csv",
]

KPI_OUTPUTS = [
    "financial_kpis.json",
    "machine_kpis.csv",
    "strategy_evaluation.csv",
    "portfolio_ranking.csv",
    "kpi_validation_report.txt",
]


def clean_text(value: Any) -> str:
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return ""
    return re.sub(r"\s+", " ", str(value).replace("\n", " ")).strip()


def snake(value: Any) -> str:
    text = clean_text(value).lower()
    text = text.replace("%", " pct ").replace("&", " and ")
    text = re.sub(r"[^a-z0-9]+", "_", text)
    return text.strip("_")


def number(value: Any, default: float = 0.0) -> float:
    if value is None or value == "":
        return default
    if isinstance(value, (int, float)) and not pd.isna(value):
        return float(value)
    text = clean_text(value).replace(",", "").replace("TND", "").strip()
    if text in {"-", "n/a", "N/A"}:
        return default
    negative = text.startswith("(") and text.endswith(")")
    text = text.strip("() ")
    try:
        result = float(text)
        return -result if negative else result
    except ValueError as exc:
        raise ValueError(f"Cannot parse numeric value: {value!r}") from exc


def integer(value: Any, default: int = 0) -> int:
    return int(round(number(value, default)))


def percentage(value: Any, default: float = 0.0) -> float:
    if value is None or value == "":
        return default
    if isinstance(value, (int, float)) and not pd.isna(value):
        v = float(value)
        return v / 100 if v > 1 else v
    text = clean_text(value)
    if text.endswith("%"):
        return number(text[:-1]) / 100
    v = number(text)
    return v / 100 if v > 1 else v


def iso_date(value: Any) -> str:
    if value is None or value == "":
        return ""
    if isinstance(value, pd.Timestamp):
        return value.date().isoformat()
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    text = clean_text(value)
    parsed = pd.to_datetime(text, errors="coerce")
    if pd.isna(parsed):
        return text
    return parsed.date().isoformat()


def read_excel_table(path: Path, required_headers: Iterable[str], sheet_name: str | int = 0) -> pd.DataFrame:
    """Read a report-style workbook by locating the true table header row."""
    raw = pd.read_excel(path, sheet_name=sheet_name, header=None, dtype=object)
    required = {snake(x) for x in required_headers}
    header_index = None
    for idx, row in raw.iterrows():
        present = {snake(v) for v in row.tolist() if clean_text(v)}
        if required.issubset(present):
            header_index = idx
            break
    if header_index is None:
        raise ValueError(f"Could not locate headers {sorted(required)} in {path.name}")

    df = pd.read_excel(path, sheet_name=sheet_name, header=header_index, dtype=object)
    df.columns = [snake(c) for c in df.columns]
    df = df.dropna(how="all")
    unnamed = [c for c in df.columns if c.startswith("unnamed")]
    if unnamed:
        df = df.drop(columns=unnamed)
    return df.reset_index(drop=True)


def read_docx_table(path: Path, required_headers: Iterable[str]) -> pd.DataFrame:
    required = {snake(x) for x in required_headers}
    document = Document(path)
    for table in document.tables:
        matrix = [[clean_text(cell.text) for cell in row.cells] for row in table.rows]
        if not matrix:
            continue
        for idx, row in enumerate(matrix):
            present = {snake(x) for x in row if x}
            if required.issubset(present):
                headers = [snake(x) for x in row]
                data = matrix[idx + 1 :]
                df = pd.DataFrame(data, columns=headers)
                return df.dropna(how="all").reset_index(drop=True)
    raise ValueError(f"Could not locate requested table in {path.name}")


def read_pdf_tables(path: Path) -> pd.DataFrame:
    frames: list[pd.DataFrame] = []
    with pdfplumber.open(path) as pdf:
        for page in pdf.pages:
            for table in page.extract_tables() or []:
                if not table or len(table) < 2:
                    continue
                headers = [snake(x) for x in table[0]]
                if not any(headers):
                    continue
                rows = []
                for row in table[1:]:
                    if row and any(clean_text(x) for x in row):
                        rows.append([clean_text(x) for x in row])
                if rows:
                    frames.append(pd.DataFrame(rows, columns=headers))
    if not frames:
        raise ValueError(f"No extractable tables found in {path.name}")
    return pd.concat(frames, ignore_index=True)


def account_map(df: pd.DataFrame, account_col: str, amount_col: str) -> dict[str, float]:
    return {clean_text(row[account_col]): number(row[amount_col]) for _, row in df.iterrows()}


def safe_div(numerator: float, denominator: float) -> float | None:
    return round(numerator / denominator, 4) if denominator else None


def extract_machine_risk(src: Path) -> pd.DataFrame:
    df = read_excel_table(src / SOURCE_FILES["risk"], ["machine_id", "failure_probability_90d"])
    rows = []
    for _, r in df.iterrows():
        condition = number(r["condition_score_0_100"])
        anomaly = percentage(r["anomaly_score_0_1"])
        vibration = number(r["vibration_rms_mm_s"])
        temperature = number(r["bearing_temperature_c"])
        sensor_health = (
            0.35 * (100 - condition) / 100
            + 0.30 * anomaly
            + 0.20 * min(vibration / 10, 1)
            + 0.15 * max((temperature - 45) / 55, 0)
        )
        confidence = percentage(r["risk_confidence_0_1"])
        p90 = percentage(r["failure_probability_90d"])
        rows.append({
            "machine_id": clean_text(r["machine_id"]),
            "machine_name": clean_text(r["machine_name"]),
            "assessment_date": iso_date(r["assessment_date"]),
            "condition_score_0_100": round(condition, 2),
            "failure_probability_30d": percentage(r["failure_probability_30d"]),
            "failure_probability_90d": p90,
            "failure_probability_365d": percentage(r["failure_probability_365d"]),
            "likely_failure_mode": clean_text(r["likely_failure_mode"]),
            "remaining_useful_life_months": integer(r["remaining_useful_life_months"]),
            "risk_confidence_0_1": confidence,
            "vibration_rms_mm_s": vibration,
            "bearing_temperature_c": temperature,
            "oil_quality_index_0_100": integer(r["oil_quality_index_0_100"]),
            "anomaly_score_0_1": anomaly,
            "sensor_health_index_0_1": round(sensor_health, 3),
            "inspection_engineer": clean_text(r.get("inspection_engineer", "")),
            "requires_engineer_review": "Yes" if confidence < 0.80 or p90 >= 0.25 else "No",
            "source_document": SOURCE_FILES["risk"],
        })
    return pd.DataFrame(rows)


def extract_asset_register(src: Path) -> pd.DataFrame:
    assets = read_excel_table(src / SOURCE_FILES["assets"], ["machine_id", "purchase_cost_tnd"])
    repl = read_pdf_tables(src / SOURCE_FILES["replacement_quotes"])
    repl["machine_id"] = repl["machine_id"].map(lambda x: clean_text(x).replace(" ", ""))
    repl["quote_id"] = repl["quote_id"].map(lambda x: clean_text(x).replace(" ", ""))
    repl_by_machine = {clean_text(r["machine_id"]): r for _, r in repl.iterrows()}

    rows = []
    for _, r in assets.iterrows():
        mid = clean_text(r["machine_id"])
        purchase = iso_date(r["purchase_date"])
        purchase_date = pd.to_datetime(purchase).date()
        age_years = round((CASE_DATE - purchase_date).days / 365.25, 1)
        useful_life = number(r["expected_useful_life_years"])
        replacement_row = repl_by_machine.get(mid)
        quoted_cash_price = number(replacement_row["total_cash_incl_vat"]) if replacement_row is not None else 0
        quoted_equipment = number(replacement_row["equipment_excl_vat"]) if replacement_row is not None else number(r["replacement_cost_estimate_tnd"])
        resale = number(r["estimated_resale_value_tnd"])
        rows.append({
            "machine_id": mid,
            "machine_name": clean_text(r["machine_name"]),
            "machine_type": clean_text(r["machine_type"]),
            "location": clean_text(r["location"]),
            "production_line": clean_text(r["production_line"]),
            "criticality_1_5": integer(r["criticality_1_5"]),
            "purchase_date": purchase,
            "purchase_cost_tnd": number(r["purchase_cost_tnd"]),
            "current_book_value_tnd": number(r["current_book_value_tnd"]),
            "replacement_cost_tnd_excl_vat": quoted_equipment,
            "replacement_cash_price_tnd_incl_vat": quoted_cash_price,
            "estimated_resale_value_tnd": resale,
            "net_replacement_cash_requirement_tnd": max(quoted_cash_price, 0),
            "expected_useful_life_years": useful_life,
            "current_age_years": age_years,
            "age_to_useful_life_ratio": round(age_years / useful_life, 3) if useful_life else None,
            "production_capacity_units_per_hour": number(r["production_capacity_units_per_hour"]),
            "warranty_status": clean_text(r["warranty_status"]),
            "currency": CURRENCY,
            "source_documents": f"{SOURCE_FILES['assets']}; {SOURCE_FILES['replacement_quotes']}",
        })
    return pd.DataFrame(rows)


def extract_maintenance_history(src: Path) -> pd.DataFrame:
    history = pd.read_csv(src / SOURCE_FILES["maintenance"], dtype=object)
    history.columns = [snake(c) for c in history.columns]
    spares = read_excel_table(src / SOURCE_FILES["spares"], ["part_id", "machine_id"])
    sla = read_docx_table(src / SOURCE_FILES["supplier_sla"], ["supplier_id", "machine_id"])
    spare_map = {clean_text(r["machine_id"]): r for _, r in spares.iterrows()}
    sla_map = {clean_text(r["machine_id"]): r for _, r in sla.iterrows()}

    rows = []
    for _, r in history.iterrows():
        mid = clean_text(r["machine_id"])
        spare = spare_map.get(mid)
        supplier = sla_map.get(mid)
        rows.append({
            "work_order_id": clean_text(r["work_order_id"]),
            "machine_id": mid,
            "machine_name": clean_text(r["machine_name"]),
            "event_date": iso_date(r["event_date"]),
            "maintenance_type": clean_text(r["maintenance_type"]),
            "planned_or_unplanned": clean_text(r["planned_or_unplanned"]),
            "failure_mode_or_task": clean_text(r["failure_mode_or_task"]),
            "downtime_hours": number(r["downtime_hours"]),
            "spare_parts_cost_tnd": number(r["spare_parts_cost_tnd"]),
            "labor_cost_tnd": number(r["labor_cost_tnd"]),
            "external_service_cost_tnd": number(r["external_service_cost_tnd"]),
            "total_maintenance_cost_tnd": number(r["total_maintenance_cost_tnd"]),
            "root_cause": clean_text(r["root_cause"]),
            "resolution": clean_text(r["resolution"]),
            "status": clean_text(r["status"]),
            "critical_spare_part": clean_text(spare["part_name"]) if spare is not None else "",
            "part_stockout_risk": clean_text(spare["stockout_risk"]) if spare is not None else "",
            "standard_part_lead_time_days": integer(spare["standard_lead_time_days"]) if spare is not None else 0,
            "emergency_supplier_response_hours": integer(supplier["emergency_response_h"]) if supplier is not None else 0,
            "source_documents": f"{SOURCE_FILES['maintenance']}; {SOURCE_FILES['spares']}; {SOURCE_FILES['supplier_sla']}",
        })
    return pd.DataFrame(rows)


def extract_production_impact(src: Path) -> pd.DataFrame:
    prod = read_excel_table(src / SOURCE_FILES["production"], ["machine_id", "effective_downtime_cost_per_hour_tnd"])
    demand = read_excel_table(src / SOURCE_FILES["demand"], ["machine_id", "confirmed_order_value_tnd"])
    contracts = read_docx_table(src / SOURCE_FILES["contracts"], ["contract_id", "production_line"])
    criticality = read_excel_table(src / SOURCE_FILES["criticality"], ["machine_id", "business_impact_tier"])

    demand["confirmed_order_value_tnd"] = demand["confirmed_order_value_tnd"].map(number)
    demand["forecast_utilization_ratio"] = demand["forecast_utilization_ratio"].map(percentage)
    demand_90 = demand[demand["month"].astype(str).isin(["2026-07", "2026-08", "2026-09"])]
    demand_agg = demand_90.groupby("machine_id", as_index=False).agg(
        confirmed_order_value_next_90d_tnd=("confirmed_order_value_tnd", "sum"),
        peak_forecast_utilization_next_90d=("forecast_utilization_ratio", "max"),
        maximum_backlog_days_next_90d=("backlog_days", lambda x: max(integer(v) for v in x)),
    )
    demand_map = {clean_text(r["machine_id"]): r for _, r in demand_agg.iterrows()}
    contract_map = {}
    for _, r in contracts.iterrows():
        line = clean_text(r["production_line"])
        penalty = number(r["late_penalty_day"])
        contract_map[line] = max(contract_map.get(line, 0), penalty)
    crit_map = {clean_text(r["machine_id"]): r for _, r in criticality.iterrows()}

    rows = []
    for _, r in prod.iterrows():
        mid = clean_text(r["machine_id"])
        line = clean_text(r["production_line"])
        d = demand_map.get(mid)
        c = crit_map.get(mid)
        base_penalty = number(r["base_contractual_penalty_per_day_tnd"])
        contract_penalty = contract_map.get(line, 0)
        effective_penalty = max(base_penalty, contract_penalty)
        rows.append({
            "machine_id": mid,
            "machine_name": clean_text(r["machine_name"]),
            "production_line": line,
            "units_per_hour": number(r["units_per_hour"]),
            "average_selling_price_per_unit_tnd": number(r["average_selling_price_per_unit_tnd"]),
            "variable_cost_per_unit_tnd": number(r["variable_cost_per_unit_tnd"]),
            "direct_contribution_margin_per_hour_tnd": number(r["direct_contribution_margin_per_hour_tnd"]),
            "allocated_factory_downtime_cost_per_hour_tnd": number(r["allocated_factory_downtime_cost_per_hour_tnd"]),
            "redundancy_available_ratio": percentage(r["redundancy_available_ratio"]),
            "effective_downtime_cost_per_hour_tnd": number(r["effective_downtime_cost_per_hour_tnd"]),
            "normal_operating_hours_per_day": number(r["normal_operating_hours_per_day"]),
            "restart_cost_tnd": number(r["restart_cost_tnd"]),
            "quality_rejection_loss_after_restart_tnd": number(r["quality_rejection_loss_after_restart_tnd"]),
            "contractual_penalty_per_day_tnd": effective_penalty,
            "finished_goods_inventory_buffer_hours": number(r["finished_goods_inventory_buffer_hours"]),
            "monthly_revenue_supported_tnd": number(r["monthly_revenue_supported_tnd"]),
            "confirmed_order_value_next_90d_tnd": number(d["confirmed_order_value_next_90d_tnd"]) if d is not None else 0,
            "peak_forecast_utilization_next_90d": percentage(d["peak_forecast_utilization_next_90d"]) if d is not None else 0,
            "maximum_backlog_days_next_90d": integer(d["maximum_backlog_days_next_90d"]) if d is not None else 0,
            "business_impact_tier": clean_text(c["business_impact_tier"]) if c is not None else "",
            "cascade_loss_score_1_5": number(c["cascade_loss_score_1_5"]) if c is not None else 0,
            "maximum_tolerable_downtime_hours": number(c["maximum_tolerable_downtime_hours"]) if c is not None else 0,
            "recovery_strategy": clean_text(c["recovery_strategy"]) if c is not None else "",
            "source_documents": "; ".join([
                SOURCE_FILES["production"], SOURCE_FILES["demand"],
                SOURCE_FILES["contracts"], SOURCE_FILES["criticality"]
            ]),
        })
    return pd.DataFrame(rows)


def extract_financial_summary(src: Path) -> dict[str, Any]:
    bs_df = read_excel_table(src / SOURCE_FILES["balance_sheet"], ["section", "account", "amount_2026_tnd"])
    is_df = read_excel_table(src / SOURCE_FILES["income_statement"], ["account", "monthly_average_2026_tnd"])
    cf_df = read_excel_table(src / SOURCE_FILES["cash_flow"], ["cash_flow_category", "line_item", "trailing_12_months_tnd"])
    tr_df = read_excel_table(src / SOURCE_FILES["treasury"], ["month", "opening_cash_tnd", "closing_cash_tnd"])
    eq_df = read_excel_table(src / SOURCE_FILES["equity"], ["movement", "total_equity_tnd"])
    tax_df = read_excel_table(src / SOURCE_FILES["tax"], ["machine_id", "estimated_annual_tax_shield_tnd"])

    bs = account_map(bs_df, "account", "amount_2026_tnd")
    inc = account_map(is_df, "account", "monthly_average_2026_tnd")
    cf = account_map(cf_df, "line_item", "trailing_12_months_tnd")

    cash = bs["Cash and cash equivalents"]
    current_assets = bs["Total current assets"]
    current_liabilities = bs["Total current liabilities"]
    receivables = bs["Accounts receivable"]
    total_debt = bs["Short-term debt"] + bs["Long-term debt"]
    total_assets = bs["Total assets"]
    equity = bs["Total equity"]
    monthly_outflow = inc["Average monthly operating cash outflow"]
    annual_ebit = inc["Operating profit (EBIT)"] * 12
    annual_interest = abs(inc["Interest expense"] * 12)
    operating_cf = cf["Net cash from operating activities"]
    capex = abs(cf["Capital expenditures"])
    debt_repayments = abs(cf["Debt principal repayments"])

    treasury = []
    for _, r in tr_df.iterrows():
        treasury.append({
            "month": clean_text(r["month"]),
            "opening_cash_tnd": number(r["opening_cash_tnd"]),
            "cash_receipts_tnd": number(r["cash_receipts_tnd"]),
            "cash_payments_tnd": number(r["cash_payments_tnd"]),
            "debt_service_tnd": number(r["debt_service_tnd"]),
            "planned_capex_tnd": number(r["planned_capex_tnd"]),
            "closing_cash_tnd": number(r["closing_cash_tnd"]),
        })

    total_tax_shield = sum(number(v) for v in tax_df["estimated_annual_tax_shield_tnd"])
    closing_equity = number(eq_df.iloc[-1]["total_equity_tnd"])

    return {
        "metadata": {
            "company_name": "Carthage Components Industries S.A.",
            "location": "Sfax, Tunisia",
            "case_type": "Realistic fictional industrial case",
            "currency": CURRENCY,
            "balance_sheet_date": "2026-06-30",
            "decision_date": CASE_DATE.isoformat(),
        },
        "balance_sheet": {snake(k): v for k, v in bs.items()},
        "income_statement_monthly_average": {snake(k): v for k, v in inc.items()},
        "cash_flow_trailing_12_months": {snake(k): v for k, v in cf.items()},
        "treasury_forecast_6_months": treasury,
        "equity_and_tax_context": {
            "closing_total_equity_tnd": closing_equity,
            "estimated_annual_depreciation_tax_shield_tnd": round(total_tax_shield, 2),
            "standard_vat_rate": 0.19,
            "corporate_tax_rate_used": 0.25,
        },
        "calculated_kpis": {
            "working_capital_tnd": current_assets - current_liabilities,
            "current_ratio": safe_div(current_assets, current_liabilities),
            "quick_ratio": safe_div(cash + receivables, current_liabilities),
            "cash_ratio": safe_div(cash, current_liabilities),
            "debt_to_assets_ratio": safe_div(total_debt, total_assets),
            "debt_to_equity_ratio": safe_div(total_debt, equity),
            "cash_runway_months": safe_div(cash, monthly_outflow),
            "free_cash_flow_tnd": operating_cf - capex,
            "interest_coverage_ratio": safe_div(annual_ebit, annual_interest),
            "simplified_debt_service_coverage_ratio": safe_div(operating_cf, debt_repayments),
            "minimum_forecast_cash_tnd": min(x["closing_cash_tnd"] for x in treasury),
        },
        "risk_financing_policy_assumptions": {
            "minimum_cash_reserve_months": 0.35,
            "preferred_cash_reserve_months": 0.50,
            "maximum_single_machine_cash_commitment_pct_of_cash": 0.35,
            "minimum_simplified_debt_service_coverage_ratio": 1.35,
            "maximum_credit_utilization_ratio": 0.80,
            "minimum_recommendation_savings_pct": 0.08,
            "decision_horizon_days": 90,
            "human_approval_required": True,
        },
        "source_documents": [
            SOURCE_FILES["balance_sheet"], SOURCE_FILES["income_statement"],
            SOURCE_FILES["cash_flow"], SOURCE_FILES["treasury"],
            SOURCE_FILES["equity"], SOURCE_FILES["tax"],
        ],
    }


def extract_credit_lines(src: Path) -> pd.DataFrame:
    df = read_excel_table(src / SOURCE_FILES["credit"], ["facility_id", "credit_limit_tnd"])
    rows = []
    for _, r in df.iterrows():
        limit_value = number(r["credit_limit_tnd"])
        used = number(r["amount_used_tnd"])
        rows.append({
            "facility_id": clean_text(r["facility_id"]),
            "lender": clean_text(r["lender"]),
            "facility_type": clean_text(r["facility_type"]),
            "credit_limit_tnd": limit_value,
            "amount_used_tnd": used,
            "available_headroom_tnd": limit_value - used,
            "credit_utilization_ratio": safe_div(used, limit_value),
            "annual_interest_rate": percentage(r["annual_interest_rate"]),
            "maturity_date": iso_date(r["maturity_date"]),
            "existing_monthly_payment_tnd": number(r["existing_monthly_payment_tnd"]),
            "collateral": clean_text(r["collateral"]),
            "minimum_dscr_covenant": number(r["minimum_dscr_covenant"]),
            "current_dscr": number(r["current_dscr"]),
            "maximum_debt_to_equity_covenant": number(r["maximum_debt_to_equity_covenant"]),
            "current_debt_to_equity": number(r["current_debt_to_equity"]),
            "eligible_uses": clean_text(r["eligible_uses"]),
            "facility_status": clean_text(r["facility_status"]),
            "source_document": SOURCE_FILES["credit"],
        })
    return pd.DataFrame(rows)


def extract_insurance_policies(src: Path, asset_register: pd.DataFrame) -> pd.DataFrame:
    df = read_excel_table(src / SOURCE_FILES["insurance"], ["machine_id", "coverage_limit_tnd"])
    asset_map = {clean_text(r["machine_id"]): r for _, r in asset_register.iterrows()}
    rows = []
    for _, r in df.iterrows():
        mid = clean_text(r["machine_id"])
        asset = asset_map.get(mid)
        replacement_cash = number(asset["replacement_cash_price_tnd_incl_vat"]) if asset is not None else 0
        limit_value = number(r["coverage_limit_tnd"])
        deductible = number(r["deductible_tnd"])
        recoverable_cap = min(max(limit_value - deductible, 0), limit_value)
        rows.append({
            "machine_id": mid,
            "machine_name": clean_text(r["machine_name"]),
            "policy_id": clean_text(r["policy_id"]),
            "insurer": clean_text(r["insurer"]),
            "annual_premium_allocated_tnd": number(r["annual_premium_allocated_tnd"]),
            "deductible_tnd": deductible,
            "coverage_limit_tnd": limit_value,
            "insured_value_tnd": number(r["insured_value_tnd"]),
            "covered_failure_types": clean_text(r["covered_failure_types"]),
            "business_interruption_coverage": clean_text(r["business_interruption_coverage"]),
            "waiting_period_days": integer(r["waiting_period_days"]),
            "policy_expiry_date": iso_date(r["policy_expiry_date"]),
            "claims_last_3_years": integer(r["claims_last_3_years"]),
            "main_exclusions": clean_text(r["main_exclusions"]),
            "coverage_status": clean_text(r["coverage_status"]),
            "coverage_ratio_vs_replacement_cash_price": safe_div(limit_value, replacement_cash),
            "uninsured_replacement_exposure_tnd": max(replacement_cash - recoverable_cap, 0),
            "source_document": SOURCE_FILES["insurance"],
        })
    return pd.DataFrame(rows)


def extract_strategy_quotes(src: Path, insurance: pd.DataFrame) -> pd.DataFrame:
    repair = read_pdf_tables(src / SOURCE_FILES["repair_quotes"])
    replacement = read_pdf_tables(src / SOURCE_FILES["replacement_quotes"])
    finance = read_excel_table(src / SOURCE_FILES["financing_offers"], ["offer_id", "machine_id"])

    rows = []
    for _, r in repair.iterrows():
        quote_id = clean_text(r["quote_id"]).replace(" ", "")
        mid = clean_text(r["machine_id"]).replace(" ", "")
        qtype = clean_text(r["quote_type"])
        rows.append({
            "quote_id": quote_id,
            "machine_id": mid,
            "strategy_type": qtype,
            "provider": clean_text(r["provider"]),
            "upfront_cost_tnd": number(r["total_incl_vat"]),
            "financed_amount_tnd": 0,
            "annual_premium_tnd": 0,
            "deductible_tnd": 0,
            "coverage_limit_tnd": 0,
            "annual_interest_rate": 0,
            "term_months": 0,
            "estimated_monthly_payment_tnd": 0,
            "implementation_lead_time_days": integer(r["lead_days"]),
            "planned_downtime_hours": number(r["downtime_h"]),
            "expected_post_action_failure_probability_90d": percentage(r["post_action_p90"]),
            "warranty_months": integer(r["warranty_months"]),
            "valid_until": iso_date(r["valid_until"]),
            "decision_layer": "Risk treatment",
            "source_document": SOURCE_FILES["repair_quotes"],
        })

    for _, r in replacement.iterrows():
        quote_id = clean_text(r["quote_id"]).replace(" ", "")
        mid = clean_text(r["machine_id"]).replace(" ", "")
        rows.append({
            "quote_id": quote_id,
            "machine_id": mid,
            "strategy_type": "Replacement purchase",
            "provider": clean_text(r["supplier"]),
            "upfront_cost_tnd": number(r["total_cash_incl_vat"]),
            "financed_amount_tnd": 0,
            "annual_premium_tnd": 0,
            "deductible_tnd": 0,
            "coverage_limit_tnd": 0,
            "annual_interest_rate": 0,
            "term_months": 0,
            "estimated_monthly_payment_tnd": 0,
            "implementation_lead_time_days": integer(r["delivery_days"]),
            "planned_downtime_hours": number(r["install_downtime_h"]),
            "expected_post_action_failure_probability_90d": 0.015,
            "warranty_months": integer(r["warranty_months"]),
            "valid_until": iso_date(r["valid_until"]),
            "decision_layer": "Risk treatment",
            "source_document": SOURCE_FILES["replacement_quotes"],
        })

    for _, r in finance.iterrows():
        rows.append({
            "quote_id": clean_text(r["offer_id"]),
            "machine_id": clean_text(r["machine_id"]),
            "strategy_type": clean_text(r["financing_type"]),
            "provider": clean_text(r["provider"]),
            "upfront_cost_tnd": number(r["down_payment_tnd"]),
            "financed_amount_tnd": number(r["financed_amount_tnd"]),
            "annual_premium_tnd": 0,
            "deductible_tnd": 0,
            "coverage_limit_tnd": 0,
            "annual_interest_rate": percentage(r["annual_interest_rate"]),
            "term_months": integer(r["term_months"]),
            "estimated_monthly_payment_tnd": number(r["monthly_payment_tnd"]),
            "implementation_lead_time_days": integer(r["approval_lead_time_days"]),
            "planned_downtime_hours": 0,
            "expected_post_action_failure_probability_90d": None,
            "warranty_months": 0,
            "valid_until": iso_date(r["valid_until"]),
            "decision_layer": "Funding method",
            "source_document": SOURCE_FILES["financing_offers"],
        })

    for _, r in insurance.iterrows():
        if clean_text(r["coverage_status"]).lower() != "covered":
            continue
        rows.append({
            "quote_id": clean_text(r["policy_id"]),
            "machine_id": clean_text(r["machine_id"]),
            "strategy_type": "Existing insurance coverage",
            "provider": clean_text(r["insurer"]),
            "upfront_cost_tnd": 0,
            "financed_amount_tnd": 0,
            "annual_premium_tnd": number(r["annual_premium_allocated_tnd"]),
            "deductible_tnd": number(r["deductible_tnd"]),
            "coverage_limit_tnd": number(r["coverage_limit_tnd"]),
            "annual_interest_rate": 0,
            "term_months": 12,
            "estimated_monthly_payment_tnd": round(number(r["annual_premium_allocated_tnd"]) / 12, 2),
            "implementation_lead_time_days": 0,
            "planned_downtime_hours": 0,
            "expected_post_action_failure_probability_90d": None,
            "warranty_months": 0,
            "valid_until": iso_date(r["policy_expiry_date"]),
            "decision_layer": "Risk transfer",
            "source_document": SOURCE_FILES["insurance"],
        })

    return pd.DataFrame(rows)


def validate_outputs(
    machine_risk: pd.DataFrame,
    assets: pd.DataFrame,
    maintenance: pd.DataFrame,
    production: pd.DataFrame,
    financial: dict[str, Any],
    credit: pd.DataFrame,
    insurance: pd.DataFrame,
    strategies: pd.DataFrame,
) -> list[str]:
    messages: list[str] = []
    machine_ids = set(machine_risk["machine_id"])
    if len(machine_ids) != 10:
        raise ValueError(f"Expected 10 machines, found {len(machine_ids)}")
    messages.append("10 unique machines extracted from the condition report.")

    for name, df in {
        "asset_register": assets,
        "production_impact": production,
        "insurance_policies": insurance,
    }.items():
        if set(df["machine_id"]) != machine_ids:
            raise ValueError(f"Machine ID mismatch in {name}")
        messages.append(f"Machine IDs are consistent in {name}.")

    if not set(maintenance["machine_id"]).issubset(machine_ids):
        raise ValueError("Unknown machine ID in maintenance history.")
    messages.append(f"{len(maintenance)} maintenance records validated.")

    probability_cols = [
        "failure_probability_30d", "failure_probability_90d",
        "failure_probability_365d", "risk_confidence_0_1",
    ]
    for col in probability_cols:
        if not machine_risk[col].between(0, 1).all():
            raise ValueError(f"Out-of-range probability in {col}")
    messages.append("All failure probabilities and confidence values are within [0, 1].")

    bs = financial["balance_sheet"]
    if abs(bs["total_assets"] - (bs["total_liabilities"] + bs["total_equity"])) > 1:
        raise ValueError("Balance sheet does not balance.")
    messages.append("Balance sheet balances.")

    if (credit["available_headroom_tnd"] < -0.01).any():
        raise ValueError("Negative credit headroom detected.")
    messages.append("Credit headroom is non-negative.")

    risk_treatments = strategies[strategies["decision_layer"] == "Risk treatment"]
    if not machine_ids.issubset(set(risk_treatments["machine_id"])):
        raise ValueError("At least one machine has no risk-treatment quote.")
    messages.append(f"{len(strategies)} strategy, insurance and funding records extracted.")

    return messages


def run(source_dir: Path, output_dir: Path) -> None:
    missing = [name for name in SOURCE_FILES.values() if not (source_dir / name).exists()]
    if missing:
        raise FileNotFoundError(f"Missing source documents: {missing}")
    output_dir.mkdir(parents=True, exist_ok=True)

    machine_risk = extract_machine_risk(source_dir)
    assets = extract_asset_register(source_dir)
    maintenance = extract_maintenance_history(source_dir)
    production = extract_production_impact(source_dir)
    financial = extract_financial_summary(source_dir)
    credit = extract_credit_lines(source_dir)
    insurance = extract_insurance_policies(source_dir, assets)
    strategies = extract_strategy_quotes(source_dir, insurance)

    machine_risk.to_csv(output_dir / "machine_risk.csv", index=False, encoding="utf-8-sig")
    assets.to_csv(output_dir / "asset_register.csv", index=False, encoding="utf-8-sig")
    maintenance.to_csv(output_dir / "maintenance_history.csv", index=False, encoding="utf-8-sig")
    production.to_csv(output_dir / "production_impact.csv", index=False, encoding="utf-8-sig")
    with (output_dir / "financial_summary.json").open("w", encoding="utf-8") as handle:
        json.dump(financial, handle, indent=2, ensure_ascii=False)
    credit.to_csv(output_dir / "credit_lines.csv", index=False, encoding="utf-8-sig")
    insurance.to_csv(output_dir / "insurance_policies.csv", index=False, encoding="utf-8-sig")
    strategies.to_csv(output_dir / "strategy_quotes.csv", index=False, encoding="utf-8-sig")

    messages = validate_outputs(
        machine_risk, assets, maintenance, production,
        financial, credit, insurance, strategies
    )
    with (output_dir / "validation_report.txt").open("w", encoding="utf-8") as handle:
        handle.write("Extraction and Validation Report\n")
        handle.write("=" * 34 + "\n")
        handle.write(f"Run date: {datetime.now().isoformat(timespec='seconds')}\n\n")
        for message in messages:
            handle.write(f"PASS - {message}\n")
        handle.write("\nGenerated eight MVP files:\n")
        for name in EXPECTED_OUTPUTS:
            handle.write(f"- {name}\n")

    # Automatically calculate the financial, maintenance, risk, insurance,
    # affordability, strategy-comparison and portfolio-ranking KPIs.
    run_kpi_engine(output_dir)

    print(f"Extraction complete: {output_dir}")
    for name in EXPECTED_OUTPUTS:
        print(f"  - {name}")
    print("Additional KPI outputs:")
    for name in KPI_OUTPUTS:
        print(f"  - {name}")


if __name__ == "__main__":
    repo_root = Path(__file__).resolve().parents[1]
    run(repo_root / "data" / "financial_documents", repo_root / "data" / "financial_processed")
