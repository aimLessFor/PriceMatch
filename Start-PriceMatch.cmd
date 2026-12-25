@echo off
setlocal
cd /d "%~dp0"
echo [1/3] Checking Docker Desktop...
docker info >nul 2>&1
if errorlevel 1 (
  echo Start Docker Desktop in Linux containers mode, wait until it is ready, then try again.
  goto fail
)
if not exist ".env.windows" (
  powershell.exe -NoProfile -Command "$ErrorActionPreference='Stop'; $p=[guid]::NewGuid().ToString('N'); $k=[guid]::NewGuid().ToString('N')+[guid]::NewGuid().ToString('N'); @(('PM_LOCAL_PASS='+$p),('PM_LOCAL_SECRET='+$k)) | Set-Content -Encoding Ascii -Path '.env.windows'"
  if errorlevel 1 goto fail
)
set "PM_LOCAL_PASS="
set "PM_LOCAL_SECRET="
set "PM_CHROMIUM=1"
if /i "%~1"=="lite" set "PM_CHROMIUM=0"
set "stack=docker compose --env-file .env.windows -p pricematch-django-local -f compose.windows.yaml"
echo [2/3] Starting isolated PostgreSQL and building PriceMatch. First build may take several minutes.
%stack% up --build -d --wait
if errorlevel 1 (
  %stack% logs --tail 35 web
  goto fail
)
echo [3/3] PriceMatch is ready at http://127.0.0.1:5174/
start "" "http://127.0.0.1:5174/"
echo You can close this window. Run Stop-PriceMatch.cmd to stop the app.
pause
exit /b 0
:fail
echo Startup failed. Check the error above. Do not share .env.windows.
pause
exit /b 1
