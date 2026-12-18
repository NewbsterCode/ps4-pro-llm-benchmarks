# Run A: operator steps (exact)

Run every command from a **separate PowerShell window** on the desktop, in `C:\Projects\PS4_Pro`. The recorder needs your Enter key presses, so it cannot run inside the Claude session. Keep everything else off the console and off this SSH key until the recorder prints `DONE`.

Variables used below:

```powershell
$cfg = "private/phase3-run-a/console.json"
$exp = "private/phase3-run-a/expected-console-sha256.json"
$raw = "private/phase3-run-a/raw"
```

## Repeat for each attempt: R0 (optional rehearsal), then attempts 1, 2, 3

**1. Shut down cleanly.** The console must be running Linux.

```powershell
python bench/phase3/boot_recorder.py shutdown --config $cfg --expect-hashes $exp --out $raw
```

- **What it does:** runs preflight, which checks the clone, VRAM 1,024 MiB, `graphical.target`, SDDM, autologin, that the services are enabled, and that every config digest is unchanged. Only then does it run `sudo systemctl poweroff`.
- **If any line says FAIL:** stop and tell Claude.

**2. Wait** until the console is fully off: power light off, not rest mode. Then wait **60 s** more.

**3. Start the recorder** before touching the console. Use `--attempt 0` with `--run A-rehearsal` for R0; for timed attempts, use `--run A` with `--attempt 1`, then `2`, then `3`:

```powershell
python bench/phase3/boot_recorder.py record --config $cfg --run A --attempt 1 --out $raw
```

**4. Power mark:** press Enter in the recorder **as you press the PS4 power button**. If you miss it, type `s` and then Enter; the mark is labelled skipped.

**5. Do the manual console steps** exactly as usual, up to the Linux launch.

**6. T0:** press Enter in the recorder **at the moment you take the final launch action**, the last thing you do by hand. Write down which action that was the first time, and use the same one every attempt.

**7. Hands off:** don't touch the console, its controller or the desktop. Don't log in or type any SSH command. The recorder:
- waits for SSH;
- opens the tunnel;
- polls `/health`;
- sends the warm-up and the client request;
- scores the client request;
- waits for the console's 300 s memory point;
- captures state.

It prints `DONE` when finished. This is usually a few minutes after T0, and at least until console uptime reaches 300 s.

**8. Tell Claude:**
- the attempt number;
- anything unusual: a missed mark, a wrong launch action, a screen message, a hang;
- whether the first launch attempt on the console needed a retry. A retry is part of the manual stage; note it.

## After attempt 3

**Stop.** Leave KDE enabled, the reservation at 1,024 MiB, and both services enabled. Run B's protocol, which disables graphical startup, is a separate step.

## If something fails

- **An attempt that fails** (a stage limit, an exception, or a wrong first answer) is still an attempt. Don't rerun it under the same number; the next boot is the next attempt number.
- **If the console does not come up at all:** let the recorder run to its 900 s stage limit, so the failure is recorded. Or press Ctrl+C and tell Claude; that attempt is then recorded as interrupted.
