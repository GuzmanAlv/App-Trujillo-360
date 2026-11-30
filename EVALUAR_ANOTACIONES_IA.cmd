@echo off
set "PYTHONUTF8=1"
cd /d "%~dp0"
"vision\.venv-rtx\Scripts\python.exe" "vision\evaluate_annotations.py" --open-report
if errorlevel 1 pause
