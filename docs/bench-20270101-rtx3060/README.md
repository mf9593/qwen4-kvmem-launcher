# Community benchmark on NVIDIA GeForce RTX 3060

Measured on 2027-01-01 with `tools/strata_bench.py` (suite 1, 3 runs per test, medians with ranges). Speeds are the engine's own timings; first-token times are measured by the client over HTTP. Speed only: no correctness check was run.

## Hardware and software

- GPU and VRAM: NVIDIA GeForce RTX 3060, 12 GiB VRAM
- CPU: 11th Gen Intel(R) Core(TM) i5-11400 @ 2.60GHz (6 cores, 12 threads); installed RAM: ? GiB; storage: ST4000HKVS002-3FC104 HDD/SATA; ST1000DM003-1ER162 HDD/SATA; Great Wall GT35 512GB SSD/NVMe; ST1000DM003-1SB10C HDD/SATA
- OS: Windows 11 (10.0.26100); GPU driver: 621.47; CUDA (driver supports up to): 13.5
- Strata: project ?, commit not a git checkout; engine 0.1.100
- GPU detail (after the run, near idle): power_limit_w=200.00, power_draw_w=154.40, pcie=gen4 x16, pstate=P2, temp_c=66.44
- Background workloads: not recorded (GPU power limit/draw read above)

## Model and configuration

- Model and quantization: qwen4-35b-a3b-gsq-rco-iq3_xxs-abliterated
- Context: 524288 tokens; parallel slots: 1
- Settings: the install's own configuration, unchanged; thinking off for the suite; temperature 0

## Method

Run by `python tools/strata_bench.py --long` against the HTTP API of a Strata server (already running); model loading is not timed. One warm-up chat and a 1K prompt are discarded first. Every prompt starts with a unique tag, so the conversation cache cannot help the fresh-prompt tests.

- short chat: the three questions of `tools/ab_engine.py`, up to 100 new tokens, 3 runs
- 4K / 16K prompts: generated word lists sized by a calibration request, 24 new tokens, 3 fresh prompts each
- agent session: system prompt and four tools, then 5 turns that each add about 1500 words of a project file and continue from the model's own earlier answers (the way agent clients resend a conversation), 64 new tokens per turn, 3 sessions; the cache numbers come from the answer's usage (`cached_tokens`) and timings (`prompt_n`)
- concurrency (when run): N requests sent at the same moment, total tokens over the wall time of the burst, latency over all requests

## Results

| Configuration | Actual prompt tokens | Reused tokens | Generated tokens | Runs | Prompt tok/s median and range | Decode tok/s median and range | TTFT seconds median and range |
| --- | ---: | ---: | ---: | ---: | --- | --- | --- |
| short chat | 57 (54-62) | 0 | 100 (100-100) | 9 | not measured | 104.4 (76.0-166.0) | 0.58 (0.38-0.69) |
| 4K prompt, fresh | 4020 (4020-4020) | 0 (0-0) | 24 cap | 3 | 1957.6 (1613.4-1959.4) | not measured | 2.07 (2.07-2.51) |
| 16K prompt, fresh | 16058 (16058-16058) | 0 (0-0) | 24 cap | 3 | 2089.6 (2046.6-2091.0) | not measured | 7.72 (7.71-7.87) |
| 32K prompt, fresh | 32049 (32049-32049) | 0 (0-0) | 24 cap | 3 | 2042.7 (2040.5-2042.9) | not measured | 15.73 (15.73-15.75) |
| agent session, follow-up turns | 9030 (9030-9030) at the last turn | see below | up to 64 | 3 | see below | 191.8 (101.5-234.1) | 2.11 (1.17-4.92) |

Ranges are the lowest and highest of the runs; `Runs` counts requests that returned a token.

### Agent session (conversation cache)

Cache hit over the follow-up turns: 46.5 % (0.0-46.5); earlier-turn tokens read again per session: 6837 (6837-19911) (earlier turns that the cache did not hold; the 8199 (8199-8199) new tokens of the files are read once); first turn (nothing cached) first token: 0.80 s (0.77-0.83). Corpus: `generated` (f7c53f0820e5) [generated/part0.txt, generated/part1.txt, generated/part2.txt, generated/part3.txt, generated/part4.txt].

| Turn (run 1) | Prompt tokens | Reused | Read | Prompt tok/s | First token (s) | Decode tok/s |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0 | 546 | 0 | 546 | 701.6 | 0.795 | 98.4 |
| 1 | 2214 | 0 | 2214 | 1490.8 | 1.523 | 107.0 |
| 2 | 3918 | 0 | 3918 | 1883.7 | 2.114 | 197.2 |
| 3 | 5622 | 0 | 5622 | 1977.1 | 2.883 | 191.0 |
| 4 | 7326 | 0 | 7326 | 1992.6 | 3.715 | 187.0 |
| 5 | 9030 | 0 | 9030 | 1849.1 | 4.924 | 188.8 |

Per-request data: `results.json`. Engine log lines from the start: `engine-log-excerpt.txt` (when this run started the server).

## Correctness and limitations

Not measured: this is a speed suite. The conversation uses the model's own replies, so token counts differ a little between runs. Machine details come from the server, `nvidia-smi`/`rocm-smi` and the OS; background load is not recorded. Total time of the suite: 143 s.
