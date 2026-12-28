@echo off
title Tundra 融合版 - Qwen4-35B-A3B 256K (端口 18301)
rem 2026-12-28：与 Strata 主力同端口(18301)/同模型名/同密钥(C:\AI\api.key)，客户端不用改配置即可测试
rem 配置：D:\tundra_work\tundra\qwen4_fused256.json（256K、kv int8、ple-io direct、DFlash2、vision）
rem 本脚本会先停 18301 的 Strata/Qwen，再起 Tundra 到同一个 18301（二者共用 3060 12G，只能跑一个）
echo ============================================================
echo  Tundra 融合版 - Qwen4-35B-A3B（256K 上下文，端口 18301）
echo ============================================================
echo  API 地址 : http://127.0.0.1:18301/v1（同 Strata 主力）
echo  网页界面 : http://127.0.0.1:18301/
echo  模型名称 : qwen4-35b-a3b-gsq-rco-iq3_xxs-abliterated
echo  上下文   : 256K（max 262144）
echo  配置     : 融合 trunk（OpenCode Q8 LoRA）+ DFlash2 + 视觉 on；kv int8；ple-io direct
echo  参考速度 : short 128.8 / code 128.7 / 57K decode 139.8 / 15.7K prefill 2338 tok/s
echo  提示     : 用完关窗；回主力 Qwen 512K 双击 512K-Strata-融合版.bat
echo ------------------------------------------------------------
echo [1/4] 停止正在运行的 Strata/Qwen...
cd /d C:\AI\_strata\control183
call bin\strata.cmd launch --stop >nul 2>&1
echo [2/4] 清理残留 Tundra 进程...
taskkill /F /IM tundra.exe >nul 2>&1
taskkill /F /IM tundra-vision.exe >nul 2>&1
echo [3/4] 读取 API 密钥（同 Strata：C:\AI\api.key）...
set /p STRATA_API_KEY=<C:\AI\api.key
echo  API 密钥 : %STRATA_API_KEY%
echo  请求头   : Authorization: Bearer %STRATA_API_KEY%
echo  请求示例 : curl http://127.0.0.1:18301/v1/models -H "Authorization: Bearer %STRATA_API_KEY%"
echo [4/4] 启动 Tundra（约 20 秒；关闭本窗口即停止）...
cd /d D:\tundra_work\tundra
.\.venv\Scripts\python.exe -B -u terminal\strata.py serve --config qwen4_fused256.json
if errorlevel 1 goto :fail
exit /b 0
:fail
echo [错误] Tundra 启动失败，看上面的报错信息。
pause
exit /b 1
