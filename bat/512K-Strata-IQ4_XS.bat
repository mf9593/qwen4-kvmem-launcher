@echo off
title Qwen4 Strata + DFlash2 - IQ4_XS 512K (端口 18301)
rem 说明：同 IQ3_XXS 的 512K 主脚本，只换模型；vram-reserve 64 是 IQ4_XS 单独扫出的最优点。
rem 看图：--vision on（同上；IQ4_XS 目录已放 mmproj-BF16.gguf 才能开）；网页客户端：http://127.0.0.1:18301/
rem feed：指向本机 _strata 目录里的已签名 feed（本机直连 GitHub 不通，不能省）。
rem 统一：5 个脚本共用同一个密钥（读 C://AI//api.key）和同一个地址 http://127.0.0.1:18301/v1（Authorization: Bearer <key>）
echo ============================================================
echo  Qwen4 Strata + DFlash2 - IQ4_XS（512K 上下文）
echo ============================================================
call "C:\AI\bat\_api_info.bat" "qwen4-35b-a3b-ud-iq4_xs"
echo  API 地址 : http://127.0.0.1:18301/v1
echo  局域网   : http://%LAN_IP%:18301/v1
echo  网页界面 : http://127.0.0.1:18301/（自带 Chat / 监控 / 设置；页面免 key，发消息用下面的密钥）
echo  模型名称 : qwen4-35b-a3b-ud-iq4_xs（/v1/models 里的 model 字段；启动参数 --model UD-IQ4_XS）
echo  模型文件 : C:\AI\Model\IQ4_XS\Qwen4-35B-A3B-UD-IQ4_XS-00001-of-00002.gguf
echo  说明     : Strata 0.2.33 control + q4-lite 引擎 0.1.81；DFlash2 草稿；pool-workers=4；kv q4_0；
echo             prefill 8192；vram-reserve 64；上下文 512K（max 524288，槽 5929）；
echo             看图 on（CPU 视觉塔，不占显存）；一次只跑一个引擎，换脚本前先 strata launch --stop
echo  参考速度 : 短文本 179.3（最高 183.5）；写代码 95.5（最高 104.3）；16K 冷 prefill 1163 tok/s
echo  不同上下文实测（tok/s）：
echo    16K  : decode 67.6 到 95.1；prefill 1163
echo    256K : decode 42；prefill 1021
echo    512K : 未单测（同引擎 IQ3_XXS 为 decode 49 / prefill 965）
echo    看图 : 首图 5.5 秒；续问 0.8 秒（83.0 tok/s）
echo ------------------------------------------------------------
cd /d C:\AI\_strata\control183
set /p STRATA_API_KEY=<C:\AI\api.key
echo  API 密钥 : %STRATA_API_KEY%
echo  请求头   : Authorization: Bearer %STRATA_API_KEY%
echo  请求示例 : curl http://127.0.0.1:18301/v1/models -H "Authorization: Bearer %STRATA_API_KEY%"
echo ------------------------------------------------------------
echo [信息] 正在启动（首次约 60 秒，请等待就绪）...
call bin\strata.cmd launch --model-path "C:\AI\Model\IQ4_XS" --model UD-IQ4_XS --family qwen4-35b-a3b --context 524288 --vision on --tune skip --access lan --api-key-env STRATA_API_KEY --port 18301 --no-tui --yes --feed "C:\AI\_strata" --drafting dflash2 --set pool-workers=4 --kv q4_0 --set prefill=8192 --set vram-reserve-mib=64
if errorlevel 1 goto :fail
rem ---- 启动后：重打 API 说明（防止被监控界面盖住）并选择监控方式 ----
echo.
call "C:\AI\bat\_api_info.bat" "qwen4-35b-a3b-ud-iq4_xs"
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
