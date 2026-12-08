@echo off
cd /d "%~dp0"
py -3 acceptance.py --autorizar-prueba --model qwen3:4b
pause
