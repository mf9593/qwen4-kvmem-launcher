@echo off
title Qwen4 KVMem - IQ4_XS (端口 18200)
rem 说明：用 KVMEM_MODEL 指定 IQ4_XS 模型；其余参数与 IQ3_XXS 版相同（headroom hmib=1024、defer=4、pool=196608、ctx=200704）。
rem 看图：模型目录带 mmproj-BF16.gguf 时 images on（IQ4_XS 已从 IQ3_XXS 拷入 mmproj-BF16.gguf）。
rem 访问：lan = 绑定 0.0.0.0（局域网可连），请求必须带 API key（Authorization: Bearer，值在 C:\AI\api.key）。
rem token 计数：服务在前台跑，窗口里实时打印每条请求的 token 数与 tok/s（[strata] answering / done …）。
rem Python 优先用 KVMem 自带的，没有就退回系统 PATH 的 python（与旧版启动脚本一致）。
cd /d C:\AI
if not exist kvmem_start.py echo [ERROR] not found kvmem_start.py & pause & exit /b 1
set "PYW=%KVMEM_ROOT%\runtime\python\python.exe"
if not defined KVMEM_ROOT set "PYW=C:\KVMem\kvmem-v0.20.poly1\runtime\python\python.exe"
if not exist "%PYW%" set "PYW=python"
set KVMEM_MODEL=C:\AI\Model\IQ4_XS\Qwen4-35B-A3B-UD-IQ4_XS-00001-of-00002.gguf
"%PYW%" kvmem_start.py lan 2 q8_0 headroom hmib=1024 defer=4 max=32768 tb=8192 pool=196608 sess=1 ctx=200704
if errorlevel 1 echo [ERROR] launcher failed - see REPRODUCE.md section 8
pause
