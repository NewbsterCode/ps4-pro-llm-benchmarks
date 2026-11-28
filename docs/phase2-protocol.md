# Phase 2 protocol (version 1.0, frozen)

Phase 2 asks two questions:
1. **How long does a user wait for the first visible token?**
2. **When does the 1.5B model's extra latency buy a more accurate answer than the 0.5B model?**

This protocol was written, and the harness smoke-tested and frozen, before any headline measurement. The commit that froze it is recorded in the Phase 2 results' `environment` rows (`harness` field) and in [`results/phase2/README.md`](../results/phase2/README.md). Any change after the freeze is listed under [Deviations](#deviations) with its reason.

## 1. Fixed system

Everything below is unchanged from Phase 1 ([manifest](hardware-software.md)):

| | |
|---|---|
| Console | PS4 Pro, Arch Linux with the KDE desktop image, kernel `7.1.7-Strawberry-General-FullLTO+` |
| Engine | llama.cpp `9c003a97ab34a69cc49243f9b02014038205ffae`, native Release build, CPU backend only (`llama-server --version`: `version: 1.1.0-dev (build 1, commit 9c003a9)`) |
| Models | Qwen2.5-0.5B-Instruct Q4_K_M, SHA-256 `74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db`; Qwen2.5-1.5B-Instruct Q4_K_M, SHA-256 `6a1a2eb6d15622bf3c96857206351ba97e1af16c30d7a74ee38970e434e9407e`. Both are re-hashed on the console at the start of every run, and the harness refuses to measure on a mismatch |

**Server arguments**, the same for every server process in Phase 2:

```bash
llama-server -m <model.gguf> -t 8 -c 4096 -np 1 --host 127.0.0.1 --port 18080
```

- **Defaults left as they are:** everything else stays at the pinned build's defaults. That means:
  - prompt caching is on (`--cache-prompt`);
  - a host-memory prompt cache of up to 8,192 MiB is kept (`--cache-ram`);
  - a warm-up run happens at startup (`--warmup`);
  - Flash Attention is `auto`;
  - the model is memory-mapped.
- **What the defaults mean for the results:** all of them are part of what a user of this build gets, so the results include them.

## 2. Transport and clock

- **Client:** a desktop computer on the same LAN as the console runs the harness (Python standard library only).
- **Path:** the client reaches `llama-server` through one `ssh -L` port forward, from desktop `127.0.0.1:28080` to console `127.0.0.1:18080`. The server listens on loopback only.
- **Connections:** every request opens a new TCP connection to the tunnel's local end, with `TCP_NODELAY` set, so each request also pays for opening an SSH channel. The median `GET /health` round trip over this path is recorded at the start and end of each loaded-server block (`rtt_probe_ms` events).
- **Starting and stopping servers:** the harness does this through one persistent SSH shell, so a launch does not include an SSH handshake.
- **Console work directory:** a hidden directory in the console user's home. KDE's file indexer skips hidden folders by default. Phase 1 showed that the indexer reacting to new files is enough to disturb a measurement.
- **Clock:** every interval is measured on the client with `time.perf_counter_ns()`, which is monotonic. The console's clock is used only to stamp monitor samples. The offset between the two clocks is recorded at the start and end of each run.

## 3. Timing boundaries

| interval | starts | ends |
|---|---|---|
| `request_to_first_visible_ms` | just before the client opens the connection and writes the request | the client reads the first streamed event whose `delta.content` contains at least one non-whitespace character |
| `request_to_first_content_ms` | same | the first event with any nonempty `delta.content` (whitespace counts); kept for comparison |
| `request_to_complete_ms` | same | the `data: [DONE]` line |
| `launch_to_health_ms` (cold only) | just before the launch command is written to the persistent SSH shell | the first `GET /health` that returns 200 with `{"status":"ok"}`, polled every 20 ms |
| `launch_to_first_visible_ms` (cold only) | the same launch stamp | the first visible token of the request, which is sent as soon as health is ok |
| `server_prompt_ms`, `server_predicted_ms` | llama-server's own `timings`, from the final stream event | |

The **first visible token** is the first streamed event containing nonempty, user-visible generated text. These do not count:
- response headers;
- the role-only event (`"delta": {"role": "assistant", "content": null}`);
- empty or whitespace-only content;
- SSE comment and keepalive lines.

## 4. Prompts

**Frozen prompt set:** [`workloads/ttft-prompts-v1/prompts.jsonl`](../workloads/ttft-prompts-v1/prompts.jsonl), built by [`bench/phase2/build_fixtures.py`](../bench/phase2/build_fixtures.py).

**Counting tokens:**
- A prompt's length is the length of its **rendered** chat prompt: the model's own chat template plus the user text, as `llama-server` tokenizes it. The count includes the template's default system message and role markers.
- Lengths are tuned to exactly **128, 512 and 2,048** tokens with the pinned server's `/apply-template` and `/tokenize`.
- The set was checked against both models' tokenizers. They share a vocabulary, and every count and rendered-prompt hash matched.

