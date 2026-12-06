# Phase 3 Run A protocol: instrumented KDE baseline boot (version 1.0, frozen before any timed boot)

**Status:** frozen 2026-12-06 (UTC) after the smoke test and before any timed boot. Files and their SHA-256 are in `FREEZE-MANIFEST.sha256`, next to this file. Any change after the freeze goes under [Deviations](#deviations). **Not for publication** until Run B (headless) is measured. This file lives under `private/`, which is never committed.

**Starting evidence:** `BASELINE-KDE-2026-12-05.md`, a read-only inventory from the clone's first boot. That boot was **untimed** for this experiment and is not an attempt.

## 1. Question

How long does it take, from the manual Linux launch handoff, until a client on the desktop gets a correct answer from the inference service? This run measures it with KDE/SDDM autologin running, as the system was inventoried. **Run B** repeats this protocol unchanged with graphical startup disabled. A smaller graphics reservation is a later, separate comparison and is **not** part of A or B.

## 2. Fixed system (Run A)

| | |
|---|---|
| Boot drive | Maxone 500 GB USB HDD, **Seagate ST9500325AS**, kernel transport `usb`; root `sda2`, ext4 label `psxitarch`. The internal SATA disk is not mounted |
| Kernel | `7.1.7-Strawberry-General-FullLTO+`, loaded by the PS4 Linux launch path; cmdline as in the baseline |
| Graphics reservation | **1,024 MiB** (`mem_info_vram_total` = 1073741824), set at the launch stage. It is checked by preflight before every shutdown and captured after every boot |
| Desktop | KDE Plasma 6.5.5 (`plasma-workspace 6.5.5-1`, `kwin 6.5.5-1`, `plasma-desktop 6.5.5-1`), `sddm 0.21.0-6`, `xorg-server 21.1.21-1`, `xorg-xwayland 24.1.9-1`, `mesa-ps4 25.3.3.214058.ad3759f342e.d9a8cd9-1`, `xf86-video-amdgpu-ps4 25.0.0-1`, `linux-firmware 20260110-1`. Versions come from `pacman -Q`/`-Qi` package metadata, captured on every boot (`kde_packages`) |
| Startup | `graphical.target`; SDDM autologin `User=abc`, `Session=plasma` (Wayland). Its config digests must match the baseline (preflight) |
| Network | Wired Ethernet `eth0`, NetworkManager "Wired connection 1", **DHCP** (`ipv4.method auto`); address 192.168.1.211 at inventory |
| Engine | llama.cpp `9c003a97ab34a69cc49243f9b02014038205ffae` (`version: 1.1.0-dev (build 1, commit 9c003a9)`), the pinned Phase 2 / v1.1.0 build, unchanged |
| Model | Qwen2.5-1.5B-Instruct Q4_K_M, SHA-256 `6a1a2eb6d15622bf3c96857206351ba97e1af16c30d7a74ee38970e434e9407e`. It is re-hashed on the console in every attempt's capture |
| Server arguments | `-m <model> -t 8 -c 4096 -np 1 --host 127.0.0.1 --port 18080`. These are the Phase 2 arguments: eight threads, one slot, the other options at the build's defaults |

## 3. Changes made after the inventory capture (disclosed)

All of these were made on 2026-12-06 between 02:27 and 02:29 UTC, after the baseline capture (01:57 UTC). The full log is in `staging-log.txt`.

1. **Created** `~/.ps4-phase3/` (a hidden directory, which baloo skips) and `~/.ps4-phase3/ready/`.
2. **Installed and enabled** two system units, both `WantedBy=multi-user.target`. `graphical.target` pulls in `multi-user.target`, so the same units start in Run A and Run B:
   - `/etc/systemd/system/ps4-llm.service`, SHA-256 `8ee5449dde5351e498448e2c5f8cc841fa3a64e5696ae32fa60324f8dea5f03c`. `Type=simple`, `User=abc`, `Restart=no`, logs to the journal, no network dependency;
   - `/etc/systemd/system/ps4-ready.service`, SHA-256 `5c7b39654eddcd4c2dca37b6f09965f881787916fc2cc1a45b4148ecef3a1824`. `Type=simple` runs `python3 -I ~/.ps4-phase3/ps4_ready_probe.py` (SHA-256 `41a4207d3e0f626eb89e30ba9b2e1a6b46a3743ce83fbdba2e12a0a0f67b4f53`).
   - Neither unit is `Type=oneshot`, and neither has `Before=`, so neither delays `multi-user.target`, `graphical.target` or SDDM.
   - **What this adds to every boot:** a 1.1 GB model read from the USB HDD, which competes with KDE startup for disk I/O. That contention is part of what Run A measures.
3. **Closed** the drkonqi crash dialog (pids 1809, 1813), which the capture's own version probes had caused (see the baseline). Its two coredumps from 02:57 CET remain in `coredumpctl`. `drkonqi-coredump-pickup.service` is disabled for the user, so nothing re-raises them at login. Every attempt captures `coredumps_this_boot`.
4. **Smoke test, in the inventory boot:** both units were started once with `systemctl start`, and the server was then stopped. That boot is not an attempt.

**Not changed:** KDE configuration (all eight baseline digests still match), autologin, the default target, the graphics reservation, the kernel or cmdline, the llama.cpp build, and the model.

### Rollback (restores the inventory state; run it after Run B, or at any time to abandon)

```bash
sudo systemctl disable --now ps4-ready.service ps4-llm.service
sudo rm /etc/systemd/system/ps4-llm.service /etc/systemd/system/ps4-ready.service
sudo systemctl daemon-reload
rm -rf ~/.ps4-phase3
systemctl is-enabled ps4-llm ps4-ready   # expect: not-found
```

## 4. Requests (frozen)

Both requests come from `workloads/inventory-extraction-v1` (frozen at `1dc029c`), and both are **smoke messages**, never test cases. They use the identical prefix: the system prompt plus three worked examples, at `temperature 0`, `seed 0`, `max_tokens 128`, streamed, with `cache_prompt true`.

| role | case | message | expected (scored with `scripts/phase2_scoring.py`, unchanged) |
|---|---|---|---|
| warm-up | `s01` | Order 7 rolls of twine. | `{"item": "twine", "quantity": 7, "action": "order"}`. The reply is recorded and scored for information; the warm-up only has to complete |
| client | `s05` | Return 3 of the lamps. Sorry, 4. | `{"item": "lamps", "quantity": 4, "action": "return"}`. **Whole-record exact match** is required |

**Why these two:**
- `s05` tests a self-correction, so a correct answer is not trivial.
- **Prior knowledge, disclosed:** Qwen2.5-1.5B answered both correctly in the Phase 2 smoke test (2026-11-28) and in this protocol's smoke test.

**Rules:**
- **Wrong first answer:** it is kept as `client_first_response` and `client_first_failed`.
- **Retry:** exactly one, recorded in its own row (`client_retry_response`).
- **Success:** an attempt is **successful** only if every stage completed and the **first** client answer was exactly correct. A correct retry is reported, but it does not make the attempt successful.

## 5. Clock and time zero

- **One clock:** every interval is measured on the desktop, with `time.perf_counter_ns()` (Windows QPC, monotonic).
- **Console clocks:** the console's wall clock is never used for intervals, because it corrects itself after boot. Its `CLOCK_BOOTTIME` and `CLOCK_MONOTONIC` are recorded only as supporting evidence.
- **T0, the launch handoff:** the operator presses Enter in the recorder window at the moment of the final manual launch action, after which nobody touches the console or the desktop until the recorder prints `DONE`.
- **Optional power mark:** an earlier Enter marks the PS4 power-button press. The interval from power to handoff is the **manual console stage**. It is reported separately and never added to Linux startup.

## 6. Stages, polling and boundaries (all from T0)

| row (`timeline.jsonl`) | definition | polling |
|---|---|---|
| `tcp22_first_accept` | the first TCP connect to console :22 that succeeds | every 250 ms, 500 ms connect timeout |
| `ssh_first_auth` | the first successful key-based SSH login, stamped when `ssh -o LogLevel=VERBOSE` prints `Authenticated to` | starts after :22 accepts; then every 500 ms after a failed attempt, `ConnectTimeout=3` |
| `tunnel_listening` | a persistent SSH shell is opened, then an `ssh -L 28080:127.0.0.1:18080` tunnel. The stamp is the moment the local forward accepts. Shell and tunnel setup delays are recorded (`persistent_shell_setup_ms`, `tunnel_setup_ms`) | — |
| `health_first_http_response` | the first `/health` with any HTTP status (503 "Loading model" while loading) | every 100 ms, over the tunnel, a new connection each time |
| `health_first_ok` | the first `/health` with 200 and `{"status":"ok"}` | the same |
| `warmup_complete` | the `[DONE]` of warm-up `s01`, sent immediately after `health_first_ok` | — |
| `client_first_response` | the `[DONE]` of client `s05`, sent immediately after the warm-up | — |
| `first_correct_client_response` | the receipt of the first exactly correct client answer | — |
| `memory_point` | **MemAvailable** (plus MemTotal, MemFree, Buffers, Cached, Shmem, AnonPages), read at the first check where console `CLOCK_BOOTTIME` ≥ **300 s**. It is taken after the client stage, with the server loaded and idle. If that boottime has already passed, it is read immediately and flagged `boottime_already_past_at_first_check` | console uptime checked at most every 5 s |

**Resolution:**
- Each first-success stamp can lag the true event by up to one poll interval plus one attempt's duration.
- `health_first_ok` as seen from the desktop cannot precede `tunnel_listening`.

**Supporting, console-side evidence**, not the published intervals:
- the readiness probe's `CLOCK_BOOTTIME` stamps (`probe_start`, `first_http`, `first_ok`, and MemAvailable at `first_ok`);
- `systemctl show` `ActiveEnterTimestampMonotonic` for journald, NetworkManager, network-online, sshd, ps4-llm, ps4-ready, multi-user, sddm and graphical;
- `systemd-analyze`;
- the service journal in `short-monotonic` form.

**Derived, labelled as such:**
- `derived_kernel_clock_zero_from_t0` = (desktop stamp when the first SSH login's command returned) − (console `/proc/uptime` it printed). Its error is bounded by that login's round trip.
- It splits the time after T0 into a **launch-stage gap** (T0 → kernel clock zero) and **Linux startup** (kernel clock zero → each stage).
- `derived_probe_first_ok_from_t0` places the console probe's readiness on the T0 axis.

**Smoke-test observation:** the console probe started 17 s after systemd launched it, because Python's startup waited on the same disk that was reading the model. Probe stamps are therefore an upper bound on readiness on the console side. The desktop `/health` series is the primary measurement.

**Stage limit:** 900 s from T0 for each stage. A stage that misses it is a failure (`failed`, `failed_stage`), and the recorder still captures whatever it can. An exception is also recorded as a failure. **Nothing is retried silently.**

## 7. Captured after every attempt (`console-capture.json`)

- **System:** identity (hostname, boot id, kernel, cmdline, root device, drive model and transport); the graphics reservation (VRAM, visible VRAM and GTT totals, and usage); the startup mode (default target, unit enablement, sessions, session type/service/desktop);
- **Timing evidence:** unit timestamps (monotonic µs), `systemd-analyze` with the top 25 of `blame`, the service journal, the readiness-probe record;
- **Server and memory:** the server process with its exact command line, `free -m` and meminfo, the top 25 processes by RSS;
- **Display servers:** with PID and PPID, the parent of Xorg, and the X11 socket directory;
- **KDE and graphics packages:** `pacman -Q`, plus `-Qi` build/install dates;
- **Health checks:** a CPU busy check (Phase 2 rule: > 5% in `top -b -d 2 -n 3`), failed system and user units, coredumps this boot and any drkonqi;
- **Sessions and integrity:** other sessions, the config SHA-256 (the 8 baseline files and the 3 Phase 3 files), the model SHA-256, the server version;
- **Wall-clock offset:** recorded for information only.

**Xorg attribution:** the separate root `Xorg` is reported as **unverified**, except for what the direct evidence below shows.
- **Directly observed (2026-12-06, inventory boot):**
  - `Xorg` pid 424 has parent `sddm` (pid 421) and runs with `-auth /run/sddm/xauth_*` on `vt2`;
  - SDDM's config has `DisplayServer=x11`;
  - `sudo ss -xlp` shows Xorg 424 owning `/tmp/.X11-unix/X0`;
  - Xwayland, kwin_wayland and the wrapper own `X1`.
- **What this settles:**
  - SDDM started this Xorg;
  - the baseline's llvmpipe `glxinfo` on `:0` queried it, not the Plasma session.
- **Still unverified:** why it stays resident after the Wayland autologin, and what it costs at the memory point.

## 8. Procedure

**Exclusive access:**
- Nobody else uses the console or the desktop's SSH key while an attempt runs.
- Before every shutdown, preflight records sessions, drkonqi and config digests. Each capture records `other_sessions` and the busy check.

**Cold boot:**
- Linux is powered off with `systemctl poweroff`, from the recorder's `shutdown` subcommand, which runs preflight first and refuses to shut down on any failed check.
- The console must be fully off, not in rest mode, for at least 60 s before the power button is pressed.

**Attempts:** three fully instrumented attempts, `--run A --attempt 1..3`.
- Every attempt is reported, including failures.
- An attempt directory is never overwritten: the recorder refuses to reuse one.

**Optional rehearsal R0, recommended:** one boot recorded as `--run A-rehearsal --attempt 0` with the same procedure, **before** attempt 1.
- **What it checks:** the automated path on a real boot, and it absorbs first-enabled-boot effects of the new units.
- **How its data is handled:** retained and disclosed, but not part of Run A's statistics. It is designated a rehearsal **now**, before any timed data exists.
- **If the operator declines R0:** attempt 1 is the first timed boot, and this note is moot.

## 9. Summary rules (fixed now)

`bench/phase3/summarize_run.py --raw private/phase3-run-a/raw --run A`:
- reports every attempt with every stage time from T0, polls, tunnel/shell setup delay, client answers, MemAvailable at the memory point, VRAM total, the probe stamps and the derived columns;
- reports the success count;
- reports the median and range (min–max) over **successful attempts only**;
- with three attempts, does not report means or percentiles.

**Holding publication:** Run A is not published until Run B's paired measurements exist.

**Run B uses** this file's sections 2–9 unchanged, except for one thing: graphical startup is disabled (default target `multi-user.target` and/or SDDM disabled, to be specified in Run B's own protocol). The drive, reservation, model, service, probes, requests and memory point stay the same.

## Deviations



1. **No rehearsal (R0).** The operator went straight to attempt 1 (2026-12-06, T0 02:51:16 UTC). Attempt 1 is the first timed boot.
2. **Console clock origin is not the kernel start (found in attempt 1, after the freeze).**
   - **What was found:** on this launch path, the console's CLOCK_MONOTONIC/BOOTTIME is already 21.49 s when the kernel prints its first message (`PS4 early setup` / `Linux version`).
   - **The first boot showed the same thing:** `systemd-analyze`'s 17.1 s "kernel" phase is therefore not a kernel duration.
   - **What the original definition still gives:** the recorder's `derived_kernel_clock_zero_from_t0` places the clock's zero, not the kernel's start, on the T0 axis.
   - **What this changes:** Linux startup is anchored on the **first kernel message**, placed on the T0 axis as `derived_kernel_clock_zero_from_t0 + first_kernel_message_monotonic`. The summary will carry this column; the recorder is unchanged.
   - **Unexplained:** in attempt 1, the clock's zero falls about 7.6 s *before* T0. The cause is unknown: it could be a clock started by the loader before the final launch action, a late Enter, or both. Intervals from T0 are reported as defined.
3. **Supplementary read-only capture after each attempt.**
   - **What it adds:** the first kernel messages, NetworkManager/DHCP, sshd/login and SDDM journal lines in `short-monotonic` form.
   - **How it is taken:** Claude takes it over SSH after `DONE`, before the next shutdown, and saves it as `supplementary-capture.txt` in the attempt directory.
   - **What is unchanged:** the recorder and the units.
4. **Preflight's clone check was a false failure (preflight only; measurement unaffected).**
   - **What went wrong:** the check reads the model of `/dev/sda`. In attempt 1's boot the kernel named the USB clone `sdb` and the internal disk `sda`; in attempt 2's boot the order was back to `sda` = USB. Device names are not stable on this console.
   - **Which disk the root was on:** in every attempt the root was `psxitarch`, an ext4 label that exists only on the clone, and the capture's `findmnt` shows it (attempt 1: `/dev/sdb2`).
   - **Weak point:** for attempt 1, the clone's drive model rests on that label and on elimination (the other disk is the internal ST2000LX001). It was not read directly.
   - **Fix:** deferred until after Run A, as recorder 1.0.1 for Run B, so the recorder stays frozen for all Run A attempts.
5. **KDE rewrote one baseline file on its own.**
   - **The change:** `~/.config/plasma-org.kde.plasma.desktop-appletsrc` changed from `9c77de1b…` to `97474ac2…`. Its mtime is 2026-12-06 02:35:17 UTC, during the shutdown of the inventory boot, two seconds after a preflight that passed. Plasma saves applet state at session end.
   - **Effect on Run A:** attempts 1 and 2 booted with `97474ac2…`.
   - **What changed inside the file:** unknown, because no copy of the baseline file was kept.
   - **Expected hashes:** `expected-console-sha256.json` now expects `97474ac2…` for this file. The original is kept as `expected-console-sha256.v1-baseline.json`. All other digests are unchanged.
6. **Attempt 2's shutdown.** The shutdown was done with the console's power button (a clean logind poweroff), not the recorder. The console was off for about 30 s before power-on, short of the 60 s rule.
7. **T0 varies with the operator, and Linux startup does not.**
   - **The anchor:** the first kernel message falls at T0 + 13.9 s in attempt 1 and at T0 + 25.5 s in attempt 2. The clock offset comes from the SSH login and agrees within 10 ms with sshd's own `Accepted publickey` stamp.
   - **After the anchor:** every later stage falls within 0.8 s between the two attempts.
   - **What it means:** the difference between attempts is almost all T0 → kernel (the operator's Enter timing and the payload/loader stage), not Linux startup.
   - **Operator's account (2026-12-06, after attempt 2):** the power mark is pressed as close as possible to booting the PS4. The T0 Enter is pressed right after sending the payload command, as close to it as possible, and this was the same in attempts 1 and 2. So the 11.6 s difference in T0 → first kernel message is attributed to the payload/loader stage, not to when Enter was pressed. That attribution rests on the operator's account and is not instrumented. Claude's reminder before attempt 2 did not change the practice.
   - **Reporting:** both axes will be reported.
8. **Off time under 60 s in attempts 2 and 3.**
   - **Measured off time:** about 30 s (attempt 2) and about 33 s (attempt 3), from the previous boot's last journal entry to the power mark. Attempt 1's was about 206 s.
   - **Effect:** none visible. Each boot has a new boot id, and the model read took 17.1–17.4 s every time (cold page cache).
   - **Status:** a procedural deviation, disclosed; no attempt is excluded.
9. **Summary columns added after the data was seen.**
   - **New columns:** `summarize_run.py` now has a kernel-anchored axis (`t0_to_first_kernel_message_s`, `<stage>_from_kernel_s` and `probe_first_ok_from_kernel_s`), read from each attempt's supplementary capture (deviations 2 and 3).
   - **Unchanged:** columns from T0 and the success rule.
   - **Drive check in attempt 3:** the clone was `sdb` again and was read directly (deviation 4).
