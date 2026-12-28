@echo off
rem ---- dynamic LAN IP and live model name from /v1/models; fallback to %~1 ----
set "LAN_IP=127.0.0.1"
set "MODEL_NAME="
for /f "usebackq tokens=1,* delims==" %%a in (`powershell -NoProfile -ExecutionPolicy Bypass -File "C:\AI\bat\_api_info.ps1"`) do set "%%a=%%b"
if not defined MODEL_NAME set "MODEL_NAME=%~1"
set "LAN_URL=http://%LAN_IP%:18301/v1"
exit /b 0
