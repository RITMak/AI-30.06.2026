@echo off
cd /d "%~dp0"
call kill_port.bat 8080
timeout /t 1 /nobreak >nul
py -3 chat_server.py
pause