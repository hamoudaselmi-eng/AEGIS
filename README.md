# AI Risk-Financing Agent for Industrial Machinery

An end-to-end decision-support platform that answers one question for a factory:

> **Which machine is most likely to fail, what will it cost, and how should we
> pay for that risk given our actual financial capabilities?**

Two analysis modules feed a local-LLM decision head (**Qwen via Ollama**), a
**Streamlit dashboard**, and a **control-room demo page**.

```
                 ┌──────────────────────────┐
 sensor streams  │  MECHANICAL MODULE       │  health index, P(fail, 90d),
 registry ──────▶│  mechanical/             │─ RUL, expected cost, ranking
 maint. logs     └──────────────────────────┘           │
                                                        ▼
                 ┌──────────────────────────┐  ┌────────────────────┐  ┌─────────────────┐
 20 financial    │  FINANCIAL MODULE        │  │  DECISION AGENT    │  │  dashboard/     │
 documents ─────▶│  financial/              │─▶│  merge + Qwen LLM  │─▶│  site/          │
 (xlsx/pdf/docx) │  extraction + KPI engine │  │  decision_agent/   │  │  (two demo UIs) │
                 └──────────────────────────┘  └────────────────────┘  └─────────────────┘
```

## Repository layout

```
data/
├── financial_documents/    the 20 source company documents (input, financial side)
├── financial_processed/    8 standardized MVP files + financial & machine KPIs (generated)
├── machinery_raw/          machine registry, sensor streams, maintenance logs (input, mechanical side)
└── machinery_processed/    normalized risk, portfolio ranking, affordability KPIs (generated)

mechanical/                 maintenance module: data generation -> sensor normalization
                            -> health/P(failure)/RUL -> portfolio ranking (+ tests/)
financial/                  financial module: document extraction -> MVP files
                            -> financial & machine KPI engine, PDF->Excel converter
decision_agent/             merge layer + Qwen (Ollama) decision head + CLI
dashboard/                  Streamlit app (upload or demo mode, AI report)
site/                       control-room demo page + local server (uploads, live Qwen)
```

Module details live in `mechanical/README.md`, `mechanical/data_dictionary.md`,
`financial/README.md` and `financial/docs/`.

## Quickstart

```bash
python -m venv venv
venv\Scripts\activate                    # Linux/mac: source venv/bin/activate
pip install -r requirements.txt

# regenerate everything from the raw inputs (outputs ship in the repo already)
python mechanical/pipeline.py            # mechanical: sensors -> risk -> ranking
python financial/extract_to_mvp.py       # financial: documents -> MVP files -> KPIs

# decision head (needs Ollama; use --no-llm for the rule-based fallback)
ollama pull qwen3:14b
python decision_agent/run_decision.py

# demo UIs
streamlit run dashboard/app.py           # interactive dashboard
python site/build_site_data.py           # bake numbers into the demo page
python site/server.py                    # live page -> http://localhost:8000
```

Windows shortcuts: `run_dashboard.bat`, `run_decision_agent.bat`.
Tests: `python -m pytest mechanical/tests/` and `python financial/test_kpis.py`.

## How the decision head works

The mechanical module turns each machine's sensor history into a health index,
P(failure, 90d), remaining useful life and an expected failure cost, then ranks
the fleet (bottlenecks ×2.5). The financial module reads the company documents
and distills cash, runway, credit headroom, insurance coverage and the
company's own risk-financing policy. The merge layer
(`decision_agent/merge_compartments.py`) re-evaluates four financing strategies
per machine against that capacity — self-insure, insure, replace, refinance —
with explicit, auditable rules. The merged JSON goes to a local Qwen model,
which may confirm or override the baselines with stated reasons and writes the
management report. Every output requires human approval.

## Notes

- Currencies: mechanical figures are USD, financial figures TND; the merge
  converts at a configurable rate (default 3.1 — sidebar or `--fx`).
- Model: default `qwen3:14b`; any installed Qwen tag is auto-detected
  (`QWEN_MODEL` / `OLLAMA_URL` env vars or the dashboard sidebar).
- OCR for scanned PDFs (optional): `pip install pytesseract pdf2image` plus the
  Tesseract desktop app on PATH. Native-text PDFs don't need it.

All data is realistic but fictional. Decision support only — not financial
advice; every recommendation requires human approval.
