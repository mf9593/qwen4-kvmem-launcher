@echo off
title Qwen4 KVMem 256K - LAN + API Key
chcp 65001 >nul
cd /d %~dp0
rem Use the Python bundled with the engine when it is there, otherwise a
rem system-wide python on PATH. No editing needed either way.
set "PYW=%KVMEM_ROOT%\runtime\python\python.exe"
if not defined KVMEM_ROOT set "PYW=C:\KVMem\kvmem-v0.20.poly1\runtime\python\python.exe"
if not exist "%PYW%" set "PYW=python"
"%PYW%" kvmem_start.py lan 2 q8_0 elastic max=32768 tb=8192 pool=131072 sess=1
if errorlevel 1 echo [ERROR] launcher failed - see REPRODUCE.md section 8
pause
