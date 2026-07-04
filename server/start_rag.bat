@echo off
cd /d "%~dp0"
call kill_port.bat 9090
timeout /t 1 /nobreak >nul
echo Starting RAG Embedding Server...
start "RAG Server" cmd /k "py embed_server.py"
echo.
echo ========================================
echo   RAG Server started!
echo   http://localhost:9090
echo ========================================