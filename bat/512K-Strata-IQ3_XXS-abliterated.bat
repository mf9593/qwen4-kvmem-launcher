@echo off
title Qwen4 Strata + DFlash2 - 无审查×OpenCode融合 512K (端口 18301)
rem 无审查×OpenCode 融合版（SC117 abliterated + OpenCode 特调 LoRA 并入 trunk 40 个全注意力张量→Q8_0，512K 上下文）：--context 524288，max 524288。
rem 512K 槽位 5838；实测 short 118.0 / code 129.2 / long 133.1 tok/s（2026-12-26，0.1.93，n=4/4/2）；质量 code_eval 8/8、code_eval2 6/6（一次 5/6）、迷你 IQ 18/18（含 30K 双针 PASS）。
rem 原 trunk 备份：D:\Strata-data\models\qwen4-35b-a3b\prepared\GSQ-RCO-IQ3_XXS-abliterated\trunk40-GSQ-RCO-IQ3_XXS-abliterated.orig.gguf；融合 Q8 版替换同名 .gguf。
rem 看图：--vision on（12GB 卡自动走 CPU 视觉塔，不占显存、不减速）；网页客户端：http://127.0.0.1:18301/
rem feed：指向本机 _strata 目录里的已签名 feed（本机直连 GitHub 不通，不能省）。
rem 统一：5 个脚本共用同一个密钥（读 C://AI//api.key）和同一个地址 http://127.0.0.1:18301/v1（Authorization: Bearer <key>）
echo ============================================================
echo  Qwen4 Strata + DFlash2 - 无审查×OpenCode融合（512K 上下文）
echo ============================================================
call "C:\AI\bat\_api_info.bat" "qwen4-35b-a3b-gsq-rco-iq3_xxs-abliterated"
echo  API 地址 : http://127.0.0.1:18301/v1
echo  局域网   : http://%LAN_IP%:18301/v1
echo  网页界面 : http://127.0.0.1:18301/（自带 Chat / 监控 / 设置；页面免 key，发消息用下面的密钥）
echo  模型名称 : qwen4-35b-a3b-gsq-rco-iq3_xxs-abliterated（/v1/models 里的 model 字段；启动参数 --model gsq-rco-iq3_xxs-abliterated）
echo  模型文件 : D:\Strata-data\models\qwen4-35b-a3b\prepared\GSQ-RCO-IQ3_XXS-abliterated\trunk40-GSQ-RCO-IQ3_XXS-abliterated.gguf（融合 Q8 版）
echo  说明     : Strata control + q4-lite 引擎 0.1.93；DFlash2 草稿；pool-workers=4；kv q4_0；
echo             prefill 8192；vram-reserve 200；上下文 512K（max 524288，槽 5838）；融合：SC117 + OpenCode LoRA（Q8_0 trunk）；
echo             看图 on（CPU 视觉塔，不占显存）；一次只跑一个引擎，换脚本前先 strata launch --stop
echo  参考速度 : 短文本 118.0；写代码 129.2；长文 133.1（2026-12-26 实测，0.1.93，融合版 512K）
echo  不同上下文实测（tok/s，2026-12-26，0.1.93，融合版）：
echo    256K : 换 256K 脚本（槽 6184，short 118.4 / code 136.8 / long 128.4）
echo    512K : 本脚本（ctx=524288，槽 5838）；short 118.0 / code 129.2 / long 133.1
echo    质量 : code_eval 8/8；code_eval2 6/6；迷你 IQ 18/18（含 30K 双针 PASS）
echo    查表 : PLE 用目录内 Q8_0 高精度表（与 BF16 表同源，均方误差 0.56%）；看图 on（CPU 视觉塔）
echo ------------------------------------------------------------
cd /d C:\AI\_strata\control183
set /p STRATA_API_KEY=<C:\AI\api.key
echo  API 密钥 : %STRATA_API_KEY%
echo  请求头   : Authorization: Bearer %STRATA_API_KEY%
echo  请求示例 : curl http://127.0.0.1:18301/v1/models -H "Authorization: Bearer %STRATA_API_KEY%"
echo ------------------------------------------------------------
echo [信息] 正在启动（首次约 60 秒，请等待就绪）...
call bin\strata.cmd launch --model-path "C:\AI\Model\IQ3_XXS_abliterated" --model gsq-rco-iq3_xxs-abliterated --family qwen4-35b-a3b --context 524288 --vision on --tune skip --access lan --api-key-env STRATA_API_KEY --port 18301 --no-tui --yes --feed "C:\AI\_strata" --drafting dflash2 --set pool-workers=4 --kv q4_0 --set prefill=8192 --set vram-reserve-mib=200 --set "expert_profile_save=D:\Strata-data\models\qwen4-35b-a3b\prepared\GSQ-RCO-IQ3_XXS-abliterated\expert-profile-40x256.learned.bin"
if errorlevel 1 goto :fail
rem ---- 启动后：重打 API 说明（防止被监控界面盖住）并选择监控方式 ----
echo.
call "C:\AI\bat\_api_info.bat" "qwen4-35b-a3b-gsq-rco-iq3_xxs-abliterated"
echo [完成] 已启动：http://127.0.0.1:18301/v1（模型 %MODEL_NAME%）
echo ============================================================
echo  启动信息（API 地址 / 密钥 / 模型）
echo ============================================================
echo  API 地址 : http://127.0.0.1:18301/v1
echo  局域网   : http://%LAN_IP%:18301/v1
echo  网页界面 : http://127.0.0.1:18301/
echo  模型名称 : %MODEL_NAME%
echo  API 密钥 : %STRATA_API_KEY%
echo  请求头   : Authorization: Bearer %STRATA_API_KEY%
echo  请求示例 : curl http://127.0.0.1:18301/v1/models -H "Authorization: Bearer %STRATA_API_KEY%"
echo ------------------------------------------------------------
echo 监控方式（选一个；之后可随时再开，关掉监控不影响服务）：
echo   1 = 网页监控（推荐）：复制密钥到剪贴板并自动打开 http://127.0.0.1:18301/
echo   2 = 终端监控 TUI：按 7 看 Connect（地址/密钥/客户端接入），按 b 也能开网页，按 q 退出
echo   3 = 不打开监控：服务已在后台运行，看完本说明直接关窗口即可
echo ------------------------------------------------------------
choice /c 123 /n /t 8 /d 1 /m "请选择监控方式 [1=网页 2=终端 3=不打开]（8 秒后默认 1=网页）: "
if errorlevel 3 goto :info
if errorlevel 2 goto :tui
clip < C:\AI\api.key
echo [信息] API 密钥已复制到剪贴板，正在打开网页监控...
echo [提示] 网页顶部切到“监控”标签看实时数据；首次需在“关于”页 Settings - API key 粘贴密钥
echo        （或点右上角“需要 API 密钥”提示）；页面把密钥存在本浏览器里，只需填一次。
start "" "http://127.0.0.1:18301/"
goto :info
:tui
echo [提示] 终端监控：按 7 看 Connect（地址/密钥），按 b 打开网页监控，按 q 退出
call bin\strata.cmd monitor --url http://127.0.0.1:18301 --credential-env STRATA_API_KEY
:info
echo ------------------------------------------------------------
echo  [信息] 服务仍在运行（后台）：API 地址 http://127.0.0.1:18301/v1
echo         网页监控 http://127.0.0.1:18301/（顶部“监控”标签；首次在“关于”页填 API 密钥）
echo         模型 %MODEL_NAME%    API 密钥 %STRATA_API_KEY%
echo         停止服务：cd /d C:\AI\_strata\control183 然后运行 bin\strata.cmd launch --stop
echo ------------------------------------------------------------
pause
exit /b 0
:fail
echo [错误] Strata 启动失败：端口 18301 被占用（先运行 strata launch --stop），或看上面的报错信息。
pause
exit /b 1
