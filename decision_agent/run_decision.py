"""Step 4 CLI — merge both compartments, run the Qwen decision head, save the report.

Usage:
    python decision_agent/run_decision.py                # sensor risk + qwen3:14b
    python decision_agent/run_decision.py --no-llm       # rule-based only
    python decision_agent/run_decision.py --model qwen3:14b --fx 3.1
    python decision_agent/run_decision.py --machinery-source documents
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from decision_agent import merge_compartments, qwen_agent  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--machinery-source", choices=["sensor", "documents"],
                        default="sensor")
    parser.add_argument("--fx", type=float,
                        default=merge_compartments.DEFAULT_USD_TO_LOCAL)
    parser.add_argument("--model", default=qwen_agent.DEFAULT_MODEL)
    parser.add_argument("--ollama-url", default=qwen_agent.DEFAULT_BASE_URL)
    parser.add_argument("--no-llm", action="store_true",
                        help="skip Ollama and use the rule-based report")
    args = parser.parse_args()

    print("== Step 4a: merging compartments ==")
    payload = merge_compartments.build(machinery_source=args.machinery_source,
                                       usd_to_local=args.fx)
    in_path = merge_compartments.save(payload)
    print(f"decision input  -> {in_path}")

    print("== Step 4b: decision head ==")
    if args.no_llm:
        report, engine = qwen_agent.fallback_report(payload), "rule-based (forced)"
    else:
        report, engine = qwen_agent.generate_report(payload, args.ollama_url, args.model)
    print(f"engine: {engine}")

    out_path = merge_compartments.OUTPUT_DIR / "decision_report.md"
    out_path.write_text(report, encoding="utf-8")
    print(f"decision report -> {out_path}")
    print("\n" + report[:1200] + ("\n... (truncated, see file)" if len(report) > 1200 else ""))


if __name__ == "__main__":
    main()
