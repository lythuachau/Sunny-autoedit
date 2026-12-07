@echo off
setlocal EnableExtensions
chcp 65001 >nul
cd /d "%~dp0"

if defined SSH_CONNECTION set "SUNNY_NONINTERACTIVE=1"
if defined SSH_CLIENT set "SUNNY_NONINTERACTIVE=1"
if defined CAPCUT_NONINTERACTIVE set "SUNNY_NONINTERACTIVE=1"

set "PYTHON=%~dp0.venv\Scripts\python.exe"
if not exist "%PYTHON%" (
    echo [ERROR] Chua co moi truong .venv. Hay chay Cai_Moi_Truong.bat truoc.
    if not defined SUNNY_NONINTERACTIVE pause
    exit /b 1
)

if not defined SUNNY_EDITOR_PORT set "SUNNY_EDITOR_PORT=8782"
set "NO_BROWSER=0"
if defined SUNNY_NONINTERACTIVE set "NO_BROWSER=1"
if /I "%~1"=="--no-browser" (
    set "NO_BROWSER=1"
    shift
)

powershell.exe -NoLogo -NoProfile -NonInteractive -ExecutionPolicy Bypass -Command "try { $r = Invoke-RestMethod -Uri 'http://127.0.0.1:%SUNNY_EDITOR_PORT%/api/health' -TimeoutSec 2; if ($r.application -eq 'SunnyTool') { exit 0 } } catch {}; exit 1" >nul 2>&1
if not errorlevel 1 (
    echo [OK] Sunny Editor Studio dang chay tai http://127.0.0.1:%SUNNY_EDITOR_PORT%/editor
    if "%NO_BROWSER%"=="0" start "" "http://127.0.0.1:%SUNNY_EDITOR_PORT%/editor"
    exit /b 0
)

if "%NO_BROWSER%"=="0" (
    start "" /B powershell.exe -NoLogo -NoProfile -NonInteractive -ExecutionPolicy Bypass -Command "for ($i=0; $i -lt 30; $i++) { Start-Sleep -Milliseconds 500; try { $r = Invoke-RestMethod -Uri 'http://127.0.0.1:%SUNNY_EDITOR_PORT%/api/health' -TimeoutSec 1; if ($r.application -eq 'SunnyTool') { Start-Process 'http://127.0.0.1:%SUNNY_EDITOR_PORT%/editor'; break } } catch {} }"
)

echo [INFO] Dang khoi dong Sunny Editor Studio tai http://127.0.0.1:%SUNNY_EDITOR_PORT%/editor ...
"%PYTHON%" -B -m core.jewelry.web_studio --mode editor-local --port %SUNNY_EDITOR_PORT% %1 %2 %3 %4 %5 %6 %7 %8 %9
set "RESULT=%ERRORLEVEL%"
if not "%RESULT%"=="0" (
    echo [ERROR] Sunny Editor Studio dung voi ma loi %RESULT%.
    if not defined SUNNY_NONINTERACTIVE pause
)
exit /b %RESULT%
