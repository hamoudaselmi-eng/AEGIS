# ============================================================================
# One-time repository reorganization.
# Run ONCE from the repo root:   .\reorganize.ps1
#
# Old layout                          New layout
# ----------                          ----------
# Project/src/                   ->   financial/            (financial module)
# Project/data/source_documents  ->   data/financial_documents/
# Project/output/generated_mvp_files -> data/financial_processed/
# risk-financing-agent/src/      ->   mechanical/           (maintenance module)
# risk-financing-agent/tests/    ->   mechanical/tests/
# risk-financing-agent/data/raw  ->   data/machinery_raw/
# risk-financing-agent/data/processed -> data/machinery_processed/
#
# Everything else generated/duplicated is deleted. The code has already been
# updated to the new paths.
# ============================================================================

$ErrorActionPreference = "Stop"
$R = $PSScriptRoot
Set-Location $R

if (-not (Test-Path "$R\Project") -or -not (Test-Path "$R\risk-financing-agent")) {
    Write-Host "Nothing to do - already reorganized (Project/ or risk-financing-agent/ not found)." -ForegroundColor Yellow
    exit 0
}

Write-Host "== 1/5 creating data/ ==" -ForegroundColor Cyan
New-Item -ItemType Directory -Force -Path "$R\data" | Out-Null
Move-Item "$R\Project\data\source_documents"        "$R\data\financial_documents"
Move-Item "$R\Project\data\document_manifest.json"  "$R\data\financial_documents\document_manifest.json"
Move-Item "$R\Project\output\generated_mvp_files"   "$R\data\financial_processed"
Move-Item "$R\risk-financing-agent\data\raw"        "$R\data\machinery_raw"
Move-Item "$R\risk-financing-agent\data\processed"  "$R\data\machinery_processed"

Write-Host "== 2/5 creating financial/ ==" -ForegroundColor Cyan
Move-Item "$R\Project\src"        "$R\financial"
Move-Item "$R\Project\README.md"  "$R\financial\README.md"

Write-Host "== 3/5 creating mechanical/ ==" -ForegroundColor Cyan
Move-Item "$R\risk-financing-agent\src"                 "$R\mechanical"
Move-Item "$R\risk-financing-agent\tests"               "$R\mechanical\tests"
Move-Item "$R\risk-financing-agent\README.md"           "$R\mechanical\README.md"
Move-Item "$R\risk-financing-agent\data_dictionary.md"  "$R\mechanical\data_dictionary.md"

Write-Host "== 4/5 deleting leftovers ==" -ForegroundColor Cyan
# Old shells (bat/sh launchers, per-module requirements, QA previews, converted
# excel, caches, editor config) - all either regenerated or replaced by the
# root-level README/requirements.
Remove-Item -Recurse -Force "$R\Project"
Remove-Item -Recurse -Force "$R\risk-financing-agent"
Get-ChildItem $R -Recurse -Directory -Force |
  Where-Object { $_.Name -in "__pycache__", ".pytest_cache", ".vscode", ".ipynb_checkpoints" } |
  ForEach-Object { Remove-Item $_.FullName -Recurse -Force -ErrorAction SilentlyContinue }

Write-Host "== 5/5 verify ==" -ForegroundColor Cyan
$expect = @(
  "data\financial_documents\06_balance_sheet.xlsx",
  "data\financial_processed\financial_kpis.json",
  "data\machinery_raw\machine_registry.csv",
  "data\machinery_processed\portfolio_ranking.csv",
  "financial\extract_to_mvp.py",
  "financial\kpi_engine.py",
  "mechanical\pipeline.py",
  "mechanical\step2_normalization\risk_normalization.py",
  "mechanical\tests\conftest.py",
  "decision_agent\merge_compartments.py",
  "dashboard\app.py",
  "site\index.html"
)
$missing = $expect | Where-Object { -not (Test-Path "$R\$_") }
if ($missing) {
    Write-Host "MISSING after reorganization:" -ForegroundColor Red
    $missing | ForEach-Object { Write-Host "  $_" -ForegroundColor Red }
    exit 1
}
Write-Host ""
Write-Host "Reorganization complete. Smoke-test with:" -ForegroundColor Green
Write-Host "  python mechanical/pipeline.py"
Write-Host "  python financial/extract_to_mvp.py"
Write-Host "  python decision_agent/run_decision.py --no-llm"
Write-Host "  python site/build_site_data.py"
