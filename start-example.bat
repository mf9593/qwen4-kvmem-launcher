@echo off
title Qwen4 KVMem 256K - LAN + API Key
chcp 65001 >nul
cd /d %~dp0
python kvmem_start.py lan 2 q8_0 max=32768 tb=8192 pool=131072 sess=1
pause
