@echo off
title Qwen4 KVMem - IQ4_XS (端口 18200)
rem 说明：用 KVMEM_MODEL 指定 IQ4_XS 模型；其余参数与 IQ3_XXS 版相同（headroom hmib=1024、defer=4、pool=196608、ctx=200704）。
rem 看图：模型目录带 mmproj-BF16.gguf 时 images on（IQ4_XS 已从 IQ3_XXS 拷入 mmproj-BF16.gguf）。
rem 访问：lan = 绑定 0.0.0.0（局域网可连），请求必须带 API key（Authorization: Bearer，值在 C:\AI\api.key）。
cd /d C:\AI
set KVMEM_MODEL=C:\AI\Model\IQ4_XS\Qwen4-35B-A3B-UD-IQ4_XS-00001-of-00002.gguf
python kvmem_start.py lan 2 q8_0 headroom hmib=1024 defer=4 max=32768 tb=8192 pool=196608 sess=1 ctx=200704
pause
