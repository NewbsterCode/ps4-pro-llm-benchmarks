# Phase 3 Run B protocol: headless boot, paired with Run A (version 1.0, frozen before attempt 1)

**Status:** frozen 2026-12-06 (UTC), before any Run B boot. The files and their SHA-256 are in `FREEZE-MANIFEST.sha256`, next to this file. Changes after the freeze go under [Deviations](#deviations). **Not for publication** until the paired A/B results have been reviewed.

**Run A is preserved as it was:**
- `private/phase3-run-a/` (raw files, protocol with its nine deviations, `FREEZE-MANIFEST.sha256`, `RUN-A-DATA.sha256`);
- recorder 1.0, kept byte-identical at `private/phase3-run-a/recorder-1.0/boot_recorder.py` (SHA-256 `a5f8abc8…c9864c5`, matching Run A's freeze manifest).

## 1. The only change from Run A: graphical startup

| | Run A | Run B |
|---|---|---|
| `systemctl get-default` | `graphical.target`, from the distro default `/usr/lib/systemd/system/default.target`; there was no `/etc/systemd/system/default.target` | **`multi-user.target`**: `/etc/systemd/system/default.target` → `/usr/lib/systemd/system/multi-user.target` |
| SDDM | enabled and started (autologin into Plasma on Wayland) | **still installed and enabled** (`display-manager.service` alias). Not started, because only `graphical.target` pulls in the display manager |
| KDE packages | installed | installed, unchanged |

- **When and how:** set on 2026-12-06 at 06:13:45 UTC with `sudo systemctl set-default multi-user.target`, in Run A attempt 3's boot. The log is `console-change-log.txt`.
- **Checked after the change:** `multi-user.target` still pulls in `ps4-llm`, `ps4-ready`, `sshd` and NetworkManager.

**Rollback (exact):**

```bash
sudo rm /etc/systemd/system/default.target && sudo systemctl daemon-reload
systemctl get-default   # expect graphical.target (distro default)
```

`sudo systemctl set-default graphical.target` also restores graphical boot. It leaves a symlink that did not exist before Run B.

**Unchanged from Run A:**
- the drive (Maxone USB HDD ST9500325AS, root `psxitarch`);
- the 1,024 MiB graphics reservation;
- the kernel and cmdline;
- llama.cpp `9c003a9`;
- the Qwen2.5-1.5B Q4_K_M model (SHA-256 `6a1a2eb6…e407e`);
- `ps4-llm.service` and `ps4-ready.service` (same files and hashes);
- server arguments `-t 8 -c 4096 -np 1 --host 127.0.0.1 --port 18080`;
- wired Ethernet with DHCP;
- the desktop path: one SSH login, the persistent shell, and an `ssh -L 28080` tunnel;
- the warm-up (`s01`) and the scored client request (`s05`), with the same success rule;
- the memory point (CLOCK_BOOTTIME ≥ 300 s);
- every polling interval and stage limit.

## 2. Recorder 1.0.1 (frozen before this change was measured)

**Measurement path, unchanged from 1.0:**
- TCP every 250 ms, with a 500 ms connect timeout;
- SSH every 500 ms, with `ConnectTimeout=3`, stamped at the VERBOSE `Authenticated to` line;
- the persistent shell, then the tunnel;
- `/health` every 100 ms;
- warm-up, then client, then at most one retry;
- the memory point;
- a 900 s limit per stage.

**What 1.0.1 adds:**
1. **Root-disk identity.**
   - **How:** the mounted `/` is resolved to its partition, and the partition to its parent disk in `lsblk -J -b`. All must hold: ext4, label `psxitarch`, transport `usb`, model `ST9500325AS`, size `500107862016` B.
   - **Where:** both preflight (blocking) and the post-boot capture (`identity_check` row).
   - **Tests:** `bench/phase3/test_identity.py`, 16/16 passing. They cover the clone as `sdb` (the console's live output) and as `sda` (names swapped). They reject:
     - a wrong parent, in which a `psxitarch` ext4 partition is placed on the internal SATA disk, under either name;
     - a single wrong size, transport, model, label or fstype;
     - a source missing from the tree;
     - unparseable output.
2. **Boot-mode check (`--mode headless`), post-boot, per attempt.** Headless means all of:
   - the default target is `multi-user.target`;
   - `sddm.service` was never started this boot (`ActiveEnterTimestampMonotonic` 0);
   - `graphical.target` was not reached;
   - no `sddm`, `Xorg`, `Xwayland`, `kwin_wayland`, `plasmashell`, `startplasma-*` or `ksmserver` process is running.

   Both modes also require:
   - `ps4-llm` active;
   - the `ps4-ready` record says `ok`.

   Key-based SSH working is shown by the `ssh_first_auth` row and by the capture itself, which runs over SSH.
3. **Supplementary capture built in** (formerly Run A deviation 3): the first kernel messages, NetworkManager/DHCP, sshd logins, SDDM/Plasma journal lines (expected `none` in B), and the previous boot's last journal entry, for the off time.
4. **Power-off countdown.**
   - **Mark:** the operator presses Enter when the power light is fully **off**.
   - **Countdown:** the recorder counts 60 s, then beeps and announces that the power button may be pressed. Keys typed during the countdown are discarded.
   - **Recorded off times:** `light_off_to_power_mark_s` (operator-observed), plus the journal-based off time (the previous boot's last journal entry to the power mark, on the console wall clock; about ±2 s).
5. **Operator report after `DONE`:** exploit attempts, payload sends, missed or late marks, and notes. It is written to `timeline.jsonl` as `operator_report`, after the measurement.

**Preflight gating change:**
- the KDE-owned user files (`~/.config/*`) are now **warnings**, not failures, because Plasma rewrites them itself (Run A deviation 5, seen again before Run B: the applet config changed after its updated digest);
- `autologin.conf`, `/etc/environment` and the three Phase 3 files still block.

## 3. Endpoints and comparison (predeclared)

| endpoint | definition |
|---|---|
| **Primary** | desktop T0 (the operator's Enter right after sending the payload command) → receipt of the first exactly correct client response (`first_correct_client_response_s`) |
| **Secondary** | first kernel message (`Linux version`), placed on the T0 axis by the same clock mapping as Run A (deviation 2), → first correct response (`first_correct_client_response_from_kernel_s`) |
| **Memory** | MemAvailable at the first check with console CLOCK_BOOTTIME ≥ 300 s, after the client stage (`mem_available_mib_at_memory_point`) |

**Also reported, but not endpoints:**
- the manual stage (power mark → T0), separately and never added to Linux time;
- each stage on both axes;
- warm-up and client request durations;
- SSH readiness;
- the first desktop `/health` success, **an observation through the tunnel**: it cannot precede SSH plus the tunnel;
- console-side readiness from the `ps4-ready` probe (`probe_first_ok_from_kernel_s`), separately;
- MemAvailable at the probe's first ok;
- model hash, VRAM, root disk, boot mode, failed units, coredumps;
- off time and operator report.

**Comparison:** `bench/phase3/compare_runs.py`. For each configuration it reports:
- every attempt;
- the success count;
- the median and range (min–max) of successful attempts;
- **B − A** as the difference of medians;
- whether the ranges overlap, and how many of the 9 cross pairs have B below A.

With three boots each, no significance test is made, and differences are described, not generalized.

**Success rule (as Run A):** every stage completes and the **first** client answer is exactly correct. Every attempt is kept, failures included. A failed attempt keeps its number; the next boot takes the next number.

## 4. Procedure per attempt

See `OPERATOR-STEPS-B.md`.
- **Shutdown:** `shutdown --mode headless`. Preflight must pass, then `systemctl poweroff`.
- **Recording:** `record --mode headless --run B --attempt N`.
  - The power-light-off mark starts the 60 s countdown.
  - Power mark, then manual launch, then the T0 Enter right after sending the payload command, as in Run A.
  - Hands off until `DONE`, then the operator report.
- **Exclusive access:** checked by preflight and recorded in each capture.

**First boot after the change:** Run B attempt 1 is the first boot with `multi-user.target`. Its preceding shutdown is from Run A attempt 3's graphical boot, so Plasma may save its state at that shutdown. That affects only KDE-owned files and is recorded as a warning.

## Deviations

1. **Attempt B1: the marks were taken in the wrong order (operator account, 2026-12-06).**
   - **Why:** the operator did not know about the new [0/2] light-off prompt. After `shutdown`, they waited about 60 s on their own.
   - **What each Enter actually marked:**
     - the [0/2] Enter (06:29:42.8 UTC, recorded as `power_light_off_mark`) was pressed **at PS4 power-on**;
     - the countdown then ran during the exploit;
     - the [1/2] Enter (06:30:47.8 UTC, recorded as `power_on_mark`, 65.0 s later) came after the exploit, when the operator was ready to send the payload;
     - T0 was 06:31:07.1 UTC.
   - **Consequences:**
     - B1's recorded `manual_power_to_handoff` of 19.3 s is wrong. The operator-attributed manual stage is about 84.3 s, from the [0/2] Enter to T0.
     - No light-off moment was captured, so B1 has no operator-observed off time. The about-60 s wait is the operator's estimate.
   - **What the data keeps:** raw rows stay as recorded. The summary will label B1's marks as missed or mislabelled, from the operator's report.
2. **Attempt B1: the Linux launch failed before Linux started.**
   - **What happened:** after sending the payload, the PS4's power light went **white**, not the expected blue. Port 22 never opened.
   - **Recorded as:** the recorder records B1 as a failure at `tcp22_first_accept` after its 900 s limit.
   - **Attribution:** a manual or launch-stage failure. Linux never ran, so the headless setting cannot have affected it. B1 is kept as an attempt and is not retried under the same number.
3. **Attempt B2 has no preflight.** The console is not running Linux after B1, so `shutdown --mode headless` cannot run. The operator powers the console fully off from the PS4 system software instead. B2's post-boot capture records everything preflight would have shown: root-disk identity, boot mode, VRAM, config and model hashes, and units.

## Appendix: Run A preservation check (before the Run B freeze)

**`RUN-A-DATA.sha256`:** every raw file, `preflight.jsonl`, `summary-run-A.json` and the raw CSV verify.
- **The one exception:** `bench/phase3/summarize_run.py`, which was extended for Run B. The Run A version was rebuilt by reversing those edits and is kept at `private/phase3-run-a/summarize_run-runA.py`.
- **The rebuild is exact:** its SHA-256 `059fc1e1…48966e` is the hash recorded in `RUN-A-DATA.sha256`.
- **Run A values still agree:** the extended summarizer reproduces every Run A summary column unchanged.

**Run A `FREEZE-MANIFEST.sha256`:** four files no longer match, all accounted for.

| file | why it no longer matches | where the frozen version is kept |
|---|---|---|
| `bench/phase3/boot_recorder.py` | now 1.0.1 | 1.0 kept byte-identical at `private/phase3-run-a/recorder-1.0/boot_recorder.py` (`a5f8abc8…`) |
| `bench/phase3/summarize_run.py` | Run A deviation 9, then the Run B fields | the frozen pre-Run-A version is **not** retained. The Run A data version is retained, as above |
| `PROTOCOL-RUN-A.md` | deviations 1–9 appended, as intended | — |
| `expected-console-sha256.json` | Run A deviation 5 | the frozen version is kept at `expected-console-sha256.v1-baseline.json` (`3bc3b059…`, which matches) |

**Run A disk identity from retained evidence** (`private/phase3-run-a/run-a-disk-identity-evidence.txt`): the persisted kernel journals of every Run A boot show the same thing.
- **Which disk:** the root ext4 filesystem `d847b521-91be-4b4f-97e4-241a42926af4` mounted from the UAS disk behind the "Maxone USB 3.0" bridge, with 976,773,168 × 512 B = **500,107,862,016 B**.
- **Its name in each boot:**

| boot | clone named |
|---|---|
| A1 | `sdb` |
| A2 | `sda` |
| A3 | `sdb` |

- **Each boot had exactly one other disk:** the 2 TB SATA `ST2000LX001`.
- **Drive model string `ST9500325AS`:** read directly in A2 (capture) and A3 (supplementary `lsblk`).
- **Remaining uncertainty:** for A1 the model string itself was not read. Its identity rests on the same filesystem UUID, the 500,107,862,016 B size, the UAS transport and the Maxone bridge.
4. **Attempt B4 added (operator decision, 2026-12-06, after B1 failed).** B1 failed before Linux started (deviation 2). Run B will have four attempts, B1–B4, so that three of them are Linux boots, as in Run A.
   - B4 was decided **before** B2 or B3 was measured. Its outcome does not depend on any Run B timing result.
   - All four attempts are reported.
   - The success count is out of four.
   - Medians and ranges use successful attempts only, as frozen.
5. **B2's journal-based off time is not meaningful.**
   - **The value:** 1,419.0 s, from the previous Linux journal entry at 06:28:11.7 UTC (Run A attempt 3's boot) to B2's power mark.
   - **Why it is wrong:** between those two moments, the console ran the PS4 system software after B1's failed launch, which writes no Linux journal.
   - **The off time that applies:** B2's off time is the operator-observed `light_off_to_power_mark_s` = **70.3 s** (≥ 60 s, countdown honoured).
   - **B2's marks:** normal. The operator report gives 3 exploit attempts and 1 payload send.
6. **Attempt B4: the power mark was probably late, and the first power-on did not take.**
   - **Operator report:** after the first power-button press the light came on and then went off. A second press was needed.
   - **The recorded marks:**
     - light-off mark at T0 − 277.5 s, then the countdown completed;
     - power mark at T0 − 8.8 s.
   - **Why 8.8 s cannot be the power-on:** every other attempt needed 80–709 s from power-on to payload, and B4 still took one exploit attempt. So the [1/2] Enter was very likely taken after the exploit, not at power-on.
   - **Consequence:** B4's `manual_power_to_handoff_s` (8.8 s) is **not usable** and is excluded from the manual-stage description.
   - **B4's off time:** the light-off mark is valid. The journal-based off time is 286.5 s, an upper bound that includes the failed first power-on.
   - **Not affected:** the measured endpoints start at T0 or later.
7. **The shutdown before B4 printed** `Connection to 192.168.1.211 closed by remote host.`: the poweroff closed the SSH session before `ssh` exited. Port 22 then closed normally. Benign.
8. **Not interleaved:** Run A (02:51–05:59 UTC) and Run B (06:31–07:30 UTC) were run back to back on the same evening. Any drift over time (temperature, network) is confounded with the configuration.
