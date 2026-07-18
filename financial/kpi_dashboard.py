"""Streamlit dashboard for the calculated risk-financing KPIs."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import streamlit as st


PROJECT_ROOT = Path(__file__).resolve().parents[1]
OUTPUT_DIR = PROJECT_ROOT / "data" / "financial_processed"

st.set_page_config(page_title="Industrial Risk-Financing KPIs", page_icon="📊", layout="wide")
st.title("Industrial Machinery Risk-Financing KPIs")
st.caption("Calculated from the eight standardized MVP files. All recommendations require human approval.")

required = [
    OUTPUT_DIR / "financial_kpis.json",
    OUTPUT_DIR / "machine_kpis.csv",
    OUTPUT_DIR / "strategy_evaluation.csv",
    OUTPUT_DIR / "portfolio_ranking.csv",
]
missing = [path.name for path in required if not path.exists()]
if missing:
    st.error("Missing KPI outputs: " + ", ".join(missing))
    st.code("python src/kpi_engine.py")
    st.stop()

financial = json.loads((OUTPUT_DIR / "financial_kpis.json").read_text(encoding="utf-8"))
machines = pd.read_csv(OUTPUT_DIR / "machine_kpis.csv")
strategies = pd.read_csv(OUTPUT_DIR / "strategy_evaluation.csv")
ranking = pd.read_csv(OUTPUT_DIR / "portfolio_ranking.csv")

liquidity = financial["liquidity_kpis"]
profit = financial["profitability_and_cost_kpis"]
debt = financial["cash_flow_and_debt_kpis"]
credit = financial["credit_portfolio_kpis"]

st.subheader("Factory financial capacity")
cols = st.columns(6)
cols[0].metric("Working capital", f"{liquidity['working_capital_tnd']:,.0f} TND")
cols[1].metric("Current ratio", f"{liquidity['current_ratio']:.2f}x")
cols[2].metric("Cash runway", f"{liquidity['cash_runway_months']:.2f} months")
cols[3].metric("Operating margin", f"{profit['operating_margin']:.1%}")
cols[4].metric("DSCR incl. interest", f"{debt['simplified_dscr_including_interest']:.2f}x")
cols[5].metric("Credit headroom", f"{credit['total_credit_headroom_tnd']:,.0f} TND")

st.subheader("Portfolio risk ranking")
st.dataframe(ranking, use_container_width=True, hide_index=True)
st.bar_chart(
    ranking.set_index("machine_name")["risk_priority_score_tnd"]
)

st.subheader("Machine detail")
selected_machine = st.selectbox(
    "Select a machine",
    ranking["machine_id"] + " — " + ranking["machine_name"],
)
selected_id = selected_machine.split(" — ", 1)[0]
row = machines[machines["machine_id"] == selected_id].iloc[0]

cols = st.columns(5)
cols[0].metric("90-day failure probability", f"{row['failure_probability_90d']:.1%}")
cols[1].metric("Gross failure loss", f"{row['gross_failure_loss_tnd']:,.0f} TND")
cols[2].metric("Expected uninsured loss", f"{row['expected_uninsured_loss_90d_tnd']:,.0f} TND")
cols[3].metric("Insurance coverage", f"{row['insurance_coverage_ratio']:.1%}")
cols[4].metric("Availability", f"{row['technical_availability_ratio']:.2%}")

st.info(
    f"Recommended strategy: **{row['recommended_strategy']}** — "
    f"{row['recommendation_reason']}"
)

machine_strategies = strategies[strategies["machine_id"] == selected_id].sort_values(
    "expected_total_cost_tnd"
)
st.dataframe(machine_strategies, use_container_width=True, hide_index=True)
st.bar_chart(machine_strategies.set_index("strategy_type")["expected_total_cost_tnd"])

with st.expander("KPI formulas and assumptions"):
    st.markdown(
        """
- **Expected gross loss:** 90-day failure probability × total financial loss if failure occurs.
- **Total failure loss:** repair + exposed downtime + restart/quality + contractual penalties.
- **Expected insurance recovery:** failure probability × recoverable insured amount.
- **Risk priority score:** expected uninsured loss × criticality multiplier.
- **MTTR:** unplanned downtime ÷ unplanned failures.
- **Estimated MTBF:** estimated operating uptime ÷ unplanned failures.
- **Technical availability:** operating uptime ÷ scheduled operating time.
- **Post-action cash runway:** cash remaining after immediate cost ÷ monthly operating cash outflow.
- Replacement is compared using an annualized capital cost prorated to the 90-day horizon.
        """
    )
