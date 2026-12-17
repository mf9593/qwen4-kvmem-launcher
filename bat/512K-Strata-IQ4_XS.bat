@echo off
title Qwen4 Strata + DFlash2 - IQ4_XS 512K (端口 18301)
rem 说明：同 IQ3_XXS 的 512K 主脚本，只换模型；vram-reserve 64 是 IQ4_XS 单独扫出的最优点。
rem 看图：--vision on（同上；IQ4_XS 目录已放 mmproj-BF16.gguf 才能开）。
rem 访问：--access lan = 0.0.0.0（局域网可连），需要 API key；查看 key：strata launch --show-key
rem feed：指向本机 _strata 目录里的已签名 feed（本机直连 GitHub 不通，不能省）。
cd /d C:\AI\_strata\control183
call bin\strata.cmd launch --model-path "C:\AI\Model\IQ4_XS" --model UD-IQ4_XS --family qwen4-35b-a3b --context 524288 --vision on --tune skip --access lan --port 18301 --no-tui --yes --feed "C:\AI\_strata" --drafting dflash2 --set pool-workers=4 --kv q4_0 --set prefill=2048 --set vram-reserve-mib=64
if errorlevel 1 goto :fail
rem 启动完成：自动打开实时监控（strata monitor：请求数 / 输入输出 token 计数 / 速度；按 q 退出，服务仍后台跑）
for /f "usebackq delims=" %%i in (`call bin\strata.cmd launch --show-key`) do set "STRATA_API_KEY=%%i"
call bin\strata.cmd monitor --url http://127.0.0.1:18301 --credential-env STRATA_API_KEY
pause
exit /b 0
:fail
echo [ERROR] Strata 启动失败（端口被占？先运行 strata launch --stop），看上面的报错。
pause
exit /b 1
