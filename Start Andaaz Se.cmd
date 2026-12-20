@echo off
setlocal EnableExtensions
if not defined ANDAAZ_PORT set "ANDaaZ_PORT=8080"
pushd "%~dp0"
if errorlevel 1 exit /b 1

rem Use a portable Node.js installation if one is available locally.
where node >nul 2>nul
if errorlevel 1 (
  for /d %%D in (".tools\node-*-win-x64") do if exist "%%~fD\node.exe" set "PATH=%%~fD;%PATH%"
)
where python >nul 2>nul
if errorlevel 1 goto missing_python
where node >nul 2>nul
if errorlevel 1 goto missing_node
where npm.cmd >nul 2>nul
if errorlevel 1 goto missing_node

if not exist ".venv\Scripts\python.exe" (
  echo Creating Python environment...
  python -m venv .venv
  if errorlevel 1 goto failed
)
echo Installing or checking backend dependencies...
".venv\Scripts\python.exe" -m pip install -r backend\requirements.txt
if errorlevel 1 goto failed

pushd frontend
if errorlevel 1 goto failed
if not exist "node_modules\next\package.json" (
  echo Installing frontend dependencies...
  call npm.cmd ci
  if errorlevel 1 goto frontend_failed
)
echo Building the website...
set "ANDAAZ_STATIC_EXPORT=1"
set "NEXT_PUBLIC_SAME_ORIGIN=1"
call npm.cmd run build
if errorlevel 1 goto frontend_failed
popd

echo Starting Andaaz Se at http://127.0.0.1:%ANDAAZ_PORT%
echo Keep this window open while using the website. Press Ctrl+C to stop.
if not defined ANDAAZ_NO_BROWSER start "" /b powershell.exe -NoProfile -Command "$ErrorActionPreference='Stop'; for ($i=0; $i -lt 60; $i++) { try { $null = Invoke-RestMethod 'http://127.0.0.1:%ANDAAZ_PORT%/health' -TimeoutSec 1; Start-Process 'http://127.0.0.1:%ANDAAZ_PORT%'; exit } catch { Start-Sleep -Seconds 1 } }"
".venv\Scripts\python.exe" -m uvicorn main:app --app-dir backend --host 127.0.0.1 --port %ANDAAZ_PORT%
goto finished

:frontend_failed
popd
goto failed
:missing_python
echo Python 3.12 is required. Install it and enable Add Python to PATH.
goto failed
:missing_node
echo Node.js 22 is required. Install it and make sure npm is on PATH.
goto failed
:failed
echo Setup failed. Check the message above.
pause
:finished
popd
endlocal
