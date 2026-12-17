@echo off
title Qwen4 Strata + DFlash2 - IQ3_XXS 256K 备用 (端口 18301)
rem 备份脚本（256K 上下文）：其余参数与 512K 主脚本相同；--context 256k，max 262144。
rem 槽位比 512K 多约 500 个（6450 vs 5929），日常短文本/写代码略快；超长文档用 512K 主脚本。
rem 看图：--vision on（12GB 卡自动走 CPU 视觉塔，不占显存、不减速）。
rem 访问：--access lan = 0.0.0.0（局域网可连），需要 API key；查看 key：strata launch --show-key
rem feed：指向本机 _strata 目录里的已签名 feed（本机直连 GitHub 不通，不能省）。
cd /d C:\AI\_strata\control183
call bin\strata.cmd launch --model-path "C:\AI\Model\IQ3_XXS" --model gsq-rco-iq3_xxs --family qwen4-35b-a3b --context 256k --vision on --tune skip --access lan --port 18301 --no-tui --yes --feed "C:\AI\_strata" --drafting dflash2 --set pool-workers=4 --kv q4_0 --set prefill=2048 --set vram-reserve-mib=200
pause
