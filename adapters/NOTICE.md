# Third-Party Adapter Notice

This directory contains only the **small LoRA adapter file** (13.14 MiB), **not** any base model weights.

- **File**: `Qwen4-35B-A3B-opencode-adapted-lora-F16.gguf`
- **Size**: `13,768,288` bytes
- **SHA256**: `6010d95f5b70d9715f9abea5edad642f5148fa489263f83919629a8c21574a7e`
- **Source**: https://huggingface.co/harness-hub/Qwen4-35B-A3B-opencode-adapted (`Qwen4-35B-A3B-opencode-adapted-lora-F16.gguf`)
- **Upstream author / organization**: `harness-hub`
- **License**: **Apache-2.0** (upstream `README.md` frontmatter: `license: apache-2.0`; base model `Qwen/Qwen4-35B-A3B` is also Apache-2.0)
- **Base model it adapts**: `Qwen/Qwen4-35B-A3B`
- **LoRA hyperparameters**: `r = 32`, `alpha = 64` (`alpha / rank = 2.0`), dropout 0. Targets `q_proj`, `k_proj`, `v_proj`, `o_proj` of the 10 full-attention layers (`blk.{3,7,11,15,19,23,27,31,35,39}` in Qwen4-35B-A3B GGUF naming). Experts, linear-attention layers, embeddings and PLE tables are frozen / untouched.

Please keep this notice when redistributing the adapter file.
