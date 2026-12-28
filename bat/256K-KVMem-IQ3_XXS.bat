@echo off
title Qwen4 KVMem - IQ3_XXS 256K (端口 18301)
rem 说明：用 KVMEM_MODEL 指定 IQ3_XXS 模型；由 196K 脚本改为 256K（ctx=262144、pool=261120，满足 pool+1024<=ctx）。
rem 看图：模型目录带 mmproj-BF16.gguf 时 images on（IQ3_XXS / IQ4_XS 两目录都已放）。
rem 端口 18301 由 KVMEM_PORT 指定（与 Strata 同一地址；一次只跑一个引擎）。
rem token 计数：服务在前台跑，窗口里实时打印每条请求的 token 数与 tok/s（[strata] answering / done ...）。
rem Python 优先用 KVMem 自带的，没有就退回系统 PATH 的 python（与旧版启动脚本一致）。
rem 统一：5 个脚本共用同一个密钥（读 C://AI//api.key）和同一个地址 http://127.0.0.1:18301/v1（Authorization: Bearer <key>）
echo ============================================================
echo  Qwen4 KVMem - IQ3_XXS（256K 上下文）
echo ============================================================
call "C:\AI\bat\_api_info.bat" "Qwen4-35B-A3B"
echo  API 地址 : http://127.0.0.1:18301/v1
echo  局域网   : http://%LAN_IP%:18301/v1
echo  模型名称 : Qwen4-35B-A3B（/v1/models 里的 model 字段）
echo  模型文件 : C:\AI\Model\IQ3_XXS\Qwen4-35B-A3B-GSQ-RCO-IQ3_XXS-00001-of-00002.gguf
echo  说明     : KVMem (PolyStrata) 稳定版；headroom hmib=1024；defer=4；pool=261120；ctx=262144（256K）；
echo             看图 on（目录内有 mmproj-BF16.gguf）；一次只跑一个引擎，与 Strata 共用 18301 端口
echo  参考速度 : 短文本 98.5（最高 100.9）；写代码 80.7；16K 冷 prefill 847 tok/s
echo  不同上下文实测（tok/s）：
echo    16K  : decode 62.8~66.5（冷）；prefill 834~860
echo    256K  : 本脚本窗口 ctx=262144；共享 KV 池 pool=261120（255K）
echo    实测  : 43.9K 针检索 prefill 758~767 tok/s、decode 59~62、全对（与 196K 接近）
echo    看图 : 首图 9.6 秒；续问 1.8 秒（74.9 tok/s）
echo ------------------------------------------------------------
cd /d C:\AI
if not exist kvmem_start.py echo [错误] 找不到 kvmem_start.py 文件 & pause & exit /b 1
set /p KVMEM_API_KEY=<C:\AI\api.key
echo  API 密钥 : %KVMEM_API_KEY%
echo  请求头   : Authorization: Bearer %KVMEM_API_KEY%
echo  请求示例 : curl http://127.0.0.1:18301/v1/models -H "Authorization: Bearer %KVMEM_API_KEY%"
echo ------------------------------------------------------------
set "PYW=%KVMEM_ROOT%\runtime\python\python.exe"
if not defined KVMEM_ROOT set "PYW=C:\KVMem\kvmem-v0.20.poly1\runtime\python\python.exe"
if not exist "%PYW%" set "PYW=python"
set KVMEM_PORT=18301
set KVMEM_MODEL=C:\AI\Model\IQ3_XXS\Qwen4-35B-A3B-GSQ-RCO-IQ3_XXS-00001-of-00002.gguf
echo [信息] 正在启动 KVMem（前台运行，窗口里实时打印每条请求的 token 数与速度）...
"%PYW%" kvmem_start.py lan 2 q8_0 headroom hmib=1024 defer=4 max=32768 tb=8192 pool=261120 sess=1 ctx=262144
if errorlevel 1 echo [错误] KVMem 启动失败，详见 REPRODUCE.md 第 8 节
pause
