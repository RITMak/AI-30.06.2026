@echo off
cd /d "%~dp0"
echo ========================================
echo   RAG Evaluation
echo   Убедись, что RAG Embedding Server запущен (start_rag.bat)
echo ========================================
echo.
py rag_eval.py
pause