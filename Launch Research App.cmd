@echo off
setlocal EnableExtensions
set "NoDefaultCurrentDirectoryInExePath=1"
set "APP_ROOT=%~dp0"
cd /d "%SystemRoot%\System32"

echo Starting U.S. Macroeconomic Research Platform (copy the authenticated #token=... URL printed below) ...
if exist "%SystemRoot%\py.exe" (
    "%SystemRoot%\py.exe" -3 -P "%APP_ROOT%scripts\local_app.py"
) else (
    for /f "delims=" %%I in ('"%SystemRoot%\System32\where.exe" python.exe 2^>nul') do (
        set "PY_EXE=%%~fI"
        goto :run_py
    )
    echo Python 3.11+ was not found on PATH. Install Python from python.org and retry.
    pause
    exit /b 1
    :run_py
    "%PY_EXE%" -P "%APP_ROOT%scripts\local_app.py"
)
pause
