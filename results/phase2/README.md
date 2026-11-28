# Phase 2 results: time to first token, and inventory-extraction-v1

These are **Phase 2 measurements**, taken on 2026-11-28 under the frozen [Phase 2 protocol](../../docs/phase2-protocol.md). They are separate from the Phase 1 [historical baseline](../historical/2026-11-26-baseline/) and from the Phase 1 [validation re-run](../validation/README.md). Neither of those is changed or replaced.

| | |
|---|---|
| Run folder | [`2026-11-28-b48f114/`](2026-11-28-b48f114/summary.json), named after the date and the commit that froze the protocol and harness |
| System | The Phase 1 console, kernel, KDE image and llama.cpp `9c003a9` build. Qwen2.5-0.5B and 1.5B Instruct Q4_K_M, both re-hashed on the console before every run |
| Server | `llama-server -m <model> -t 8 -c 4096 -np 1 --host 127.0.0.1 --port 18080`, otherwise defaults |
| Client | A desktop on the LAN, through an `ssh -L` tunnel. The median `/health` round trip was 4.1–15.1 ms across the probes |
| Exclusive access | The busy check was clear before every run. **0** monitor snapshots in the whole session showed any other process above 5% CPU, so nothing was excluded and nothing was re-run |
| Thermal | k10temp 59.3–77.8 °C; mean core clock 2,080–2,092 MHz, across 2,236 samples |
| Requests | 270 measured TTFT requests, plus 6 warm-ups and 6 cache primes, and 120 measured extraction requests, plus 6 warm-ups. **0 failures.** Every request's server-reported prompt size matched the fixture's token count exactly |
| Deviations | A resume-check defect made the first 1.5B TTFT attempt exit without measuring. It was fixed (harness 1.0.1) and the run order changed; see the protocol's [Deviations](../../docs/phase2-protocol.md#deviations) |

## Results

**Time to first visible token, model loaded** (seconds, median (min–max), n = 20 per cell)

| model | prompt tokens | fresh prompt | cached prefix | prefix reused (tokens) | fresh: template tokens reused |
|---|---:|---:|---:|---:|---:|
| Qwen2.5-0.5B | 128 | 1.62 (1.59–1.64) | 0.54 (0.52–0.55) | 96 of 128 (20/20 full hits) | 24 |
| Qwen2.5-0.5B | 512 | 7.37 (7.33–7.39) | 0.62 (0.60–0.64) | 480 of 512 (20/20 full hits) | 24 |
| Qwen2.5-0.5B | 2,048 | 34.1 (34.0–34.2) | 0.92 (0.91–0.97) | 2,016 of 2,048 (20/20 full hits) | 24 |
| Qwen2.5-1.5B | 128 | 3.40 (3.34–3.43) | 1.06 (1.04–1.07) | 96 of 128 (20/20 full hits) | 24 |
| Qwen2.5-1.5B | 512 | 14.1 (14.0–14.1) | 1.23 (1.20–1.26) | 480 of 512 (20/20 full hits) | 24 |
| Qwen2.5-1.5B | 2,048 | 64.3 (64.2–64.9) | 1.84 (1.81–1.96) | 2,016 of 2,048 (20/20 full hits) | 24 |

**Cold process: a new llama-server process per request** (seconds, median (min–max), n = 5 per row)

| model | prompt tokens | launch → healthy | request → first visible token | launch → first visible token |
|---|---:|---:|---:|---:|
| Qwen2.5-0.5B | 128 | 1.32 (1.28–1.36) | 1.89 (1.88–1.95) | 3.21 (3.16–3.25) |
| Qwen2.5-0.5B | 512 | 1.32 (1.26–1.34) | 7.63 (7.60–7.64) | 8.95 (8.87–8.97) |
| Qwen2.5-0.5B | 2,048 | 1.29 (1.26–1.31) | 34.1 (34.1–36.3) | 35.4 (35.3–37.6) |
| Qwen2.5-1.5B | 128 | 1.53 (1.53–1.58) | 3.64 (3.62–3.65) | 5.18 (5.15–5.22) |
| Qwen2.5-1.5B | 512 | 1.58 (1.53–1.60) | 14.0 (13.9–14.0) | 15.5 (15.5–15.6) |
| Qwen2.5-1.5B | 2,048 | 1.56 (1.55–1.59) | 63.6 (63.4–63.8) | 65.2 (65.0–65.3) |

**Generated tokens and failures (all TTFT conditions)**

