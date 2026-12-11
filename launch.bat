@echo off
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
  echo [VESTIGE] Error: Virtual environment not found at .venv\Scripts\python.exe
  pause
  exit /b 1
)

set VESTIGE_HOST=127.0.0.1
if "%VESTIGE_PORT%"=="" set VESTIGE_PORT=5050

echo.
echo  VESTIGE - Mobile Interaction Forensics
echo  Starting local forensic workstation on http://%VESTIGE_HOST%:%VESTIGE_PORT%/
echo  Press Ctrl+C to stop.
echo.

start "" "http://%VESTIGE_HOST%:%VESTIGE_PORT%/"
".venv\Scripts\python.exe" -m dashboard.app
endlocal
