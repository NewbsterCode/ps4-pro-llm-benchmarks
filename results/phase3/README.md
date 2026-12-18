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
| System | The Phase 1 console, kernel and llama.cpp `9c003a9` build; Qwen2.5-0.5B-Instruct Q4_K_M, re-hashed on the console before the run. |
| Server | `llama-server` pinned to 8 threads, started by a `systemd` unit on boot. |
| Client | A desktop on the LAN through an `ssh -L` tunnel, issuing one inventory-extraction request and checking the answer against the key. |
| Baseline | All times below are seconds **from the manual Linux handoff** (recorder `t0`), the moment the operator finishes the manual launch. |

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

From the handoff, the console is reachable over SSH in under a minute and returns its first
correct model answer in **77–84 seconds**, depending on configuration.

## Headless operation

Runs B and C boot to `multi-user.target` with no display or keyboard attached and reach the same
serving state as the desktop run; the readiness path needs no person after the handoff. Run B
passed 3 of 4 attempts (see Deviations); Run C passed 3 of 3.

## Graphics reservation

Run C lowers the graphics carve-out from 1,024 MiB to **256 MiB** and still boots and serves
correctly, leaving the most system RAM for the model. The lower reservation costs a few seconds
of readiness (compare Run C to Run B, same headless configuration), a worthwhile trade for the
extra memory. 256 MiB is the frozen minimal reservation.

## Deviations

- **Run B, attempt 3 of 4 failed** before reaching the serving state; the three reported Run B
  attempts are the successes. The failure is recorded in the run data.
- `vram_total_mib` is not recorded in every Run B row; Run B used the 1,024 MiB reservation by
  protocol (it changed only the boot target from Run A).

## Files

| file | what it is |
|---|---|
| [`run-a/summary-run-A.json`](run-a/summary-run-A.json) | Run A (1,024 MiB, KDE desktop), 3/3 |
| [`run-b/summary-run-B.json`](run-b/summary-run-B.json) | Run B (1,024 MiB, headless), 3/4 |
| [`run-c/summary-run-C.json`](run-c/summary-run-C.json) | Run C (256 MiB, headless), 3/3 |

Raw captures, console configuration and operator steps contain host-specific details and stay
local; only these scrubbed summaries are published.