| model | condition | prompt tokens | n | failed | generated tokens, median (min–max) | stopped before 64 | token-count deviation |
|---|---|---:|---:|---:|---:|---:|---:|
| Qwen2.5-0.5B | cold_process | 128 | 5 | 0 | 64 (64–64) | 0 | 0 |
| Qwen2.5-0.5B | cold_process | 512 | 5 | 0 | 64 (64–64) | 0 | 0 |
| Qwen2.5-0.5B | cold_process | 2,048 | 5 | 0 | 64 (64–64) | 0 | 0 |
| Qwen2.5-0.5B | loaded_fresh | 128 | 20 | 0 | 64 (43–64) | 4 | 0 |
| Qwen2.5-0.5B | loaded_fresh | 512 | 20 | 0 | 64 (64–64) | 0 | 0 |
| Qwen2.5-0.5B | loaded_fresh | 2,048 | 20 | 0 | 64 (64–64) | 0 | 0 |
| Qwen2.5-0.5B | loaded_cached_prefix | 128 | 20 | 0 | 25 (23–33) | 20 | 0 |
| Qwen2.5-0.5B | loaded_cached_prefix | 512 | 20 | 0 | 26.5 (23–64) | 19 | 0 |
| Qwen2.5-0.5B | loaded_cached_prefix | 2,048 | 20 | 0 | 25 (6–32) | 20 | 0 |
| Qwen2.5-1.5B | cold_process | 128 | 5 | 0 | 64 (64–64) | 0 | 0 |
| Qwen2.5-1.5B | cold_process | 512 | 5 | 0 | 51 (33–64) | 3 | 0 |
| Qwen2.5-1.5B | cold_process | 2,048 | 5 | 0 | 56 (41–64) | 3 | 0 |
| Qwen2.5-1.5B | loaded_fresh | 128 | 20 | 0 | 64 (28–64) | 2 | 0 |
| Qwen2.5-1.5B | loaded_fresh | 512 | 20 | 0 | 56.5 (27–64) | 14 | 0 |
| Qwen2.5-1.5B | loaded_fresh | 2,048 | 20 | 0 | 57.5 (37–64) | 12 | 0 |
| Qwen2.5-1.5B | loaded_cached_prefix | 128 | 20 | 0 | 30 (21–64) | 17 | 0 |
| Qwen2.5-1.5B | loaded_cached_prefix | 512 | 20 | 0 | 31 (29–45) | 20 | 0 |
| Qwen2.5-1.5B | loaded_cached_prefix | 2,048 | 20 | 0 | 31 (26–47) | 20 | 0 |

**inventory-extraction-v1** (60 cases, unconstrained output; every rate over all 60)

| model | valid JSON | schema-valid | exact record | item | quantity | action | invented values | ungrounded values | response time, median (min–max) s | first token, median s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Qwen2.5-0.5B | 60/60 | 57/60 | **35/60** | 44/60 | 47/60 | 49/60 | 13 (in 8 cases) | 6 | 1.08 (0.47–1.85) | 0.32 |
| Qwen2.5-1.5B | 60/60 | 60/60 | **44/60** | 46/60 | 54/60 | 49/60 | 31 (in 16 cases) | 2 | 2.37 (1.95–3.06) | 0.69 |

**Where the two models differ** (exact records)

| model | messages that request something | messages that request nothing | no-request messages turned into an action |
|---|---:|---:|---:|
| Qwen2.5-0.5B | 26/49 | 9/11 | 1/11 |
| Qwen2.5-1.5B | 44/49 | 0/11 | 11/11 |

Paired by case: both exact 26, only 1.5B exact 18, only 0.5B exact 9, neither 7; exact two-sided sign test on the discordant cases p = 0.122.

**Reading the tables:**
- **"First visible token"** is the first streamed event with non-whitespace generated text, timed on the client from just before the request is sent. In every request it was also the first content event.
- **Cold process** is a new server process with the model file already in the OS page cache: 100% of the file was resident before every launch (`fincore`). It is not a console reboot.
- **Cached prefix** sends a fixed prefix the server already holds (96, 480 or 2,016 tokens) plus a new 32-token suffix. `server_cache_n` confirmed the full prefix was reused in 120 of 120 requests.
- **Fresh prompt** shares only the chat template's first 24 tokens with the previous request.

## What the numbers say

1. **Server startup is the small part of a cold start.**
   - A new process was healthy in about **1.3 s** (0.5B) or **1.6 s** (1.5B).
   - After that, the cold request took about as long as a fresh request on a loaded server, slightly longer at 128 and 512 tokens.
   - The cold-process cost is therefore about 1.3–1.6 s of startup plus the full prompt read, because a new process has no cached prefix.
   - A cold console boot, with an empty page cache, would add reading the model from storage. That was not measured here; it is Phase 3.
