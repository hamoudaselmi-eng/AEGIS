"""Step 5 — Unified Risk-Financing Dashboard (Streamlit).

One page that merges both compartments and the Qwen decision head:
- upload financial documents (Excel/PDF/Word/CSV, the 20-document set) and/or
  machinery data (machine registry + sensor CSVs + maintenance logs),
  or run instantly on the bundled demo data;
- see per-machine risk state, per-machine costs, financial capacity,
  the top risk and how to cover it within the company's means;
- generate the AI decision report with a local Qwen model via Ollama.

Run from the repo root:
    streamlit run dashboard/app.py
"""

from __future__ import annotations

import json
import shutil
import sys
import tempfile
from pathlib import Path

import pandas as pd
import streamlit as st

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "financial"))
sys.path.insert(0, str(REPO_ROOT / "mechanical"))

from decision_agent import merge_compartments, qwen_agent  # noqa: E402

try:
    import plotly.express as px
    HAS_PLOTLY = True
except ImportError:
    HAS_PLOTLY = False

RISK_BADGE = {"critical": "🔴 critical", "elevated": "🟠 elevated",
              "moderate": "🟡 moderate", "low": "🟢 low"}

st.set_page_config(page_title="AI Risk-Financing Agent", page_icon="🏭",
                   layout="wide")
st.title("🏭 AI Risk-Financing Agent — unified dashboard")
st.caption("Machinery compartment (sensor risk) + financial compartment "
           "(document KPIs) → Qwen decision head. Decision support only — "
           "human approval required.")


# ---------------------------------------------------------------------------
# Sidebar — data source & settings
# ---------------------------------------------------------------------------

with st.sidebar:
    st.header("Data source")
    mode = st.radio("Choose input mode",
                    ["Demo data (bundled)", "Upload my data"])
    machinery_source = st.selectbox(
        "Machine-risk engine",
        ["sensor", "documents"],
        help="sensor = IoT pipeline (mechanical module). "
             "documents = condition/risk documents (Project machine KPIs).")
    fx = st.number_input("USD → TND rate (sensor figures only)",
                         min_value=0.1, max_value=10.0, value=3.1, step=0.1)

    st.header("Qwen decision head (Ollama)")
    ollama_url = st.text_input("Ollama URL", qwen_agent.DEFAULT_BASE_URL)
    model_pref = st.text_input("Model", qwen_agent.DEFAULT_MODEL)
    if st.button("Test connection"):
        models = qwen_agent.list_models(ollama_url)
        if models:
            resolved = qwen_agent.resolve_model(ollama_url, model_pref)
            st.success(f"Ollama OK — will use **{resolved}**")
            st.caption("Installed: " + ", ".join(models))
        else:
            st.error("Cannot reach Ollama. Start it with `ollama serve` "
                     f"and check `ollama pull {model_pref}`.")


# ---------------------------------------------------------------------------
# Upload handling
# ---------------------------------------------------------------------------

def workdir() -> Path:
    if "workdir" not in st.session_state:
        st.session_state.workdir = Path(tempfile.mkdtemp(prefix="riskfin_"))
    return st.session_state.workdir


def run_financial_extraction(files) -> Path:
    """Save uploaded documents and run the financial compartment on them."""
    import extract_to_mvp  # financial/
    import kpi_engine      # financial/

    src = workdir() / "source_documents"
    out = workdir() / "financial_out"
    if src.exists():
        shutil.rmtree(src)
    src.mkdir(parents=True)
    out.mkdir(parents=True, exist_ok=True)
    for f in files:
        (src / f.name).write_bytes(f.getbuffer())
    extract_to_mvp.run(src, out)
    kpi_engine.run(out)
    return out


def run_machinery_pipeline(registry, sensors, maintenance) -> Path:
    """Save uploaded machinery data and run the machinery compartment on it."""
    from step2_normalization import risk_normalization
    from step3a_ranking import portfolio_ranking

    root = workdir() / "machinery"
    raw, processed = root / "raw", root / "processed"
    if root.exists():
        shutil.rmtree(root)
    (raw / "sensors").mkdir(parents=True)
    processed.mkdir(parents=True)
    (raw / "machine_registry.csv").write_bytes(registry.getbuffer())
    for f in sensors:
        (raw / "sensors" / f.name).write_bytes(f.getbuffer())
    if maintenance is not None:
        (raw / "maintenance_logs.csv").write_bytes(maintenance.getbuffer())
    risk_normalization.run(raw, processed)
    portfolio_ranking.run(raw, processed)
    return processed


