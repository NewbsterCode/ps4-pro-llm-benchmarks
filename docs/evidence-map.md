# Evidence map

This map traces every headline number to the data behind it. Each claim is classed as one of:
- **Measured on the PS4:** the console did the work, and the timing was taken on it or through a client attached to it.
- **Offline application replay:** desktop software replayed timings that were measured on the PS4.
- **Interpretation:** our reading of the data.

The machine-readable form is [`results/headline.json`](../results/headline.json). [`scripts/verify_results.py`](../scripts/verify_results.py) recomputes every value from the published files, and all of them match.

The published files under `results/historical/2026-11-26-baseline/` are extracts of the original console logs:
- **Removed:** chat text, case IDs, model outputs, and labels from the private BotBrain datasets.
- **Kept:** timings, token counts, cache counts and pass/fail flags, unchanged.
- **Timestamps:** rebased to seconds from the start of each run.

The original logs stay on the console and were not modified.

## Thread scaling

| | |
|---|---|
| Claim | Qwen2.5-0.5B-Instruct Q4_K_M generates 16.68 / 22.76 / 27.37 tokens/s and processes prompts at 32.97 / 48.12 / 63.15 tokens/s, at 4 / 6 / 8 threads |
| Class | Measured on the PS4 |
| Source | `thread-scaling.csv`; `llama-bench-thread-scaling.md` is the verbatim `llama-bench` output |
| Model, backend | Qwen2.5-0.5B-Instruct Q4_K_M, CPU, llama.cpp `9c003a9` |
| Workload | `pp128` (128-token prompt) and `tg64` (64 generated tokens) as separate tests |
| Sample size | 3 repetitions per test (`llama-bench -t 4,6,8 -p 128 -n 64 -r 3 -o md`). Each value is the mean, with the standard deviation |
| Timing boundary | `llama-bench`'s in-process timer. Model load is excluded |
| Cache | None. `llama-bench` starts each repetition from an empty context |
| Thermal | k10temp rose from 68.8 °C to a peak of 80.0 °C during the run (`thread-scaling-temps.csv`). Clock was not sampled in this run |

## Sustained service (30-minute soak)

| | |
|---|---|
| Claim | 548 sequential requests in 30 minutes with 0 request failures |
| Class | Measured on the PS4 |
| Source | `soak-requests.csv`, `soak-temps.csv` |
| Model, backend | Qwen2.5-1.5B-Instruct Q4_K_M, CPU, `llama-server -t 8 -c 4096 -np 1` |
| Workload | BotBrain's classification prompt with nine one-shot examples. The client, on the console itself, cycled the 60-line Round 1 set (about 9 passes), one request at a time with no pause. Each reply was about 28 tokens of constrained JSON |
| Sample size | 548 requests over 1,802.8 s. 349 thermal and clock samples, 5 s apart |
| Timing boundary | Client wall time per HTTP request, over loopback |
| Cache | Request 1 was cold, with no warm-up (699 prompt tokens, 22.8 s). Every later request reused a cached prefix of about 690 tokens and processed 8–19 new tokens |
| Results | 18.24 requests/min. Median 3,131 ms, p95 3,720 ms, max 22,832 ms (the cold request). Warm max 8,234 ms. Median generation rate 11.41 tokens/s. 0 parse failures. Label accuracy 0.900. k10temp 69.5–77.5 °C. Mean core clock 2,085–2,092 MHz |
| What it establishes | One console, over 30 minutes, served a steady sequential load without request failures, thermal throttling or a downward drift in throughput. Every 5-minute window had a median within 3.10–3.17 s |
| What it does not establish | Multi-hour or multi-day stability; behaviour under concurrent load; recovery after a crash or reboot; power draw |

## Application deadline (BotBrain, output format)

| | |
|---|---|
| Claim | The compact format cut warm p95 from 3.602 s to 2.077 s |
| Class | Measured on the PS4 |
| Source | `format-latency-requests.csv` (`phase=measure`, `set=primary`) |
| Model, backend | Qwen2.5-1.5B-Instruct Q4_K_M, CPU, `llama-server -t 8 -c 4096 -np 1` |
| Sample size | 166 timed requests per format: the same 83 human-labelled lines in 2 passes. Pass 1 ran A, B, C; pass 2 ran C, B, A |
| Timing boundary | Client wall time from a desktop client through an SSH tunnel to the console (median round trip 15.2 ms) |
| Cache | Warm. Each format block began with 3 unscored warm-ups, and all 498 timed requests hit the cached prefix |
| Cold start | First request after a server restart: 22.8 s for JSON (703 prompt tokens), 15.9 s for compact (533 tokens). One request each |

| | |
|---|---|
| Claim | 70 of 70 usable pipeline decisions for the compact format, against 2 of 70 for production JSON |
| Class | **Offline application replay** on the desktop, using latencies measured on the PS4 |
| Source | `pipeline-replay.csv` (`set=primary`) |
| Method | Each of the 166 timed requests per format was replayed through BotBrain's offline test fixture. The fixture returned that request's own recorded answer after a delay equal to its measured latency, and the bridge applied its 2,500 ms decision deadline |
| What 70 means | In 96 of the 166 replays BotBrain's rules answered first and never consulted the model. The remaining 70 are **35 distinct lines × 2 passes** |
| Results | JSON: 2 usable decisions, both the same line ("?") at 2,430 and 2,414 ms; the other 68 timed out. Compact: 70 usable, 0 fallbacks, median time to decision 1,417 ms, p95 2,133 ms. Neither format produced an item handoff, a craft or an inventory change in any of the 368 replays |
| Separate from latency | The 166 timed requests and the 70 replay decisions are different counts. Do not compare them as one sample |

