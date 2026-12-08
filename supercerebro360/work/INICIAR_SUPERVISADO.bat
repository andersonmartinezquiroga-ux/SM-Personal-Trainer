@echo off
cd /d "%~dp0"
py -3 guardian.py --root datos_work --model qwen3:4b
pause
