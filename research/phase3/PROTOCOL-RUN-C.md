# Phase 3 Run C protocol: headless, 256 MiB graphics reservation, paired with Run B (version 1.0, frozen before attempt 1)

**Status:** frozen 2026-12-06 (UTC), before any Run C boot. The files and their SHA-256 are in `FREEZE-MANIFEST.sha256`; changes after the freeze go under [Deviations](#deviations). **Not for publication** until the Phase 3 results are reviewed.

**Checkpoint:** the Run A/B tooling and protocols are committed on the local branch `research/phase3-boot` (`94b8b6b`, not pushed). The preserved Run A summarizer `bench/phase3/legacy/summarize_run-runA.py` was re-verified against its original digest `059fc1e1…48966e`.

## 1. The only intended change from Run B: the graphics reservation

The reservation is fixed before Linux starts, by the Linux payload the operator sends from the desktop.
- **Where it is not set:** the clone's boot partition holds only the kernel and initramfs. Neither the kernel cmdline nor amdgpu sets a VRAM limit (`vramlimit` -1, `vis_vramlimit` 0).
- **Run C:** the payload file changes, nothing else.

| | Run B (known-good) | Run C |
|---|---|---|
| send script | `D:\ISO\send-payload.cmd`, SHA-256 `d027292dd38b0af66be48704cab6d8b8788e981ab3ac59381b5c4a9f1b29326a`, unchanged | `private/phase3-run-c/send-payload-256mb.cmd`, SHA-256 `ad094b9732ea7f742bc3a8fb48ebeb27a1acd0e9311bfcefdeecd5e2cb97b623`. A copy of the B script; only the payload path and the pinned hash differ |
| payload | `D:\ISO\linux-1024mb.elf`, SHA-256 `623c3b68592437b612ede22a4fc1a6f1eef6b17c4b16a1270100ece04cb3c98f` | `D:\ISO\linux-256mb.elf`, SHA-256 `bef32f64b560e7541f094dd89c8d012256368ec6d89c880df2547ef2a306a4f6`, as listed in the operator's `D:\ISO\SHA256SUMS`. The script refuses to send any other bytes |
| nominal reservation | 1,024 MiB | 256 MiB (nominal difference 768 MiB) |

**Hash pinning:** both scripts check the payload's SHA-256 before sending; on a mismatch nothing is sent.

**Fixed, as in Run B, and checked or recorded per boot:**
- **Drive:** the Maxone USB HDD (ST9500325AS, root `psxitarch`), checked by the root-disk test.
- **Boot target:** `multi-user.target`, checked by the headless test. SDDM is installed but never started.
- **Kernel and initramfs:** on the clone's vfat partition, `bzImage.belize` SHA-256 `0721138983…19242480` and `initramfs.cpio.gz` `3f373bd6…bf588`. Both match the operator's `SHA256SUMS`; neither payload changes them.
- **Kernel cmdline:** recorded per boot. It must equal Run B's. If the 256 MiB payload supplies a different cmdline, that is reported as a deviation, because it is part of the payload variant.
- **Model and engine:** Qwen2.5-1.5B Q4_K_M, SHA-256 `6a1a2eb6…e407e`; llama.cpp `9c003a9`.
- **Services:** `ps4-llm.service` and `ps4-ready.service`, same files and hashes. Server arguments `-t 8 -c 4096 -np 1 --host 127.0.0.1 --port 18080` (eight threads, one slot).
- **Network path:** wired DHCP, one SSH login, the persistent shell and the `ssh -L` tunnel.
- **Requests:** warm-up `s01`, scored client `s05`, with the same success rule.
- **Timing:** the same timing boundaries, polling intervals, stage limit, 300 s memory point, 60 s off-time countdown and operator markers as Run B.

**No console-side file changes for Run C.**

## 2. How the active reservation is verified on each successful boot

**Recorder 1.0.2:** the measurement path is unchanged from 1.0/1.0.1. `--vram-mib 256` runs `verify_reservation` in the post-boot capture (row `identity_check.reservation`, flag `capture_done.reservation_ok`). It passes only if **all** of these hold:
1. sysfs `mem_info_vram_total` is 256 MiB;
2. the kernel log `amdgpu … VRAM: <n>M` line shows 256;
3. the kernel log `Detected VRAM RAM=<n>M` shows 256;
4. amdgpu `vramlimit` is -1 or 0, so no driver-side limit stands in for a real reservation;
5. the kernel cmdline carries no `vram` option.

**Also recorded, but not gating:**
- visible VRAM and GTT totals;
- Linux `MemTotal`;
- the kernel `Memory: …K/…K available` line;
- the e820 block at 4 GiB (1,024 MiB `device reserved` under Run B);
- amdgpu `vis_vramlimit` and `gttsize`;
- the cmdline.

**Tests:** `bench/phase3/test_identity.py`, 24/24 passing.
- The 8 reservation cases include the console's real 1,024 MiB output, accepted as 1,024 and rejected as 256, and a 256 MiB case synthesized from it.
- They also reject a sysfs/kernel mismatch, a driver-side `vramlimit`, a cmdline vram option, and unparseable output.

**Valid Run C attempt:** the recorder's success (every stage completed, first answer exactly correct) **and** `reservation_ok` at 256 MiB. A boot that runs with any other reservation is retained and reported, but it is not a Run C measurement.

## 3. Attempts, endpoints and comparison

**Attempts:**
- **Scheduled:** three attempts, C1–C3. **No replacement attempts:** a failure keeps its number.
- **Reporting:** every outcome is retained. Successful inference is reported **over the 3 scheduled attempts**.

**Recorded for each successful boot:**
- actual VRAM;
- Linux MemTotal;
- MemAvailable at 300 s;
- T0 → first correct answer (primary);
- first kernel message → first correct answer (secondary);
- warm-up and client durations;
- SSH readiness;
- first desktop `/health` (an observation through the tunnel);
- console-side readiness (`ps4-ready`), reported separately;
- model hash, failed units, coredumps;
- off time (operator light-off mark, and journal);
- the operator report.

**Comparison:** `bench/phase3/compare_runs.py --a private/phase3-run-b/raw --a-run B --a-vram-mib 1024 --b private/phase3-run-c/raw --b-run C --b-vram-mib 256 --scheduled-b 3`. It reports individual rows, medians, ranges, the **actual n** for each statistic, C − B, range overlap and cross pairs.
- **The baseline:** Run B's valid attempts, B2–B4. B1 failed before Linux started and is listed.
- **What Linux gains:** C − B of median MemTotal, against the nominal 768 MiB. MemAvailable at 300 s is reported the same way.
- **Limits:** three boots per configuration, so differences are described, not tested. B and C run on different days and are not interleaved.

## 4. Return to the known-good 1,024 MiB configuration

**Rollback:** no console-side change has to be undone. At the next boot, send the 1,024 MiB payload with the unchanged known-good script, `D:\ISO\send-payload.cmd` (`linux-1024mb.elf`, `623c3b68…`).

**Verifying the rollback:**
- With Linux running after that boot, run:

  ```
  python bench/phase3/boot_recorder.py preflight --mode headless --config private/phase3-run-c/console.json --expect-hashes private/phase3-run-c/expected-console-sha256.json
  ```

  It must print `(now 1024 MiB)`.
- For the full check, also run `smoke --mode headless --vram-mib 1024`, so that `reservation_ok` is true at 1,024.

**The console's other state stays at Run B's:** headless `multi-user.target`. Graphical boot is restored separately with `sudo rm /etc/systemd/system/default.target && sudo systemctl daemon-reload` (Run B protocol, section 1).

## Deviations

None yet.
