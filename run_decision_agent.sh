#!/usr/bin/env bash
cd "$(dirname "$0")"
python decision_agent/run_decision.py "$@"
