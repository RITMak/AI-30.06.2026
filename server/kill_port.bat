@echo off
REM Kill process on specified port
REM Usage: call kill_port.bat 9090
setlocal
set PORT=%1
for /f "tokens=5" %%a in ('netstat -ano ^| findstr ":%PORT% "') do (
    if not "%%a"=="0" (
        taskkill /f /pid %%a >nul 2>&1
    )
)
endlocal