fin_dir = merge_compartments.FIN_DIR
mach_dir = merge_compartments.MACH_DIR

if mode == "Upload my data":
    st.subheader("1 · Upload your data")
    col1, col2 = st.columns(2)
    with col1:
        st.markdown("**Financial documents** (Excel / PDF / Word / CSV)")
        st.caption("Use the 20-document naming convention "
                   "(e.g. `06_balance_sheet.xlsx`) — see "
                   "`data/financial_documents/` for the template set.")
        fin_files = st.file_uploader(
            "Financial documents", type=["xlsx", "csv", "docx", "pdf"],
            accept_multiple_files=True, label_visibility="collapsed")
    with col2:
        st.markdown("**Machinery data** (sensor engine)")
        reg_file = st.file_uploader("machine_registry.csv", type=["csv"])
        sensor_files = st.file_uploader(
            "Sensor streams (M00x_sensors.csv)", type=["csv"],
            accept_multiple_files=True)
        maint_file = st.file_uploader("maintenance_logs.csv (optional)",
                                      type=["csv"])

    if st.button("Process uploads", type="primary"):
        try:
            if fin_files:
                with st.spinner("Financial compartment: extracting documents…"):
                    st.session_state.fin_dir = str(run_financial_extraction(fin_files))
                st.success("Financial documents processed.")
            if reg_file and sensor_files:
                with st.spinner("Machinery compartment: normalizing sensors, "
                                "ranking portfolio…"):
                    st.session_state.mach_dir = str(
                        run_machinery_pipeline(reg_file, sensor_files, maint_file))
                st.success("Machinery data processed.")
            if not fin_files and not (reg_file and sensor_files):
                st.warning("Nothing to process — upload financial documents "
                           "and/or machinery data first.")
        except Exception as exc:
            st.error(f"Processing failed: {exc}")
            st.stop()

    fin_dir = Path(st.session_state.get("fin_dir", fin_dir))
    mach_dir = Path(st.session_state.get("mach_dir", mach_dir))
    if "fin_dir" not in st.session_state:
        st.info("No financial upload processed yet — falling back to the "
                "bundled demo financials.")
    if machinery_source == "sensor" and "mach_dir" not in st.session_state:
        st.info("No machinery upload processed yet — falling back to the "
                "bundled demo sensor data.")


# ---------------------------------------------------------------------------
# Merge (Step 4a)
# ---------------------------------------------------------------------------

missing = [p for p in [fin_dir / "financial_kpis.json"] if not p.exists()]
if machinery_source == "sensor" and not (mach_dir / "portfolio_ranking.csv").exists():
    missing.append(mach_dir / "portfolio_ranking.csv")
if missing:
    st.error("Required pipeline outputs are missing:\n"
             + "\n".join(f"- `{m}`" for m in missing)
             + "\n\nRun `python mechanical/pipeline.py` and/or "
               "`python financial/extract_to_mvp.py` first.")
    st.stop()

try:
    decision_input = merge_compartments.build(
        fin_dir=fin_dir, mach_dir=mach_dir,
        machinery_source=machinery_source, usd_to_local=fx)
except Exception as exc:
    st.error(f"Merge failed: {exc}")
    st.stop()

cap = decision_input["financial_capacity"]
port = decision_input["portfolio"]
machines = decision_input["machines"]
ccy = decision_input["meta"]["currency"]
mdf = pd.DataFrame([{
    "Machine": f"{m['machine_id']} — {m['machine_name']}",
    "Risk": RISK_BADGE[m["risk_level"]],
    "P(fail, 90d)": m["p_failure_90d"],
    "RUL (days)": m.get("rul_days"),
    "Health index": m.get("health_index"),
    f"Expected loss ({ccy})": m["expected_cost"],
    f"Risk-adjusted exposure ({ccy})": m["adjusted_expected_cost"],
    f"Replacement cost ({ccy})": m["replacement_cost"],
    "Bottleneck": "yes" if m["is_bottleneck"] else "",
    "Baseline decision": m["baseline_recommendation"],
} for m in machines])