**Checking counts at run time:**
- The harness compares each fixture count with what the server reports, `prompt_n + cache_n` (`token_count_deviation`).
- Any nonzero deviation is reported, never corrected.

**What each prompt asks:** every prompt asks the model to summarize synthetic depot notes in two or three sentences. The text is original and deterministic (`bench/phase2/textgen.py`).

**Output:** `max_tokens 64`, `temperature 0`, `seed 0`, `cache_prompt true`, streamed with `stream_options.include_usage`. Generation stops early if the model ends its answer first. The actual generated count (`server_predicted_n`) and `finish_reason` are recorded for every request.

## 5. Conditions

The three conditions are measured, summarized and plotted **separately**.

### Cold process (`cold_process`)

- **One fresh process per observation.** Each observation starts a new `llama-server` process and sends one request as soon as `/health` is ok, then stops the process. The harness checks that the process has exited and the port is closed.
- **Recorded:** launch-to-health, launch-to-first-visible-token and request-to-first-visible-token.
- **Prompts:** five distinct prompts per length. Rep *r* runs the lengths rotated by *r* (128, 512, 2048 / 512, 2048, 128 / …).
- **This is a process restart, not a console reboot.**
  - The model file stays in the OS page cache between processes, so the file cache is warm. Nobody drops caches.
  - The harness records the model file's page-cache residency (`fincore`) before every launch.
  - A cold boot, with an empty page cache and a manual Linux launch, is a different event; it is Phase 3.

### Loaded model, fresh prompt (`loaded_fresh`)

- **Setup:** one server process for the whole condition, after three untimed warm-up requests.
- **Prompts:** 20 distinct prompts per length, interleaved by rep with the same rotation. Every prompt begins with a different word, so a prompt shares no content prefix with any earlier one.
- **Cache reuse:** the only prefix the server can reuse is the chat template's start, meaning the default system message and `<|im_start|>user\n`. That is **24 tokens**, confirmed in the smoke test. The reuse is unavoidable with this template and is recorded per request as `server_cache_n`.

### Loaded model, cached prefix (`loaded_cached_prefix`)

- **Server:** the same server process as the fresh condition, immediately after it.
- **Blocks:** one block per length, in the order 128, 512, 2048.
- **What each request contains:** a documented prefix, then a new suffix. The prefix is a fixed reference log and the instruction, ending in `New entry:\n`. The suffix is a different new entry each time. This models repeated work such as classification, without replaying an identical completed answer.
- **Lengths:** the suffix is always **32 tokens**, including the 5 template tokens that close the user turn and open the assistant turn. The prefix is therefore **96, 480 or 2,016 tokens**, rendered and including the template.
- **Token boundary:** the builder checks that the prefix tokenizes identically on its own and inside every full prompt.
- **Priming:** each block first sends one priming request (`s00`, recorded as `kind: prime`, not summarized). Then come 20 measured requests, `s01`–`s20`.
- **Cache-hit evidence:** `server_cache_n` (expected to equal the prefix length) and `usage_cached_tokens`.

### Test order and counts

| model order | per model |
|---|---|
| Qwen2.5-0.5B, then Qwen2.5-1.5B | busy check → cold process (5 × 3 lengths) → one server: 3 warm-ups, loaded fresh (20 × 3 lengths), then loaded cached prefix (3 blocks × (1 prime + 20)) → stop |

**Totals:** 5 cold observations and 20 + 20 warm observations per model and length. That is 30 cold and 240 warm measured requests overall. No p95 is published, because no single condition has 100 comparable observations.

### Smoke test (before the freeze)

`run_phase2.py smoke` was run once per model. It used only the three warm-up prompts, the `cached-128` prime/first-suffix pair, and the six extraction smoke messages; none of the 60 extraction cases. Every request completed with a visible token. In every request the first visible token was the first content event, and the token-count deviation was 0. Fresh prompts reused 24 template tokens and the cached-prefix request reused exactly 96. The smoke rows are not published as results, because they are not part of the frozen procedure.

Three harness defects were found and fixed before the freeze, all in console control rather than in measurement:
- launch PIDs were wrong because of `&&` with `&`;
- the remote shell broke on `& ;`;
- Windows text-mode pipes sent CR characters to the console shell.

## 6. Extraction workload

**Workload:** [`workloads/inventory-extraction-v1`](../workloads/inventory-extraction-v1/README.md), frozen and hashed in commit `1dc029c` before either model saw a case.

**Procedure, per model in the order 0.5B, then 1.5B:**
- A busy check, then a fresh server.
- Three untimed warm-ups that use smoke messages `s01`–`s03`.
- All 60 cases in file order, with identical decoding (`temperature 0`, `seed 0`, `max_tokens 128`, unconstrained output).
- Server stop.

