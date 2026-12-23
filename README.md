# PS4 Pro LLM benchmarks

Local LLM inference on a **PS4 Pro running Linux, CPU only**, measured with llama.cpp. This repository covers what ran, how well it ran, how to reproduce the benchmark, and where the console falls short.

- **Phase 1 ([v1.0.0](https://github.com/NewbsterCode/ps4-pro-llm-benchmarks/releases/tag/v1.0.0)):** thread scaling, sustained service and an application deadline.
- **Phase 2 ([v1.1.0](https://github.com/NewbsterCode/ps4-pro-llm-benchmarks/releases/tag/v1.1.0)):** time to first token, and a public extraction benchmark. [Jump to Phase 2](#phase-2-time-to-first-token-and-is-the-bigger-model-worth-the-wait).
- **Phase 3 ([v1.2.0](https://github.com/NewbsterCode/ps4-pro-llm-benchmarks/releases/tag/v1.2.0)):** boot recovery, service readiness and headless operation. [Jump to Phase 3](#phase-3-from-a-cold-console-to-a-correct-answer).

| What ran | |
|---|---|
| Hardware | PS4 Pro CUH-7215B, system software 10.50 (both owner-recorded): 8× AMD Jaguar cores at 2.1 GHz (AVX and F16C, no AVX2 or FMA), 6.7 GiB RAM visible to Linux |
| OS | Arch Linux, kernel `7.1.7-Strawberry-General-FullLTO+`. The console could already boot Linux, but needed a manual Linux launch after every cold boot ([setup](docs/hardware-software.md)) |
| Engine | [llama.cpp](https://github.com/ggml-org/llama.cpp) `9c003a9`, native Release build, CPU backend only. The GPU was not used |
| Models | Qwen2.5-0.5B-Instruct and Qwen2.5-1.5B-Instruct, both Q4_K_M GGUF, SHA-256 verified ([manifest](docs/hardware-software.md#models)) |

## How well it ran

Phase 1. All numbers in this section were measured on the console on 2026-11-26. The [evidence map](docs/evidence-map.md) gives the source, sample size, timing boundary and cache state behind each one.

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

## Phase 2: time to first token, and is the bigger model worth the wait?

Measured on the console on 2026-11-28 under a [frozen protocol](docs/phase2-protocol.md). Same console, build, models and server settings as Phase 1. These are **Phase 2 measurements**, kept separate from the Phase 1 baseline and its validation run. Full tables, paired examples and raw data: [`results/phase2/`](results/phase2/README.md).

**How long until the first visible token?** Medians in seconds. Loaded cells are n = 20 and cold cells n = 5. Prompt length counts the rendered chat prompt, template included.

| model | prompt tokens | loaded, fresh prompt | loaded, cached prefix | cold process (launch → first token) |
|---|---:|---:|---:|---:|
| Qwen2.5-0.5B | 128 | 1.62 | 0.54 | 3.21 |
| Qwen2.5-0.5B | 2,048 | 34.1 | 0.92 | 35.4 |
| Qwen2.5-1.5B | 128 | 3.40 | 1.06 | 5.18 |
| Qwen2.5-1.5B | 2,048 | 64.3 | 1.84 | 65.2 |

![Time to first visible token by prompt length](figures/ttft-by-length.svg)

- **Starting a new server process costs about 1.3 s (0.5B) or 1.6 s (1.5B)** before it is healthy, with the model file already in the OS page cache. After that the request pays the full prompt read. A cold *console boot* was not measured; it is Phase 3.
- **Prompt length dominates when nothing is cached.** Going from 128 to 2,048 tokens made the wait 19–21× longer, and the 1.5B model took about 2× as long as the 0.5B at every length.
- **A cached prefix removes almost all of it.** When 2,016 of 2,048 tokens were already cached, the first token came about 35× sooner than with a fresh prompt.

![Cold-process wait](figures/cold-start.svg)

**When does the 1.5B model's extra latency buy a better answer?** On [`inventory-extraction-v1`](workloads/inventory-extraction-v1/README.md), 60 public synthetic messages with a frozen answer key, unconstrained JSON:

| model | exact records | messages that request something | messages that request nothing | invented values | median response |
|---|---:|---:|---:|---:|---:|
| Qwen2.5-0.5B | 35/60 | 26/49 | 9/11 | 13 | 1.08 s |
| Qwen2.5-1.5B | 44/60 | 44/49 | 0/11 | 31 | 2.37 s |

- **Better on real requests:** for about 1.3 s more per answer, the 1.5B model got corrections, missing quantities and item names right far more often.
- **Worse on messages that ask for nothing:** it turned every one of those 11 messages into an action. "Don't order any more coffee filters" became a `cancel`.
- **The overall difference is not statistically clear** (paired sign test p = 0.122). The split by message type was chosen after seeing the results.

## Phase 2 quick start (an already-running PS4 Linux system)

You need:
- on the console: `llama-server` from llama.cpp `9c003a9` ([build](docs/hardware-software.md#llamacpp-build)) and the two GGUF files ([hashes](docs/hardware-software.md#models));
- on the console: the standard `top`, `ss`, `fincore` (util-linux) and `sha256sum` tools;
- on a desktop: Python 3.10 or later and OpenSSH, with key login to the console.

```bash
git clone https://github.com/NewbsterCode/ps4-pro-llm-benchmarks.git && cd ps4-pro-llm-benchmarks
cp bench/phase2/console.example.json my-console.json      # set ssh_target, ssh_key and the console paths
for m in qwen2.5-0.5b qwen2.5-1.5b; do
  python3 bench/phase2/run_phase2.py ttft       --config my-console.json --model $m --out results/phase2/my-run
  python3 bench/phase2/run_phase2.py extraction --config my-console.json --model $m --out results/phase2/my-run
done
python3 scripts/phase2_summarize.py results/phase2/my-run   # writes summary.json and summary.md
```

What to expect:
- **Run time:** the TTFT runs take about 25 minutes (0.5B) and 50 minutes (1.5B); extraction takes a few minutes per model.
- **Exclusive use:** the harness refuses to start while another process uses more than 5% CPU, and it checks the model hashes before measuring.
- **Monitor logs:** to apply the contamination rule, copy `temps.log` and `busy.log` from the console's run folder into `results/phase2/my-run/monitor/` before summarizing.
- **Just checking our numbers?** `python3 scripts/phase2_summarize.py results/phase2/2026-11-28-b48f114 --check` recomputes them from the published rows, with no console needed.

## Phase 3: from a cold console to a correct answer

Phase 1 and 2 measured a console that was already running Linux. Phase 3 measures getting there and
being ready to serve. The console **cannot cold-boot Linux on its own** — a manual launch is always
required on our unit — so Phase 3 times the automatic sequence from the **manual Linux handoff**
onward, across three runs recorded with a boot recorder.

Seconds from the handoff, median (min–max), n = 3 successful attempts per run:

| run | graphics reservation | session | SSH login | `llama-server` healthy | warm-up complete | first correct answer |
|---|---|---|---:|---:|---:|---:|
| A | 1,024 MiB | KDE desktop | 51.3 (39.9–57.7) | 55.0 (43.6–61.6) | 72.8 (61.1–79.1) | 76.7 (64.9–82.4) |
| B | 1,024 MiB | headless | 58.5 (51.1–65.5) | 61.6 (54.2–68.9) | 76.5 (69.2–83.8) | 79.1 (71.8–86.5) |
| C | 256 MiB | headless | 63.8 (57.5–64.9) | 66.8 (60.7–68.1) | 81.7 (75.6–83.0) | 84.3 (78.2–85.6) |

Median SSH login times ranged from 51.3 to 63.8 seconds. Both headless configurations
served correct answers. Run B failed once before SSH was available.

Median available memory at 300 seconds of console uptime and median time from the
first recorded kernel message to the first correct answer:

| run | MemAvailable (MiB) | First correct answer from kernel message (s) |
|---|---:|---:|
| A | 5,696.3 | 51.01 |
| B | 6,288.7 | 45.24 |
| C | 7,044.7 | 45.05 |

Run C had **1,348.4 MiB more available memory** than Run A. Comparing the two headless
runs, C took longer from manual handoff but had a similar median after the first
kernel message. Three successful boots per run cannot establish a causal timing effect.

See the [Phase 3 protocol](docs/phase3-protocol.md) and
[Phase 3 results](results/phase3/README.md).

## More

- [Hardware and software manifest](docs/hardware-software.md): console, kernel, compiler, build flags, model hashes
- [Methodology](docs/methodology.md): each experiment's harness, settings and timing boundaries
- [Evidence map](docs/evidence-map.md): every headline number traced to its source, with discrepancies flagged
- [BotBrain case study](docs/botbrain-case-study.md): why a fast-enough response could still be the wrong one
- [Limitations](docs/limitations.md)
- [Prior work](docs/prior-work.md): PS4 Linux, and other LLM work on the PS4
- [Phase 2 protocol](docs/phase2-protocol.md), [Phase 2 results](results/phase2/README.md), and the [extraction workload](workloads/inventory-extraction-v1/README.md)
- [Phase 3 protocol](docs/phase3-protocol.md) and [Phase 3 results](results/phase3/README.md): boot recovery, service readiness, headless operation
- [Roadmap](ROADMAP.md): Phase 3 (done in v1.2.0), Phase 4 (Vulkan GPU offload)
- Project page: <https://newbstercode.com/ps4-pro-llm/>

## Repository layout

```
bench/                    run-cpu-bench.sh (entry point), summarize.py
bench/phase2/             Phase 2 harness: run_phase2.py (entry point), build_fixtures.py, p2common.py, textgen.py
bench/phase3/             Phase 3 boot recorder: boot_recorder.py, summarize_run.py, compare_runs.py, test_identity.py
scripts/                  verify_results.py, make_figures.py, phase2_summarize.py, phase2_scoring.py
workloads/                frozen Phase 2 inputs: ttft-prompts-v1/, inventory-extraction-v1/ (cases, answer key, prompt, schema)
results/headline.json     every Phase 1 headline number, with its conditions and source
results/historical/       Phase 1: 2026-11-26 baseline measured on the console (text-free request-level data)
results/validation/       Phase 1: later re-runs of bench/run-cpu-bench.sh, kept separate from the baseline
results/phase2/           Phase 2: 2026-11-28 measurements (request-level data, monitor logs, server logs, summaries)
results/phase3/           Phase 3: 2026-12-06 boot/readiness runs A/B/C (scrubbed per-run summaries)
figures/                  SVG charts generated from results/ by scripts/make_figures.py
docs/                     methodology, evidence map, case study, limitations, prior work
```

## License

The [MIT License](LICENSE) covers all original Newbster Code material in this repository:
- the benchmark and analysis scripts (`bench/`, `scripts/`, `.github/`);
- the Phase 2 workloads (`workloads/`): original synthetic text, cases and answer keys;
- the documentation (`README.md`, `ROADMAP.md`, `docs/`);
- the published benchmark data (`results/`) and the figures (`figures/`).

It also covers the write-up on the project page.

Third-party material keeps its own license and attribution:
- **Not redistributed here:** llama.cpp ([MIT](https://github.com/ggml-org/llama.cpp/blob/master/LICENSE)), downloaded at the pinned commit by the script.
- **Not redistributed here:** the Qwen2.5 model weights ([0.5B](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF), [1.5B](https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF), Apache-2.0, from Qwen on Hugging Face).
- **Not redistributed here:** the PS4 Linux kernel ([Strawberry kernel](https://gitlab.com/rmuxnet/linux), GPL-2.0 like the Linux kernel it is based on; see also fail0verflow's [ps4-linux](https://github.com/fail0verflow/ps4-linux)).
- **Quoted here:** `results/historical/2026-11-26-baseline/llama-bench-thread-scaling.md` is `llama-bench`'s own output, reproduced verbatim.

PlayStation and PS4 are trademarks of Sony Interactive Entertainment. This project is not affiliated with or endorsed by Sony.
