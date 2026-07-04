@echo off
cd /d "%~dp0"
call kill_port.bat 8082
timeout /t 1 /nobreak >nul
py -3 reminder_server.py
pause