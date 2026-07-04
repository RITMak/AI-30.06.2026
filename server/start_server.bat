@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo Starting MCP Task Manager Server...
py -u main.py
pause
