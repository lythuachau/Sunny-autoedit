@echo off
setlocal EnableExtensions
chcp 65001 >nul
cd /d "%~dp0"

if defined SSH_CONNECTION set "SUNNY_NONINTERACTIVE=1"
if defined SSH_CLIENT set "SUNNY_NONINTERACTIVE=1"
if defined CAPCUT_NONINTERACTIVE set "SUNNY_NONINTERACTIVE=1"

set "PYTHON=%~dp0.venv\Scripts\python.exe"
if exist "%PYTHON%" goto run_check

where py >nul 2>&1
if not errorlevel 1 (
    set "PYTHON=py -3"
    goto run_check
)
where python >nul 2>&1
if not errorlevel 1 (
    set "PYTHON=python"
    goto run_check
)

echo [ERROR] Chua tim thay .venv hoac Python tren may. Hay cai Python 3.12-3.14 va chay Cai_Moi_Truong.bat truoc.
if not defined SUNNY_NONINTERACTIVE pause
exit /b 1

:run_check
if defined SUNNY_NONINTERACTIVE (
    %PYTHON% "%~dp0scripts\check_environment.py" --no-gui %*
) else (
    %PYTHON% "%~dp0scripts\check_environment.py" --gui %*
)
set "RESULT=%ERRORLEVEL%"
if not defined SUNNY_NONINTERACTIVE pause
exit /b %RESULT%