Quality figures (macro F1, escalations) come from the private BotBrain scorecard. Only aggregates are published, in `format-quality-aggregate.json`, and they cannot be recomputed from public data.

## Discrepancies and clarifications

1. **The repetition count was recovered from the original session.** The console logs kept only the `llama-bench` table. The exact command, including `-r 3`, comes from the transcript of the session that ran it: `llama-bench -m ~/llm/models/qwen2.5-0.5b-instruct-q4_k_m.gguf -t 4,6,8 -p 128 -n 64 -r 3 -o md`. The run's 61-second temperature log agrees with 3 repetitions. The [validation re-run](../results/validation/) uses `-r 5`.
2. **"548 requests" includes one cold request.** The soak had no warm-up, so its maximum (22.8 s) is the cold start, not a stall. The warm requests are reported separately.
3. **Five warm soak requests took 5.4–8.2 s,** at 692–736 s into the run.
   - Generation dropped to 4–6 tokens/s.
   - The clock stayed at 2,092 MHz and the temperature at 71.5–75.5 °C, so this was not thermal throttling.
   - The cause was not identified (possibly other activity on the console), and the requests are kept in all statistics.
   - In the original report, this window's 5-minute p95 shows as 5.0 s.
4. **"2.452 s timed out" against "2.430 s got through".** Round 2's single deadline replay timed out at 2,452 ms; in Round 3, a 2,430 ms answer was accepted. The effective cutoff is therefore about 2.45 s, not the configured 2.5 s.
5. **Warm latency of production JSON differs between rounds.** Round 2 gave median 3.08 s and p95 3.68 s (n = 40, every other case). Round 3 gave median 3.04 s and p95 3.60 s (n = 166). Both are reported in their own context; the headline uses Round 3, the paired comparison.
6. **Temperature-0 runs were not bit-reproducible.**
   - Between passes, 3–4 of 92 labels flipped in each format, despite identical prompts and cache sizes.
   - The cause is llama-server restoring its saved prompt cache.
   - This puts a noise floor of about ±0.03 on macro F1, which is why both passes are reported.
7. **Round 1 accuracy (0.900) was on a set written by the evaluator.** On 83 human-labelled lines, the same configuration scored 0.771. The soak's 0.900 accuracy is therefore not a quality claim. It only shows that answers did not degrade over time.

## Release validation (2026-11-28)

| | |
|---|---|
| Class | Measured on the PS4. **Validation only: it is not used for any headline figure** |
| Source | [`results/validation/2026-11-28-9c003a9/`](../results/validation/2026-11-28-9c003a9/) and its [README](../results/validation/README.md) |
| Run | `bench/run-cpu-bench.sh` through its normal entry point, at llama.cpp `9c003a9`, with 5 repetitions |
| Exclusive access | Preflight was clear. During the run, 0 of 47 process snapshots had another process above 5% CPU |
| Result | Every figure is within 3.3% of the baseline, with the same scaling shape. Prompt processing is consistently 3.2–3.3% lower; the cause has not been identified |
| Excluded | Two earlier attempts that overlapped with desktop file indexing, and an unrelated smoke-test run taken during a concurrent build. None is published or used |

## Phase 2: time to first token and inventory-extraction-v1 (2026-11-28)

| | |
|---|---|
| Class | Measured on the PS4. These are **Phase 2 measurements**, not Phase 1 headline figures and not validation |
| Source | [`results/phase2/2026-11-28-b48f114/`](../results/phase2/2026-11-28-b48f114/summary.json). The [results README](../results/phase2/README.md) has every table |
| Protocol | [Phase 2 protocol v1.0](phase2-protocol.md), frozen in commit `b48f114` before any headline request. The extraction workload was frozen in `1dc029c`, before either model saw a case |
| Timing boundary | Client monotonic clock on a LAN desktop, through an `ssh -L` tunnel, from just before the request is sent to the first streamed event with non-whitespace text. Cold also records launch → healthy. Server timings are recorded separately |
| Cache state | Kept separate by condition. **Cold process:** a new process, with the model file 100% in the page cache. **Loaded, fresh:** 24 template tokens reused. **Loaded, cached prefix:** 96 / 480 / 2,016 tokens reused, confirmed by `cache_n` in 120 of 120 requests |
| Sample size | Per model and length: 5 cold and 20 + 20 loaded. Extraction: 60 cases per model, same order and decoding. No percentiles are published |
| Exclusions | None. 0 non-benchmark busy snapshots, 0 failures, 0 token-count deviations |
| Recompute | `python3 scripts/phase2_summarize.py results/phase2/2026-11-28-b48f114 --check`, which CI also runs |
| Known deviations | Resume-check defect and run order, listed in the protocol's [Deviations](phase2-protocol.md#deviations). No measurement was affected |

## Phase 3 boot recovery and readiness

| Claim | Evidence |
|---|---|
| Model and timing | [Recorder](../bench/phase3/boot_recorder.py), [server unit](../bench/phase3/console/ps4-llm.service), [protocol](phase3-protocol.md) |
| Readiness, memory and failed attempt | [Run A](../results/phase3/run-a/summary-run-A.json), [Run B](../results/phase3/run-b/summary-run-B.json), [Run C](../results/phase3/run-c/summary-run-C.json) |
| Public verification | Run [`python3 scripts/verify_phase3.py`](../scripts/verify_phase3.py) against the published attempts. Raw host captures remain private. |
