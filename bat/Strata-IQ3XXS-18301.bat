@echo off
title Qwen4 Strata + DFlash2 - IQ3_XXS 512K (端口 18301)
rem 说明：Strata 0.2.33 control + q4-lite 引擎固定 0.1.81；DFlash2 草稿；pool-workers=4；kv q4_0；prefill 2048；vram-reserve 200；512K 上下文（max 524288，槽 5929）。
rem 备用：要 256K 上下文用 Strata-IQ3XXS-256k-18301.bat（槽 6450，短文本略快）。
rem 看图：--vision on（12GB 卡自动走 CPU 视觉塔，不占显存、不减速）。
rem 访问：--access lan = 0.0.0.0（局域网可连），需要 API key；查看 key：strata launch --show-key
rem feed：指向本机 _strata 目录里的已签名 feed（本机直连 GitHub 不通，不能省）。
cd /d C:\AI\_strata\control183
call bin\strata.cmd launch --model-path "C:\AI\Model\IQ3_XXS" --model gsq-rco-iq3_xxs --family qwen4-35b-a3b --context 524288 --vision on --tune skip --access lan --port 18301 --no-tui --yes --feed "C:\AI\_strata" --drafting dflash2 --set pool-workers=4 --kv q4_0 --set prefill=2048 --set vram-reserve-mib=200
pause
