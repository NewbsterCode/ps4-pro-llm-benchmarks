# PS4 Pro LLM benchmarks

Local LLM inference on a **PS4 Pro running Linux, CPU only**, measured with llama.cpp. This repository covers what ran, how well it ran, how to reproduce the benchmark, and where the console falls short.

| What ran | |
|---|---|
| Hardware | PS4 Pro CUH-7215B, system software 10.50 (both owner-recorded): 8× AMD Jaguar cores at 2.1 GHz (AVX and F16C, no AVX2 or FMA), 6.7 GiB RAM visible to Linux |
| OS | Arch Linux, kernel `7.1.7-Strawberry-General-FullLTO+`. The console could already boot Linux, but needed a manual Linux launch after every cold boot ([setup](docs/hardware-software.md)) |
| Engine | [llama.cpp](https://github.com/ggml-org/llama.cpp) `9c003a9`, native Release build, CPU backend only. The GPU was not used |
| Models | Qwen2.5-0.5B-Instruct and Qwen2.5-1.5B-Instruct, both Q4_K_M GGUF, SHA-256 verified ([manifest](docs/hardware-software.md#models)) |

## How well it ran

All numbers below were measured on the console on 2026-11-26. The [evidence map](docs/evidence-map.md) gives the source, sample size, timing boundary and cache state behind each one.

**Thread scaling** (Qwen2.5-0.5B Q4_K_M, `llama-bench`, 128-token prompt, 64 generated tokens):

| threads | generation (tg64) | prompt processing (pp128) |
|---:|---:|---:|
| 4 | 16.68 tokens/s | 32.97 tokens/s |
| 6 | 22.76 tokens/s | 48.12 tokens/s |
| 8 | 27.37 tokens/s | 63.15 tokens/s |

![Thread scaling chart](figures/thread-scaling.svg)

Each value is the mean of 3 repetitions (`llama-bench -r 3`). From 4 to 8 threads, generation speed rose 1.64× and prompt processing 1.92×.

**Sustained service** (Qwen2.5-1.5B Q4_K_M, `llama-server -t 8 -c 4096 -np 1`, one request at a time over loopback):
- **548 requests in 30.0 minutes**, with **0 request failures** and **0 parse failures**.
- Throughput was 18.2 requests per minute.
- Median latency was 3.13 s and p95 3.72 s. Generation ran at a median of 11.4 tokens/s.
- CPU temperature (k10temp) stayed between 69.5 and 77.5 °C. The mean core clock stayed between 2085 and 2092 MHz, with no throttling seen.
- The first request was cold (22.8 s). Five warm requests took between 5.4 and 8.2 s, all within one 45-second window; the cause was not identified.

**Application deadline** ([BotBrain case study](docs/botbrain-case-study.md), Qwen2.5-1.5B, 166 timed warm requests per output format):

| output format | warm median | warm p95 | ≤ 2.5 s | usable decisions, offline replay | cold first request |
|---|---:|---:|---:|---:|---:|
| production JSON (~28 tokens) | 3.04 s | **3.60 s** | 4 / 166 | **2 / 70** | 22.8 s |
| compact pipe format (~10.5 tokens) | 1.45 s | **2.08 s** | 166 / 166 | **70 / 70** | 15.9 s |

![Latency by output format](figures/format-latency.svg)

The compact format met the deadline, but quality did not pass:
- Macro F1 was 0.736 and 0.760 on the two passes, against a 0.900 target.
- There were 5 query→request escalations per pass, against a target of 0.

BotBrain was evaluated **offline only** and remains a **shadow-only candidate**.

## Reproduce the CPU benchmark

On a Linux machine (the console, or anything x86-64), with `git`, `cmake`, a C/C++ compiler, `curl`, `sha256sum` and `python3`:

```bash
git clone https://github.com/NewbsterCode/ps4-pro-llm-benchmarks.git
cd ps4-pro-llm-benchmarks
bench/run-cpu-bench.sh                     # 0.5B model, threads 4,6,8, pp128/tg64, 5 repetitions
python3 scripts/verify_results.py ~/ps4-llm-repro/results/<run>   # check the summary against the raw output
```

What the script does:
1. Clones llama.cpp at the pinned commit and builds `llama-bench`.
2. Downloads the model and refuses to continue if its SHA-256 doesn't match.
3. Refuses to start if another process is using more than 5% CPU; pass `--allow-busy` to override.
4. Runs the benchmark while sampling CPU temperature, clock and other processes' CPU use.
5. Writes `llama-bench.json`, `summary.csv`, `summary.json` and `summary.md`.

Everything goes into `~/ps4-llm-repro`, so an existing llama.cpp install isn't touched. Run `bench/run-cpu-bench.sh --help` for options. On the PS4 Pro, the `llama-bench` build took 526 s (about 9 minutes) with all 8 cores; the benchmark itself takes about 2 minutes.

**Release validation (2026-11-28, llama.cpp `9c003a9`, exclusive console access, 5 repetitions):** generation ran at 16.65 / 22.46 / 26.70 tokens/s and prompt processing at 31.90 / 46.57 / 61.05 tokens/s at 4 / 6 / 8 threads. Every figure is within 3.3% of the baseline. This run is published separately in [`results/validation/`](results/validation/) and does not replace the headline figures.

To check every headline number on this page against the published request-level data: `python3 scripts/verify_results.py`.

## More

- [Hardware and software manifest](docs/hardware-software.md): console, kernel, compiler, build flags, model hashes
- [Methodology](docs/methodology.md): each experiment's harness, settings and timing boundaries
- [Evidence map](docs/evidence-map.md): every headline number traced to its source, with discrepancies flagged
- [BotBrain case study](docs/botbrain-case-study.md): why a fast-enough response could still be the wrong one
- [Limitations](docs/limitations.md)
- [Prior work](docs/prior-work.md): PS4 Linux, and other LLM work on the PS4
- [Roadmap](ROADMAP.md): Phase 2 (time to first token, a public structured-output benchmark), Phase 3 (boot, readiness, power), Phase 4 (Vulkan GPU offload)
- Project page: <https://newbstercode.com/ps4-pro-llm/>

## Repository layout

```
bench/                    run-cpu-bench.sh (entry point), summarize.py
scripts/                  verify_results.py, make_figures.py
results/headline.json     every headline number, with its conditions and source
results/historical/       2026-11-26 baseline measured on the console (text-free request-level data)
results/validation/       later re-runs of bench/run-cpu-bench.sh, kept separate from the baseline
figures/                  SVG charts generated from results/ by scripts/make_figures.py
docs/                     methodology, evidence map, case study, limitations, prior work
```

## License

The [MIT License](LICENSE) covers all original Newbster Code material in this repository:
- the benchmark and analysis scripts (`bench/`, `scripts/`, `.github/`);
- the documentation (`README.md`, `ROADMAP.md`, `docs/`);
- the published benchmark data (`results/`) and the figures (`figures/`).

It also covers the write-up on the project page.

Third-party material keeps its own license and attribution:
- **Not redistributed here:** llama.cpp ([MIT](https://github.com/ggml-org/llama.cpp/blob/master/LICENSE)), downloaded at the pinned commit by the script.
- **Not redistributed here:** the Qwen2.5 model weights ([0.5B](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF), [1.5B](https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF), Apache-2.0, from Qwen on Hugging Face).
- **Not redistributed here:** the PS4 Linux kernel ([Strawberry kernel](https://gitlab.com/rmuxnet/linux), GPL-2.0 like the Linux kernel it is based on; see also fail0verflow's [ps4-linux](https://github.com/fail0verflow/ps4-linux)).
- **Quoted here:** `results/historical/2026-11-26-baseline/llama-bench-thread-scaling.md` is `llama-bench`'s own output, reproduced verbatim.

PlayStation and PS4 are trademarks of Sony Interactive Entertainment. This project is not affiliated with or endorsed by Sony.
