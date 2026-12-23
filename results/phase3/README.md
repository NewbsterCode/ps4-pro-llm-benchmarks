# Phase 3 results: boot recovery, service readiness, headless operation

These are **Phase 3 measurements**, taken on 2026-12-06 under the frozen Phase 3 protocol
([summary](../../docs/phase3-protocol.md)). They are separate from the Phase 1
[historical baseline](../historical/2026-11-26-baseline/) and the Phase 2
[results](../phase2/README.md); neither is changed or replaced.

Phase 3 answers the operational questions a CPU benchmark leaves open: starting from a cold
console, how long until Linux is running, until `llama-server` is healthy and warmed up, and
until the first *correct* model answer comes back — and whether all of that holds with no display
attached.

| | |
|---|---|
| Runs | Three runs, recorded with the boot recorder (`bench/phase3/`). Each run is 3 successful timed attempts. |
| System | The Phase 1 console, kernel and llama.cpp `9c003a9` build; Qwen2.5-1.5B-Instruct Q4_K_M, re-hashed on the console before the run. |
| Server | `llama-server` pinned to 8 threads, started by a `systemd` unit on boot. |
| Client | A desktop on the LAN through an `ssh -L` tunnel, issuing one inventory-extraction request and checking the answer against the key. |
| Baseline | Service readiness times are seconds **from the manual Linux handoff** (recorder `t0`), the moment the operator finishes the manual launch. |

## Boot recovery

This console **cannot cold-boot Linux on its own** — it always requires a manual launch after a
cold power-on (the feasibility study closed this question; there is no standalone path on our
unit). The manual launch is human-paced and we do not report it as a single figure. What the
recorder measures is everything after the handoff, which is fully automatic.

## Service readiness

Seconds from the manual Linux handoff, median (min–max), n = 3 successful attempts per run.

| run | graphics reservation | session | SSH login | `llama-server` healthy | warm-up complete | first correct answer |
|---|---|---|---:|---:|---:|---:|
| A | 1,024 MiB | KDE desktop (autologin) | 51.3 (39.9–57.7) | 55.0 (43.6–61.6) | 72.8 (61.1–79.1) | 76.7 (64.9–82.4) |
| B | 1,024 MiB | headless (`multi-user.target`) | 58.5 (51.1–65.5) | 61.6 (54.2–68.9) | 76.5 (69.2–83.8) | 79.1 (71.8–86.5) |
| C | 256 MiB | headless (`multi-user.target`) | 63.8 (57.5–64.9) | 66.8 (60.7–68.1) | 81.7 (75.6–83.0) | 84.3 (78.2–85.6) |

Median time to the first correct answer ranged from 76.7 to 84.3 seconds.

## Headless operation

Runs B and C boot to `multi-user.target` with no display or keyboard attached and reach the same
serving state as the desktop run; the readiness path needs no person after the handoff. Run B
passed 3 of 4 attempts (see Deviations); Run C passed 3 of 3.

## Graphics reservation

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

## Deviations and corrections

- **Run B, attempt 1 of 4 failed** at `tcp22_first_accept`. Attempts 2–4 succeeded
  and each recorded 1,024 MiB of VRAM. Only the failed attempt lacks that measurement.
- Earlier documentation identified the wrong model and failed attempt. The recorder
  and service configuration specify Qwen2.5-1.5B-Instruct Q4_K_M.
- The original summarizer used the first attempt to select metrics. Restoring the
  16 missing Run B aggregates leaves all attempt rows and previous statistics intact.
  Run `python3 scripts/verify_phase3.py` from the repository root to check the
  aggregates and both tables against the published attempts.

## Files

| file | what it is |
|---|---|
| [`run-a/summary-run-A.json`](run-a/summary-run-A.json) | Run A (1,024 MiB, KDE desktop), 3/3 |
| [`run-b/summary-run-B.json`](run-b/summary-run-B.json) | Run B (1,024 MiB, headless), 3/4 |
| [`run-c/summary-run-C.json`](run-c/summary-run-C.json) | Run C (256 MiB, headless), 3/3 |

Raw captures, console configuration and operator steps contain host-specific details and stay
local; only these scrubbed summaries are published.
