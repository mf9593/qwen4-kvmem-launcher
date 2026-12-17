@echo off
title Qwen4 KVMem - IQ3_XXS (port 18200)
rem Independent bat: IQ3_XXS model via KVMEM_MODEL; same other params for both.
cd /d C:\AI
set KVMEM_MODEL=C:\AI\Model\IQ3_XXS\Qwen4-35B-A3B-GSQ-RCO-IQ3_XXS-00001-of-00002.gguf
python kvmem_start.py lan 2 q8_0 headroom hmib=1024 defer=4 max=32768 tb=8192 pool=196608 sess=1 ctx=200704
pause
