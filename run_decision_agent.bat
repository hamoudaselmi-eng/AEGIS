@echo off
cd /d "%~dp0"
python decision_agent\run_decision.py %*
pause
