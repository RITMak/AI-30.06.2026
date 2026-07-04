@echo off
cd /d "%~dp0"
echo ==========================================
echo   Starting RAG Embedding Server
echo   http://localhost:9090
echo ==========================================
echo.
echo Make sure Ollama is running with: ollama serve
echo Model: nomic-embed-text
echo.
py embed_server.py
pause