2. **Without caching, the wait grows a little faster than the prompt.** From 128 to 2,048 tokens (16×), a fresh prompt's first token went from:
   - 1.62 to 34.1 s for the 0.5B (21×);
   - 3.40 to 64.3 s for the 1.5B (19×).

   Prompt reading, not generation, is the wait. The 1.5B model took about 2× as long as the 0.5B at every length.
3. **Prefix caching removes almost all of it.**
   - With the shared part already cached, a 2,048-token request showed its first token in **0.92 s** (0.5B) or **1.84 s** (1.5B), about 35× faster than fresh.
   - The cached wait still rose with length: 0.54 → 0.92 s and 1.06 → 1.84 s. The 32 new tokens and the first generated token have to attend over the whole context.
4. **On the extraction task, the 1.5B model's extra ~1.3 s bought better field extraction, plus a failure the 0.5B mostly avoided.**
   - Overall exact accuracy was 44/60 for the 1.5B and 35/60 for the 0.5B. The difference is **not statistically clear**: 18 against 9 discordant cases, sign test p = 0.122.
   - On the 49 messages that request something, the 1.5B was better: 44 against 26 exact, and it never lost a case the 0.5B got right.
   - On the 11 messages that request nothing, it turned **every one** into an action, for 31 invented field values in all.
   - The split is post hoc; see the protocol's [Deviations](../../docs/phase2-protocol.md#deviations).

## Paired examples (raw model replies)

| case | message | expected | Qwen2.5-0.5B | Qwen2.5-1.5B |
|---|---|---|---|---|
| x016 | Please order 4 light bulbs. Sorry, I meant 14. | light bulbs, 14, order | `{"item": "light bulbs", "quantity": 4, "action": "order"}` | `{"item": "light bulbs", "quantity": 14, "action": "order"}` |
| x039 | Please don't return the printer, we fixed it. Return the 2 broken keyboards instead. | keyboards, 2, return | `{"item": null, "quantity": null, "action": "cancel"}` | `{"item": "broken keyboards", "quantity": 2, "action": "return"}` |
| x030 | Check stock on the 24-inch monitors. | 24-inch monitors, null, check | `{"item": null, "quantity": null, "action": "check"}` | `{"item": "24-inch monitors", "quantity": null, "action": "check"}` |
| x055 | Order more. | null, null, order | `{"item": "paper clips", "quantity": 1, "action": "order"}` | `{"item": null, "quantity": null, "action": "order"}` |
| x008 | Don't order any more coffee filters. | all null | `{"item": null, "quantity": null, "action": null}` | `{"item": "coffee filters", "quantity": null, "action": "cancel"}` |
| x020 | Don't cancel the paper towel order. | all null | `{"item": null, "quantity": null, "action": null}` | `{"item": "paper towels", "quantity": null, "action": "order"}` |
| x014 | We still have 30 trash bags, so no need to reorder. | all null | `{"item": null, "quantity": null, "action": null}` | `{"item": "trash bags", "quantity": 30, "action": "check"}` |

All 27 cases where exactly one model was right are in `summary.json` (`extraction_paired.differing_cases`).

- **0.5B, invalid replies:** its three schema-invalid replies omitted keys (`{"action": "cancel"}`) or repeated them.
- **Repeated keys:** with a repeated key, Python's `json.loads` keeps the last value, as the frozen rules specify. In x028 that left `"action": "send more"`, which is not a valid action.
- **0.5B, copying:** in x055 it copied the item from a worked example in the prompt, `paper clips`.

## Files

| file | contents |
|---|---|
| `ttft-requests.jsonl` | every TTFT request: warm-ups, primes and measured requests, with client intervals, server timings, token and cache counts, and the generated text |
| `extraction-requests.jsonl` | every extraction request, with the raw model reply and timings |
| `events.jsonl` | environment (model hashes, server arguments, versions, clock offsets), busy checks, server starts and stops, RTT probes |
| `monitor/temps.log`, `monitor/busy.log` | console monitor: epoch, k10temp (m°C) and mean MHz every 2 s; `top` snapshots every 5 s |
| `server-logs/` | `llama-server`'s own log for each process |
| `summary.json`, `summary.md` | every published number, recomputed by `python3 scripts/phase2_summarize.py results/phase2/2026-11-28-b48f114` |

Removed before publication: the console's address, the console user name and home directory (shown as `~`), and desktop paths. Nothing else was edited.

## Check it

```bash
python3 scripts/phase2_summarize.py results/phase2/2026-11-28-b48f114 --check   # summaries match the raw rows
python3 scripts/phase2_scoring.py                                              # scoring rules self-test
(cd workloads/inventory-extraction-v1 && sha256sum -c MANIFEST.sha256)          # the workload is the frozen one
```
