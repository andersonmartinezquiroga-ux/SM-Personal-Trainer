@echo off
cd /d "%~dp0"
py -3 activate_work.py --interactive --model qwen3:4b
pause
