@echo off
title Qwen4 KVMem 256K - LAN + API Key
chcp 65001 >nul
cd /d %~dp0
rem Use the Python bundled with the engine when it is there, otherwise a
rem system-wide python on PATH. No editing needed either way.
set "PYW=%KVMEM_ROOT%\runtime\python\python.exe"
if not defined KVMEM_ROOT set "PYW=C:\KVMem\kvmem-v0.20.poly1\runtime\python\python.exe"
if not exist "%PYW%" set "PYW=python"
rem headroom + hmib=1024: borrow up to 1 GB of decode VRAM for the expert
rem cache. Measured +56..86% at 85K+ context, no cost on short requests.
"%PYW%" kvmem_start.py lan 2 q8_0 headroom hmib=1024 defer=4 max=32768 tb=8192 pool=196608 sess=1 ctx=200704
if errorlevel 1 echo [ERROR] launcher failed - see REPRODUCE.md section 8
pause
