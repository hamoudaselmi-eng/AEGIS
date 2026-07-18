# Removes generated caches and editor junk before pushing to GitHub.
# (These are also in .gitignore, so git would skip them anyway — this just
#  keeps the local folder clean.)
# Run from the repo root:  .\cleanup.ps1

$root = $PSScriptRoot

Get-ChildItem $root -Recurse -Directory -Force |
  Where-Object { $_.Name -in "__pycache__", ".pytest_cache", ".vscode", ".ipynb_checkpoints" } |
  ForEach-Object { Write-Host "removing $($_.FullName)"; Remove-Item $_.FullName -Recurse -Force }

Get-ChildItem $root -Recurse -File -Force -Include *.pyc, *.pyo, Thumbs.db, .DS_Store |
  ForEach-Object { Write-Host "removing $($_.FullName)"; Remove-Item $_.FullName -Force }

Write-Host "`nclean. ready for: git add . && git commit" -ForegroundColor Green
