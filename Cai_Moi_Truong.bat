@echo off
setlocal EnableExtensions
chcp 65001 >nul
cd /d "%~dp0"

if defined SSH_CONNECTION set "SUNNY_NONINTERACTIVE=1"
if defined SSH_CLIENT set "SUNNY_NONINTERACTIVE=1"
if defined CAPCUT_NONINTERACTIVE set "SUNNY_NONINTERACTIVE=1"

set "SUNNY_PY="
where py >nul 2>&1
if not errorlevel 1 (
    for %%V in (3.14 3.13 3.12) do (
        if not defined SUNNY_PY (
            py -%%V -E -c "import sys; raise SystemExit(0 if (3,12) <= sys.version_info[:2] < (3,15) else 1)" >nul 2>&1
            if not errorlevel 1 set "SUNNY_PY=py -%%V"
        )
    )
)
if not defined SUNNY_PY (
    where python >nul 2>&1
    if not errorlevel 1 (
        python -E -c "import sys; raise SystemExit(0 if (3,12) <= sys.version_info[:2] < (3,15) else 1)" >nul 2>&1
        if not errorlevel 1 set "SUNNY_PY=python"
    )
)

if not defined SUNNY_PY (
    echo [ERROR] Chua tim thay Python 3.12, 3.13 hoac 3.14 ^(64-bit^) tren may nay.
    echo Hay cai Python 3.12-3.14 tu https://www.python.org/downloads/windows/ ^(tick Add Python to PATH^), sau do chay lai Cai_Moi_Truong.bat.
    if not defined SUNNY_NONINTERACTIVE pause
    exit /b 1
)

echo [INFO] Dang tao .venv va cai dat thu vien tu requirements.lock.txt bang %SUNNY_PY%...
%SUNNY_PY% "%~dp0scripts\install_environment.py" %*
set "RESULT=%ERRORLEVEL%"
if not "%RESULT%"=="0" (
    echo [ERROR] Cai dat thu vien hoac kiem tra moi truong chua dat ^(ma loi %RESULT%^). Kiem tra Python va FFmpeg/FFprobe trong PATH.
)
if not defined SUNNY_NONINTERACTIVE pause
exit /b %RESULT%
