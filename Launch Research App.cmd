@echo off
setlocal EnableExtensions
set "NoDefaultCurrentDirectoryInExePath=1"
set "APP_ROOT=%~dp0"
cd /d "%SystemRoot%\System32"

set "BROWSER_ARG="
if "%~1"=="" set "BROWSER_ARG=--open-browser"
echo Starting U.S. Macroeconomic Research Platform ...
if exist "%APP_ROOT%.venv\Scripts\python.exe" (
    set "PY_EXE=%APP_ROOT%.venv\Scripts\python.exe"
    goto :run_py
)
if exist "%SystemRoot%\py.exe" (
    "%SystemRoot%\py.exe" -3 -P "%APP_ROOT%scripts\local_app.py" %BROWSER_ARG% %*
    goto :done
)
for /f "delims=" %%I in ('"%SystemRoot%\System32\where.exe" python.exe 2^>nul') do (
    set "PY_EXE=%%~fI"
    goto :run_py
)
set "PY_EXE=%USERPROFILE%\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe"
if not exist "%PY_EXE%" (
    echo Install Python 3.11+ with openpyxl and defusedxml to launch the app.
    pause
    exit /b 1
)
:run_py
"%PY_EXE%" -P "%APP_ROOT%scripts\local_app.py" %BROWSER_ARG% %*
:done
set "EXIT_CODE=%ERRORLEVEL%"
if "%~1"=="" pause
exit /b %EXIT_CODE%
