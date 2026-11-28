# Validation runs

These are re-runs of `bench/run-cpu-bench.sh` made after the 2026-11-26 baseline. They are **kept separate from the historical baseline and do not replace it.** The headline figures in the README and on the project page are the baseline's 3-repetition measurements.

## 2026-11-28, llama.cpp `9c003a9`: release validation

| | |
|---|---|
| Folder | [`2026-11-28-9c003a9/`](2026-11-28-9c003a9/) |
| Script | `bench/run-cpu-bench.sh` as published in this release, run through its normal entry point |
| Command | `bench/run-cpu-bench.sh --workdir ~/.ps4-llm-repro --skip-build --out …/release-validation-final` |
| Binary | `llama-bench` at commit `9c003a97ab34a69cc49243f9b02014038205ffae`. The same script cloned and built it in the same work directory 57 minutes earlier, with `Release`, `GGML_NATIVE=ON` and `-j 8`; see `build-configure.log` and `build-build.log`. `--version` reports `build 12765` because this was a full clone, against `build 1` in the original shallow build |
| Model | Qwen2.5-0.5B-Instruct Q4_K_M, downloaded from Hugging Face revision `9217f5d`, SHA-256 verified |
| Workload | `llama-bench -t 4,6,8 -p 128 -n 64 -r 5` (5 repetitions, against 3 in the baseline) |
| Console | Same PS4 Pro, kernel and boot as the baseline (uptime 2 days). The KDE desktop session was logged in, as during the baseline |
| Exclusive access | Preflight found no process above 5% CPU. During the run, **0 of 47** two-second `top` snapshots had any other process above 5% CPU; the highest was 3.5%, from the desktop file indexer. No other benchmark or inference process ran |
| Thermal | k10temp 67.5–79.1 °C. Mean core clock 2,092 MHz throughout |

| threads | test | validation, mean ± sd (n=5) | baseline, mean ± sd (n=3) | difference |
|---:|---|---:|---:|---:|
| 4 | pp128 | 31.90 ± 0.01 | 32.97 ± 0.00 | −3.2% |
| 6 | pp128 | 46.57 ± 0.01 | 48.12 ± 0.00 | −3.2% |
| 8 | pp128 | 61.05 ± 0.36 | 63.15 ± 0.41 | −3.3% |
| 4 | tg64 | 16.65 ± 0.01 | 16.68 ± 0.03 | −0.2% |
| 6 | tg64 | 22.46 ± 0.03 | 22.76 ± 0.03 | −1.3% |
| 8 | tg64 | 26.70 ± 0.28 | 27.37 ± 0.16 | −2.4% |

**Reading it:**
- **What reproduced:** the script builds, verifies and runs end to end. The scaling shape matches the baseline, and every figure is within 3.3% of it.
- **The difference is consistent, not random:** prompt processing came out 3.2–3.3% lower at every thread count. We have not identified why. Candidates include a different build of the same commit (`-j 8` against `-j 2`, a full clone against a shallow one), ambient temperature, and two days of uptime. We do not treat the gap as significant or as a correction to the baseline.
- **Verify it yourself:** `python3 scripts/verify_results.py results/validation/2026-11-28-9c003a9/` checks that `summary.*` matches the raw `llama-bench.json`.

### Runs not published

Two earlier attempts the same night were discarded because they did not have exclusive use of the console:
- **The first** ran while KDE's file indexer was indexing the freshly cloned llama.cpp source.
- **The second** completed, but the indexer briefly used 5.7–6.4% CPU during the 8-thread tests. Those repetitions dropped to 58.2 tokens/s (prompt processing) and 23.5 tokens/s (generation).

Both runs led to the exclusivity check that the script now performs. Their output is not published, and no figure from them is used anywhere.

A separate llama-bench run taken while a llama.cpp build was compiling on the console was a script smoke test. It is not published here and is not a performance measurement.
