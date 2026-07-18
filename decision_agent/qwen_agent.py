"""Step 4b — LLM decision head (Qwen via Ollama).

Takes the merged `decision_input.json` (machinery risk x financial capacity),
asks a local Qwen model (default `qwen3:14b`) to act as the head of decision
making: validate or override the rule-based baseline recommendations, decide
how to cover the top risks within the company's financial capabilities, and
write the management report.

If Ollama is unreachable (or no Qwen model is installed) it degrades to a
deterministic rule-based report so the demo never breaks.
"""

from __future__ import annotations

import json
import os
import re
from typing import Any, Generator

import requests

DEFAULT_BASE_URL = os.environ.get("OLLAMA_URL", "http://localhost:11434")
DEFAULT_MODEL = os.environ.get("QWEN_MODEL", "qwen3:14b")
REQUEST_TIMEOUT = 900  # 14B on CPU can be slow; be patient

SYSTEM_PROMPT = """You are the head Risk-Financing Decision Agent of an industrial \
company. Two analysis compartments report to you:
1. A machinery compartment: sensor/condition-based machine risk (health, \
P(failure, 90d), remaining useful life, expected failure cost).
2. A financial compartment: document-based financial capacity (cash, runway, \
credit headroom, insurance portfolio, policy limits).

Your job: review their merged output, make the final financing decision per \
machine (self-insure / insure / replace / refinance / escalate), and write a \
clear management report. Rules:
- Never propose an action the financial constraints mark as infeasible.
- You may override a baseline recommendation, but state why.
- Quantify everything in the given currency; do not invent numbers not in the data.
- Be decisive but flag uncertainty, and end with the reminder that decisions \
require human approval.
"""

REPORT_INSTRUCTIONS = """Using the JSON above, write a management report in \
markdown with exactly these sections:

# Risk-Financing Decision Report
## 1. Executive summary
3-5 sentences: overall fleet risk, total exposure vs financial capacity, the single most urgent issue.
## 2. Decision table
A markdown table: Machine | Risk level | P(fail, 90d) | Expected exposure | Final decision | Funding source | Rationale (short).
## 3. Top risk deep-dive
The #1 ranked machine: why it is the top risk, the coverage plan you chose, exact costs, and why the alternatives were rejected given cash runway and credit headroom.
## 4. Portfolio coverage gap
Compare total expected exposure to the insurance coverage limit; state the gap and concretely how to close it within the available financial capacity.
## 5. Action plan
Numbered actions for the next 30 / 60 / 90 days with owner (maintenance, finance, insurance broker).
## 6. Caveats
Data limitations and the human-approval requirement.
"""


# --------------------------------------------------------------------------
# Ollama client helpers
# --------------------------------------------------------------------------

def list_models(base_url: str = DEFAULT_BASE_URL) -> list[str]:
    try:
        r = requests.get(f"{base_url}/api/tags", timeout=5)
        r.raise_for_status()
        return [m["name"] for m in r.json().get("models", [])]
    except Exception:
        return []


def resolve_model(base_url: str = DEFAULT_BASE_URL,
                  preferred: str = DEFAULT_MODEL) -> str | None:
    """Exact match first, then any installed qwen tag, else None."""
    models = list_models(base_url)
    if not models:
        return None
    if preferred in models:
        return preferred
    base = preferred.split(":")[0]
    for name in models:
        if name.startswith(base):
            return name
    for name in models:
        if "qwen" in name.lower():
            return name
    return models[0]  # last resort: any local model beats no model


def strip_think(text: str) -> str:
    """Remove Qwen3 <think>...</think> reasoning blocks."""
    return re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL).strip()


def chat_stream(messages: list[dict[str, str]],
                model: str,
                base_url: str = DEFAULT_BASE_URL,
                temperature: float = 0.3) -> Generator[str, None, None]:
    payload = {
        "model": model,
        "messages": messages,
        "stream": True,
        "options": {"temperature": temperature, "num_ctx": 16384},
    }
    with requests.post(f"{base_url}/api/chat", json=payload,
                       stream=True, timeout=REQUEST_TIMEOUT) as r:
        r.raise_for_status()
        for line in r.iter_lines():
            if not line:
                continue
            chunk = json.loads(line)
            token = chunk.get("message", {}).get("content", "")
            if token:
                yield token
            if chunk.get("done"):
                break


def chat(messages: list[dict[str, str]], model: str,
         base_url: str = DEFAULT_BASE_URL, temperature: float = 0.3) -> str:
    return strip_think("".join(chat_stream(messages, model, base_url, temperature)))