# ---------------------------------------------------------------------------
# Headline metrics
# ---------------------------------------------------------------------------

st.subheader("2 · Company snapshot")
c1, c2, c3, c4, c5 = st.columns(5)
c1.metric("Cash", f"{cap['cash']:,.0f} {ccy}")
c2.metric("Cash runway", f"{cap['cash_runway_months']} months")
c3.metric("Usable credit headroom", f"{cap['usable_credit_headroom']:,.0f} {ccy}")
c4.metric("Fleet 90-day exposure", f"{port['total_adjusted_expected_cost']:,.0f} {ccy}")
c5.metric("Insurance coverage gap", f"{port['coverage_gap']:,.0f} {ccy}",
          delta=None if port["coverage_gap"] == 0 else "uncovered",
          delta_color="inverse")

tab_risk, tab_cost, tab_fin, tab_top, tab_ai = st.tabs(
    ["🔎 Fleet risk", "💸 Machine costs", "🏦 Financial capacity",
     "🚨 Top risk & coverage", "🤖 AI decision report"])


with tab_risk:
    st.dataframe(
        mdf[["Machine", "Risk", "P(fail, 90d)", "RUL (days)", "Health index",
             f"Risk-adjusted exposure ({ccy})", "Bottleneck", "Baseline decision"]],
        use_container_width=True, hide_index=True,
        column_config={"P(fail, 90d)": st.column_config.ProgressColumn(
            "P(fail, 90d)", min_value=0.0, max_value=1.0, format="%.2f")})
    if HAS_PLOTLY:
        fig = px.bar(mdf, x="Machine", y=f"Risk-adjusted exposure ({ccy})",
                     color="Risk", title="Risk-adjusted 90-day exposure per machine",
                     color_discrete_map={v: c for v, c in zip(
                         RISK_BADGE.values(),
                         ["#d62728", "#ff7f0e", "#e6c229", "#2ca02c"])})
        st.plotly_chart(fig, use_container_width=True)
    else:
        st.bar_chart(mdf.set_index("Machine")[f"Risk-adjusted exposure ({ccy})"])

with tab_cost:
    st.dataframe(
        mdf[["Machine", f"Expected loss ({ccy})",
             f"Risk-adjusted exposure ({ccy})", f"Replacement cost ({ccy})"]],
        use_container_width=True, hide_index=True)
    if HAS_PLOTLY:
        melted = mdf.melt(id_vars="Machine",
                          value_vars=[f"Risk-adjusted exposure ({ccy})",
                                      f"Replacement cost ({ccy})"],
                          var_name="Cost type", value_name=ccy)
        st.plotly_chart(px.bar(melted, x="Machine", y=ccy, color="Cost type",
                               barmode="group",
                               title="Expected exposure vs replacement cost"),
                        use_container_width=True)

with tab_fin:
    a, b = st.columns(2)
    with a:
        st.markdown(f"""
| Financial capability | Value |
|---|---|
| Company | {cap['company']} |
| Cash | {cap['cash']:,.0f} {ccy} |
| Avg monthly operating outflow | {cap['avg_monthly_operating_outflow']:,.0f} {ccy} |
| Cash runway | {cap['cash_runway_months']} months (policy floor {cap['min_runway_months']}) |
| Credit limit / used | {cap['credit_limit']:,.0f} / {cap['credit_used']:,.0f} {ccy} |
| Usable credit headroom | {cap['usable_credit_headroom']:,.0f} {ccy} (cap {cap['max_credit_utilization']:.0%} utilization) |
| Insurance annual premium | {cap['insurance_total_annual_premium']:,.0f} {ccy} |
| Insurance coverage limit | {cap['insurance_total_coverage_limit']:,.0f} {ccy} |
| Typical deductible | {cap['median_deductible']:,.0f} {ccy} |
| EBITDA margin | {(cap['ebitda_margin'] or 0):.1%} |
| Interest coverage | {cap['interest_coverage_ratio'] if cap['interest_coverage_ratio'] is not None else 'n/a'} |
""")
    with b:
        cap_df = pd.DataFrame({
            "Source": ["Cash", "Usable credit headroom", "Insurance limit",
                       "Fleet 90-day exposure"],
            ccy: [cap["cash"], cap["usable_credit_headroom"],
                  cap["insurance_total_coverage_limit"],
                  port["total_adjusted_expected_cost"]]})
        if HAS_PLOTLY:
            st.plotly_chart(px.bar(cap_df, x="Source", y=ccy, color="Source",
                                   title="Financial capacity vs fleet exposure"),
                            use_container_width=True)
        else:
            st.bar_chart(cap_df.set_index("Source"))

