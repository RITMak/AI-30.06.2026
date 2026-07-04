@echo off
cd /d "%~dp0"
echo Killing all server processes...
call kill_port.bat 8080
call kill_port.bat 8081
call kill_port.bat 8082
call kill_port.bat 9090
timeout /t 2 /nobreak >nul

echo Starting Task Server...
start "Task Server" cmd /k "py -3 task_server.py"
timeout /t 2 /nobreak >nul
echo Starting Reminder Server...
start "Reminder Server" cmd /k "py -3 reminder_server.py"
timeout /t 2 /nobreak >nul
echo Starting Chat Server...
start "Chat Server" cmd /k "py -3 chat_server.py"
timeout /t 2 /nobreak >nul
echo Starting RAG Embedding Server...
start "RAG Server" cmd /k "py embed_server.py"

echo.
echo ========================================
echo   All servers started!
echo.
echo   Task Server     : http://localhost:8081
echo   Reminder Server : http://localhost:8082
echo   Chat Server     : http://localhost:8080
echo   RAG Server      : http://localhost:9090
echo ========================================
pause