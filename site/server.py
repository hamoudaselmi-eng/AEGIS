"""Local demo server for the AEGIS page.

Serves site/index.html and adds two live capabilities the static file can't do:

  POST /api/generate  -> merge both compartments, run the Qwen head (Ollama),
                         save + return the decision report
  POST /api/upload    -> accept new financial documents and/or machinery CSVs,
                         run both compartments on them, rebuild site_data.js

Run from the repo root:
    python site/server.py           # then open http://localhost:8501-free port shown

Requires: pip install flask (included in requirements.txt).
"""

from __future__ import annotations

import json
import shutil
import sys
import tempfile
import traceback
from pathlib import Path

from flask import Flask, jsonify, request, send_from_directory

SITE = Path(__file__).resolve().parent
REPO = SITE.parents[0]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(SITE))
sys.path.insert(0, str(REPO / "financial"))
sys.path.insert(0, str(REPO / "mechanical"))

import build_site_data as bsd                      # noqa: E402
from decision_agent import merge_compartments, qwen_agent  # noqa: E402

app = Flask(__name__)

# Current data locations (start on the bundled demo data; uploads swap them).
STATE = {
    "fin_dir": bsd.FIN,
    "rfa_raw": bsd.RFA_RAW,
    "rfa_proc": bsd.RFA_PROC,
}
WORK = Path(tempfile.mkdtemp(prefix="aegis_"))


def rebuild_site_data() -> None:
    data = bsd.build(fin_dir=STATE["fin_dir"],
                     rfa_raw=STATE["rfa_raw"],
                     rfa_proc=STATE["rfa_proc"])
    bsd.write_js(data)


# ---------------------------------------------------------------- static ----

@app.get("/")
def index():
    return send_from_directory(SITE, "index.html")


@app.get("/site_data.js")
def site_data():
    if not (SITE / "site_data.js").exists():
        rebuild_site_data()
    return send_from_directory(SITE, "site_data.js")


# ------------------------------------------------------------- generate ----

@app.post("/api/generate")
def generate():
    cfg = request.get_json(silent=True) or {}
    try:
        payload = merge_compartments.build(
            fin_dir=STATE["fin_dir"],
            mach_dir=STATE["rfa_proc"],
            machinery_source=cfg.get("machinery_source", "sensor"),
            usd_to_local=float(cfg.get("fx", merge_compartments.DEFAULT_USD_TO_LOCAL)),
        )
        merge_compartments.save(payload)
        if cfg.get("no_llm"):
            report, engine = qwen_agent.fallback_report(payload), "rule-based (forced)"
        else:
            report, engine = qwen_agent.generate_report(
                payload,
                base_url=cfg.get("ollama_url", qwen_agent.DEFAULT_BASE_URL),
                preferred_model=cfg.get("model", qwen_agent.DEFAULT_MODEL),
            )
        out = merge_compartments.OUTPUT_DIR / "decision_report.md"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(report, encoding="utf-8")
        rebuild_site_data()  # embed the fresh report for future loads
        return jsonify({"ok": True, "engine": engine, "report_md": report})
    except Exception as exc:
        traceback.print_exc()
        return jsonify({"ok": False, "error": f"{type(exc).__name__}: {exc}"}), 500


# --------------------------------------------------------------- upload ----

@app.post("/api/upload")
def upload():
    fin_files = request.files.getlist("financial")
    registry = request.files.get("registry")
    sensor_files = request.files.getlist("sensors")
    maintenance = request.files.get("maintenance")
    done: list[str] = []
    try:
        if fin_files:
            import extract_to_mvp
            import kpi_engine
            src = WORK / "source_documents"
            out = WORK / "financial_out"
            if src.exists():
                shutil.rmtree(src)
            src.mkdir(parents=True)
            out.mkdir(parents=True, exist_ok=True)
            for f in fin_files:
                f.save(src / Path(f.filename).name)
            extract_to_mvp.run(src, out)
            kpi_engine.run(out)
            STATE["fin_dir"] = out
            done.append(f"{len(fin_files)} financial documents processed")

        if registry and sensor_files:
            from step2_normalization import risk_normalization
            from step3a_ranking import portfolio_ranking
            root = WORK / "machinery"
            raw, proc = root / "raw", root / "processed"
            if root.exists():
                shutil.rmtree(root)
            (raw / "sensors").mkdir(parents=True)
            proc.mkdir(parents=True)
            registry.save(raw / "machine_registry.csv")
            for f in sensor_files:
                f.save(raw / "sensors" / Path(f.filename).name)
            if maintenance:
                maintenance.save(raw / "maintenance_logs.csv")
            risk_normalization.run(raw, proc)
            portfolio_ranking.run(raw, proc)
            STATE["rfa_raw"], STATE["rfa_proc"] = raw, proc
            done.append(f"machinery pipeline run on {len(sensor_files)} sensor streams")

        if not done:
            return jsonify({"ok": False,
                            "error": "no usable files — send financial documents "
                                     "and/or registry + sensor CSVs"}), 400
        rebuild_site_data()
        return jsonify({"ok": True, "done": done})
    except Exception as exc:
        traceback.print_exc()
        return jsonify({"ok": False, "error": f"{type(exc).__name__}: {exc}"}), 500


@app.post("/api/reset")
def reset():
    STATE.update(fin_dir=bsd.FIN, rfa_raw=bsd.RFA_RAW, rfa_proc=bsd.RFA_PROC)
    rebuild_site_data()
    return jsonify({"ok": True})


if __name__ == "__main__":
    if not (SITE / "site_data.js").exists():
        print("building initial site_data.js ...")
        rebuild_site_data()
    print("\n  AEGIS demo server ->  http://localhost:8000\n")
    app.run(host="127.0.0.1", port=8000, debug=False)
