@echo off
cd /d "%~dp0"
call kill_port.bat 8081
timeout /t 1 /nobreak >nul
py -3 task_server.py
pause