The system prompt and examples are the same for every case, so the server reuses them as a cached prefix. That is the intended deployment.

**Metrics:**
- valid-JSON rate;
- schema-valid rate;
- whole-record exact accuracy;
- per-field accuracy;
- invented and ungrounded value counts;
- end-to-end latency, measured as request to `[DONE]`, and time to first visible token.

**Scoring:** fixed in advance; see the workload README. Malformed, truncated and failed responses stay in every denominator.

**Paired comparison:** per case, the count of cases only one model got exactly right, with an exact two-sided sign (binomial) test on those discordant cases.

## 7. Monitoring, exclusions and reruns

These rules were frozen with this protocol.

- **Exclusive access:**
  - No other session may use the console during a run.
  - Before each model's run, the harness runs the established busy check. Any process other than `top` above 5% CPU in `top -b -d 2 -n 3` counts as busy.
  - On a busy result it waits 60 s and retries, and it gives up after 10 attempts.
- **Monitor:** while a run is active, the console samples two things:
  - `k10temp` and the mean core clock, every 2 s (`temps.log`);
  - a `top` snapshot every 5 s, listing every process except `top` and `llama-server` above 5% CPU (`busy.log`).
- **Contamination rule:**
  - **Which processes count:** the monitor's own `awk` and `sleep`, and the `sshd-session` that carries the benchmark's own tunnel, are benchmark-owned and never count.
  - **When a request is contaminated:** if any other process appears in **two or more** snapshots between the request's start and end, or in the 5 s before it starts.
  - **What happens to it:** a contaminated request is kept in the raw data, flagged, and excluded from the summaries. It is re-collected once, at the end of that model's run, with the same prompt. The rerun is flagged `rerun: true`.
  - **Isolated spikes:** a single-snapshot spike is flagged and kept.
- **Failures:** a request that errors, times out, or ends without a visible token is kept as `status: failed`.
  - It counts in the failure column, and latency summaries are over successful requests.
  - It is not retried, unless the run was interrupted.
- **Interrupted runs:** completed rows are kept. The harness resumes at the first step without an `ok` row, and the interruption is recorded under [Deviations](#deviations).
  - A cached-prefix block that resumes mid-block is primed again first.
- **No outlier removal:** slow requests stay in the data and in the ranges.

## 8. Published data

| path | contents |
|---|---|
| `results/phase2/<date>-<commit>/ttft-requests.jsonl` | every TTFT request, including warm-ups, primes, failures and reruns, with the generated text |
| `results/phase2/<date>-<commit>/extraction-requests.jsonl` | every extraction request, with the raw model reply |
| `results/phase2/<date>-<commit>/events.jsonl` | environment, busy checks, server starts and stops, RTT probes |
| `results/phase2/<date>-<commit>/monitor/` | `temps.log` and `busy.log` from the console |
| `results/phase2/<date>-<commit>/summary.json` | every published Phase 2 number, recomputed by `scripts/phase2_summarize.py` |

Private host details are removed before publication: the SSH target, console user name, home directories and desktop paths.

## Deviations

Everything that happened after the freeze (commit `b48f114`) and differs from the text above:

1. **Harness defect: the per-model resume check, fixed as harness 1.0.1.**
   - **What went wrong:** the harness decides which steps are already done by step ID, and it did not filter by model. When the Qwen2.5-1.5B TTFT run started (04:00:07 UTC), it found the 0.5B rows with the same step IDs, skipped every step, and exited without sending a request.
   - **What it left behind:** its `environment`, `busy_check` and `clock_offset_end` events are kept in `events.jsonl`, and no measurement rows exist from it.
   - **The fix:** `Rows.done_ids()` now takes the model. Nothing about timing, prompts, requests or scoring changed.
   - **Who ran on which version:**
     - The 0.5B TTFT and 0.5B extraction runs ran on 1.0.
     - The 1.5B extraction and 1.5B TTFT runs ran on 1.0.1.
     - The `harness` field in every row says which.
2. **Order of runs.** Because of deviation 1, the run order was:
   1. 0.5B TTFT;
   2. 0.5B extraction;
   3. 1.5B extraction;
   4. 1.5B TTFT (04:05 UTC onward).

   The protocol's order was both TTFT runs, then both extraction runs. Each run starts its own server, so no cache state carries across runs. The 1.5B TTFT run started 15 s after the 1.5B extraction server stopped (04:05:02 UTC).
3. **Summaries added after the freeze, with no scoring rule changed.** `scripts/phase2_summarize.py` gained three things after the data was seen:
   - the generated Markdown tables (`summary.md`);
   - a descriptive split of the extraction cases into messages that request something and messages that request nothing (`split`);
   - **exploratory** sign tests within that split (`post_hoc_by_split`).

   The split was chosen *after* seeing the results. Treat its p-values as descriptive, not as a pre-registered test. The pre-registered comparison is the overall paired sign test.