with tab_top:
    top = machines[0]
    st.markdown(f"## 🚨 {top['machine_id']} — {top['machine_name']}")
    st.markdown(f"**Risk level:** {RISK_BADGE[top['risk_level']]} · "
                f"**P(failure, 90d):** {top['p_failure_90d']:.0%} · "
                f"**RUL:** {top.get('rul_days', 'n/a')} days"
                + (f" · **Health index:** {top['health_index']}"
                   if top.get("health_index") is not None else ""))
    x, y = st.columns(2)
    x.metric("Risk-adjusted exposure", f"{top['adjusted_expected_cost']:,.0f} {ccy}")
    y.metric("Replacement cost", f"{top['replacement_cost']:,.0f} {ccy}")

    st.markdown("### How you can cover it, given your finances")
    for name, s in top["strategies"].items():
        icon = "✅" if s["feasible"] and not s.get("low_value") else (
            "⚠️" if s["feasible"] else "❌")
        st.markdown(f"{icon} **{name.replace('_', ' ')}** — {s['note']}")
    st.success(f"**Baseline recommendation: {top['baseline_recommendation'].replace('_', ' ')}** "
               f"— {top['baseline_reason']}")
    st.markdown("### Portfolio coverage gap")
    st.markdown(
        f"Fleet 90-day exposure **{port['total_adjusted_expected_cost']:,.0f} {ccy}** vs "
        f"insurance limit **{port['insurance_coverage_limit']:,.0f} {ccy}** → gap "
        f"**{port['coverage_gap']:,.0f} {ccy}**. Critical machines: "
        f"{', '.join(port['critical_machines']) or 'none'}.")

with tab_ai:
    st.markdown("The merged output of both compartments is sent to a local "
                "**Qwen** model (via Ollama), acting as the head of decision "
                "making and reporting. It validates or overrides the baseline "
                "rules and writes the management report.")
    with st.expander("Show the exact JSON sent to the model"):
        st.json(decision_input, expanded=False)

    if st.button("🧠 Generate decision report", type="primary"):
        model = qwen_agent.resolve_model(ollama_url, model_pref)
        if model is None:
            st.warning("Ollama unreachable — showing the rule-based fallback "
                       "report instead.")
            report = qwen_agent.fallback_report(decision_input)
            engine = "rule-based fallback"
        else:
            st.info(f"Asking **{model}** … (a 14B model can take a few minutes)")
            try:
                placeholder = st.empty()
                chunks: list[str] = []
                for token in qwen_agent.chat_stream(
                        qwen_agent.build_messages(decision_input),
                        model, ollama_url):
                    chunks.append(token)
                    placeholder.markdown(qwen_agent.strip_think("".join(chunks)) + " ▌")
                report = qwen_agent.strip_think("".join(chunks))
                placeholder.empty()
                engine = model
            except Exception as exc:
                st.warning(f"LLM call failed ({exc}) — rule-based fallback used.")
                report = qwen_agent.fallback_report(decision_input)
                engine = "rule-based fallback"

        st.session_state.report = report
        st.session_state.engine = engine

    if "report" in st.session_state:
        st.caption(f"Engine: {st.session_state.engine}")
        st.markdown(st.session_state.report)
        st.download_button("⬇️ Download report (markdown)",
                           st.session_state.report,
                           file_name="decision_report.md")
        out = merge_compartments.OUTPUT_DIR
        out.mkdir(parents=True, exist_ok=True)
        (out / "decision_report.md").write_text(st.session_state.report,
                                                encoding="utf-8")
        (out / "decision_input.json").write_text(
            json.dumps(decision_input, indent=2), encoding="utf-8")