# --------------------------------------------------------------------------
# Report generation
# --------------------------------------------------------------------------

def _slim(decision_input: dict[str, Any]) -> dict[str, Any]:
    """Compact copy of the payload to keep the prompt inside the context window."""
    slim = json.loads(json.dumps(decision_input))
    for m in slim.get("machines", []):
        for s in m.get("strategies", {}).values():
            s.pop("indicative_premium", None)
    return slim


def build_messages(decision_input: dict[str, Any]) -> list[dict[str, str]]:
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": "MERGED ANALYSIS INPUT:\n```json\n"
                                    + json.dumps(_slim(decision_input), indent=1)
                                    + "\n```\n\n" + REPORT_INSTRUCTIONS},
    ]


def fallback_report(decision_input: dict[str, Any]) -> str:
    """Deterministic report when no LLM is available."""
    cap = decision_input["financial_capacity"]
    port = decision_input["portfolio"]
    ccy = decision_input["meta"]["currency"]
    machines = decision_input["machines"]
    top = machines[0]

    rows = "\n".join(
        f"| {m['machine_id']} {m['machine_name']} | {m['risk_level']} | "
        f"{m['p_failure_90d']:.0%} | {m['adjusted_expected_cost']:,.0f} {ccy} | "
        f"{m['baseline_recommendation']} | {m['baseline_reason']} |"
        for m in machines
    )
    crit = ", ".join(port["critical_machines"]) or "none"
    return f"""# Risk-Financing Decision Report (rule-based fallback — LLM offline)

## 1. Executive summary
The fleet of {port['machine_count']} machines carries a total risk-adjusted expected
cost of **{port['total_adjusted_expected_cost']:,.0f} {ccy}** over the next 90 days,
against cash of {cap['cash']:,.0f} {ccy} ({cap['cash_runway_months']} months runway)
and usable credit headroom of {cap['usable_credit_headroom']:,.0f} {ccy}.
Critical machines: {crit}. The most urgent exposure is **{top['machine_id']}
({top['machine_name']})** at {top['adjusted_expected_cost']:,.0f} {ccy}.

## 2. Decision table
| Machine | Risk | P(fail, 90d) | Expected exposure | Decision | Rationale |
|---|---|---|---|---|---|
{rows}

## 3. Top risk deep-dive
**{top['machine_id']} ({top['machine_name']})** — P(failure, 90d)
{top['p_failure_90d']:.0%}, RUL {top.get('rul_days', 'n/a')} days, expected exposure
{top['adjusted_expected_cost']:,.0f} {ccy}, replacement cost
{top['replacement_cost']:,.0f} {ccy}.
Chosen cover: **{top['baseline_recommendation']}** — {top['baseline_reason']}.
Strategy feasibility:
{chr(10).join('- **' + k + '**: ' + v['note'] for k, v in top['strategies'].items())}

## 4. Portfolio coverage gap
Total expected exposure {port['total_adjusted_expected_cost']:,.0f} {ccy} vs insurance
coverage limit {port['insurance_coverage_limit']:,.0f} {ccy} → **coverage gap
{port['coverage_gap']:,.0f} {ccy}**. Close it by raising policy limits on the top-ranked
machines and reserving cash only where exposure sits below the deductible.

## 5. Action plan
1. (30d) Address {top['machine_id']} via {top['baseline_recommendation']} — owner: finance + maintenance.
2. (30d) Get standalone quotes for all machines marked "insure" — owner: insurance broker.
3. (60d) Re-run sensor risk pipeline; verify RUL trends on critical machines — owner: maintenance.
4. (90d) Renegotiate blanket policy limit to close the {port['coverage_gap']:,.0f} {ccy} gap — owner: finance.

## 6. Caveats
Rule-based output (no LLM review). Figures are decision-support estimates from
synthetic/extracted documents. **All decisions require human approval.**
"""


def generate_report(decision_input: dict[str, Any],
                    base_url: str = DEFAULT_BASE_URL,
                    preferred_model: str = DEFAULT_MODEL) -> tuple[str, str]:
    """Returns (report_markdown, engine_used)."""
    model = resolve_model(base_url, preferred_model)
    if model is None:
        return fallback_report(decision_input), "rule-based fallback (Ollama offline)"
    try:
        report = chat(build_messages(decision_input), model, base_url)
        if not report.strip():
            raise ValueError("empty LLM response")
        return report, model
    except Exception as exc:
        report = fallback_report(decision_input)
        return report, f"rule-based fallback ({type(exc).__name__}: {exc})"
