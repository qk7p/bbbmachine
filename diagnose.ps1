$ErrorActionPreference = "Stop"
& (Join-Path $PSScriptRoot ".venv\Scripts\python.exe") (Join-Path $PSScriptRoot "diagnose.py") @args
