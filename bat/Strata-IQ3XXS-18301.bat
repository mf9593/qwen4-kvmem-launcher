@echo off
title Qwen4 Strata + DFlash2 - IQ3_XXS (port 18301)
rem Strata 0.2.33 control + q4-lite engine pinned 0.1.81; DFlash2; pool-workers=4; kv q4_0; prefill 2048; vram-reserve 200 (max expert cache).
rem --feed is the local signed feed folder (GitHub unreachable here).
cd /d C:\AI\_strata\control183
call bin\strata.cmd launch --model-path "C:\AI\Model\IQ3_XXS" --model gsq-rco-iq3_xxs --family qwen4-35b-a3b --context 128k --vision off --tune skip --access local --port 18301 --no-tui --yes --feed "C:\AI\_strata" --drafting dflash2 --set pool-workers=4 --kv q4_0 --set prefill=2048 --set vram-reserve-mib=200
pause
