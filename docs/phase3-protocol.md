# Phase 3 protocol: boot recovery, service readiness, headless operation

Frozen protocol for the Phase 3 operations measurements. It defines what is timed, from which
instant, and how the three runs differ. Host-specific operator steps (addresses, user names, home
paths) are kept out of this document per the Phase 2 publication convention.

## What is measured

A boot recorder (`bench/phase3/boot_recorder.py`) runs on a LAN client and times each milestone
with the desktop monotonic clock (`time.perf_counter_ns()`) relative to **`t0` = the manual
Linux handoff** — the moment the operator finishes the manual launch and the console is left to
come up on its own. The primary readiness table uses seconds from `t0`.
The supplementary comparison uses the first recorded kernel message as its timing origin.

Milestones:

1. **SSH login** — first successful authenticated SSH session to the console.
2. **`llama-server` healthy** — first `200 OK` from the server's `/health` endpoint, reached
   through an `ssh -L` tunnel.
3. **Warm-up complete** — a single warm-up request has returned, so the model weights and runtime
   are resident.
4. **First correct answer** — a client inventory-extraction request returns and its answer matches
   the key exactly.

The recorder also captures available memory at a fixed post-boot point and the graphics
reservation in effect.

## Runs

| run | graphics reservation | boot target | display |
|---|---|---|---|
| A | 1,024 MiB | graphical (KDE/SDDM autologin) | attached |
| B | 1,024 MiB | `multi-user.target` | none (headless) |
| C | 256 MiB | `multi-user.target` | none (headless) |

Run B changes only the default `systemd` target relative to Run A. Run C additionally lowers the
graphics carve-out to the minimal reservation. Each run reports three successful timed attempts.

## System and exclusivity

- Console, kernel and llama.cpp `9c003a9` build as in Phase 1; Qwen2.5-1.5B-Instruct Q4_K_M,
  re-hashed on the console before the run.
- `llama-server` is started by a `systemd` unit on boot, pinned to 8 threads.
- Runs are taken with exclusive console access; no competing workload is scheduled during a run.

## Boot recovery

The console has **no standalone cold-boot path to Linux** on our unit: a manual launch is required
after every cold power-on. That manual step is human-paced and is not reported as a timed figure;
Phase 3 times only the automatic sequence after `t0`.

## Deviations

- Run B attempt 1 failed at `tcp22_first_accept` before capture. Attempts 2–4
  succeeded and recorded `vram_total_mib` of 1,024 each.

## Scope

Phase 3 covers boot recovery, service readiness and headless operation. Wall-power measurement is
not part of this phase.
