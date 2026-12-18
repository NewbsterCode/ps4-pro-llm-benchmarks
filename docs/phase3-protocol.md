# Phase 3 protocol: boot recovery, service readiness, headless operation

Frozen protocol for the Phase 3 operations measurements. It defines what is timed, from which
instant, and how the three runs differ. Host-specific operator steps (addresses, user names, home
paths) are kept out of this document per the Phase 2 publication convention.

## What is measured

A boot recorder (`bench/phase3/boot_recorder.py`) runs on a LAN client and records the wall-clock
instant of each readiness milestone, all relative to a single zero point, **`t0` = the manual
Linux handoff** — the moment the operator finishes the manual launch and the console is left to
come up on its own. Every published figure is seconds from `t0`.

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

- Console, kernel and llama.cpp `9c003a9` build as in Phase 1; Qwen2.5-0.5B-Instruct Q4_K_M,
  re-hashed on the console before the run.
- `llama-server` is started by a `systemd` unit on boot, pinned to 8 threads.
- Runs are taken with exclusive console access; no competing workload is scheduled during a run.

## Boot recovery

The console has **no standalone cold-boot path to Linux** on our unit: a manual launch is required
after every cold power-on. That manual step is human-paced and is not reported as a timed figure;
Phase 3 times only the automatic sequence after `t0`.

## Deviations

- Run B recorded 4 attempts, 3 successful; the published Run B figures are the three successes.
- `vram_total_mib` is absent from some Run B rows; by protocol Run B used the 1,024 MiB
  reservation (it changed only the boot target from Run A).

## Scope

Phase 3 covers boot recovery, service readiness and headless operation. Wall-power measurement is
not part of this phase.
