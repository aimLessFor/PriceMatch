@echo off
setlocal
cd /d "%~dp0"
if not exist ".env.windows" exit /b 1
docker compose --env-file .env.windows -p pricematch-django-local -f compose.windows.yaml stop
pause
