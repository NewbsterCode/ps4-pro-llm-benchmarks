# Methodology

Every run used the build and models listed in the [manifest](hardware-software.md). Inference ran only on the console's CPU, with nothing else of ours running on the console during the timed runs.

## 1. Build verification

Before any measurement, we checked four things:
- `llama-cli --version` reported commit `9c003a9`, built with GCC 15.2.1 for Linux x86_64.
- The configure log showed `-march=native` with only the CPU backend.
- The SHA-256 of each GGUF file matched its Hugging Face LFS object ID.
- A one-request `llama-server` smoke test returned a well-formed chat completion.

The smoke test was a sentiment question: *"The battery died after two days and support never answered my emails."* The 0.5B model answered **"neutral"**. Prompt processing ran at 61.5 tokens/s and generation at 25.7 tokens/s. The answer came back quickly, and it was wrong: an early sign of the theme in the [case study](botbrain-case-study.md).

## 2. Thread scaling

```bash
llama-bench -m qwen2.5-0.5b-instruct-q4_k_m.gguf -t 4,6,8 -p 128 -n 64 -r 3 -o md
```

- **Two separate tests:** `pp128` times processing a 128-token prompt, and `tg64` times generating 64 tokens from an empty context. Prompt processing and generation are reported separately because they stress the CPU differently: prompt processing is batched matrix-matrix work, while generation is matrix-vector work bound by memory bandwidth.
- **Repetitions:** 3 per test. The figure is the mean, and ± is the standard deviation.
- **Temperature:** sampled every second from `k10temp` (`thread-scaling-temps.csv`).

## 3. Sustained service (30-minute soak)

- **Server:** `llama-server -t 8 -c 4096 -np 1` with Qwen2.5-1.5B-Instruct Q4_K_M, listening on loopback.
- **Client:** a Python client on the console sent one request at a time, with no pause, for 1,800 s. It cycled a 60-line test set of short game-chat messages.
- **Request:** each request used BotBrain's production classification prompt with nine one-shot examples, constrained by llama.cpp's JSON-schema grammar. Settings were temperature 0, seed 0 and up to 64 tokens. The prompt is about 700 tokens, of which about 690 are a shared prefix that the server caches.
- **Recorded per request:** wall time, the server's prompt and generation timings, cache size and parse result.
- **Sampled every 5 s:** `k10temp` and the mean of the per-core `cpu MHz` values.
- **Warm-up:** there was no warm-up, so request 1 was a cold start.

## 4. Application deadline: output format (BotBrain Round 3)

This was a paired comparison of output formats on the same model and server. Only the output instructions, the way the nine examples were written out, and the decoding grammar changed:

| format | output | grammar |
|---|---|---|
| A: production JSON | `{"purpose": …, "subject": …, "quantity": …, "confidence": …}` (~28 tokens) | JSON schema |
| B: label only | `ITEM_REQUEST` (~4 tokens). It drops fields BotBrain requires, so it cannot be used | 9-label choice |
| C: compact | `ITEM_REQUEST\|heavy leather\|2\|0.9` (~10.5 tokens), decoded back to the exact production JSON before any checks | `LABEL\|subject\|qty\|conf` |

- **Transport:** a Python client on a desktop, through an `ssh -L` tunnel to `llama-server` on the console. The tunnel's median round trip was 15.2 ms.
- **Cold phase:** the server was restarted before each format, and the first request was timed.
- **Warm phase:** a single server instance ran 2 passes over the same 83 human-labelled lines plus 9 extra cases. Pass 1 ran A, B, C; pass 2 ran C, B, A. Each format block began with 3 unscored warm-ups. All 498 timed requests on the primary lines reused the cached prompt prefix.
- **Latency:** client wall time. The p95 uses linear interpolation between closest ranks, the method in `scripts/verify_results.py`.
- **Offline pipeline replay:** done on the desktop, not the console. Each timed request was replayed through BotBrain's own offline test fixture, which consists of a fake game, the bridge, the decision service and the classification stage.
  - A scripted classifier returned that request's recorded answer after its measured latency.
  - The bridge applied its 2,500 ms decision deadline.
  - We counted whether a usable decision came back or the stage fell back (TIMEOUT), and whether anything allowed an item handoff, a craft or an inventory change.

BotBrain's code, prompt and chat datasets are private, so parts 4 and the quality numbers are an **application case study**. You can recompute every timing from the published request-level data, but you cannot re-run the classifier. Phase 2 of the [roadmap](../ROADMAP.md) adds a public synthetic structured-output benchmark with an answer key, so this kind of test can be reproduced.

## 5. Phase 2: time to first token and structured extraction

Phase 2 has its own versioned, frozen [protocol](phase2-protocol.md). It covers server arguments, transport, timing boundaries, the three cache conditions, prompt construction, test order, repetition counts, monitoring, and the exclusion and rerun rules. The extraction task and its scoring rules are in [`workloads/inventory-extraction-v1`](../workloads/inventory-extraction-v1/README.md). Results are in [`results/phase2/`](../results/phase2/README.md).

## 6. Phase 3 boot and service readiness

The [protocol](phase3-protocol.md) starts the desktop monotonic timer at manual handoff.
We report medians and ranges for successful attempts only. A correct retry cannot
rescue an incorrect first answer. Each metric counts only attempts with a numeric
observation. The supplementary comparison subtracts the estimated time of the first
logged kernel message from each answer time before taking the median. Memory comes
from the first scheduled sample at or after 300 seconds on the console boot clock.
See the [results and deviations](../results/phase3/README.md).
