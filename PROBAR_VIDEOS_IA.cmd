@echo off
title Trujillo 360 - Pruebas de videos
set "PYTHONUTF8=1"
cd /d "%~dp0"
"vision\.venv-rtx\Scripts\python.exe" -u "vision\benchmark_videos.py" --open-report
if errorlevel 1 pause
