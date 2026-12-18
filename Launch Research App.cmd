@echo off
cd /d "%~dp0"
echo Starting U.S. Macroeconomic Research Platform on http://127.0.0.1:8765 ...
where py >nul 2>nul
if %ERRORLEVEL% EQU 0 (
    py scripts\local_app.py
) else (
    python scripts\local_app.py
)
pause
