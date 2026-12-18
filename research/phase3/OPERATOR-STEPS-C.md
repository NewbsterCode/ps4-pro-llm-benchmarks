# Run C: operator steps (exact)

## Before attempt C1, once

**Put the payload in place.** Get `linux-256mb.elf` from the same source as your other payloads and put it at `D:\ISO\linux-256mb.elf`. Its SHA-256 must be `bef32f64b560e7541f094dd89c8d012256368ec6d89c880df2547ef2a306a4f6` (it is in your `SHA256SUMS`). Tell Claude, and Claude will check the hash before C1.

## For each attempt N = 1, 2, 3

Use a PowerShell window in `C:\Projects\PS4_Pro`.

**1. Shutdown** (Linux is running):

```powershell
python bench/phase3/boot_recorder.py shutdown --mode headless --config private/phase3-run-c/console.json --expect-hashes private/phase3-run-c/expected-console-sha256.json --out private/phase3-run-c/raw
```

- `WARN` lines are expected, as in Run B.
- The reservation line reads `now 1024 MiB` before C1 and `now 256 MiB` before C2 and C3.
- If any line says `FAIL`, stop and send it to Claude.
- If Linux is **not** running (a launch failed), skip this step: power the PS4 fully off from its own menu, then go to step 2.

**2. Start the recorder immediately:**

```powershell
python bench/phase3/boot_recorder.py record --mode headless --vram-mib 256 --config private/phase3-run-c/console.json --run C --attempt N --out private/phase3-run-c/raw
```

**3. [0/2] Light off:** press Enter when the power light is **fully off**. Then wait for the beep at 60 s. Don't press the power button before it.

**4. [1/2] Power mark:** press Enter as you press the PS4 power button. If the console needs a second press, note it in the report at the end.

**5. Exploit, then send the 256 MiB payload.** Double-click:

```
C:\Projects\PS4_Pro\private\phase3-run-c\send-payload-256mb.cmd
```

**Not** `D:\ISO\send-payload.cmd`, which sends 1,024 MiB.

**6. [2/2] T0:** press Enter in the recorder right after the script prints `Payload sent.`

**7. Hands off until `DONE`** (about 5 minutes). Then answer the four questions and paste the window to Claude.

## After C3: rollback to 1,024 MiB

This is a separate boot and not an attempt.

1. Run the `shutdown` command from step 1.
2. Wait 60 s fully off.
3. Power on, run the exploit, then send the **known-good** payload with `D:\ISO\send-payload.cmd`.
4. When Linux is up, run:

   ```powershell
   python bench/phase3/boot_recorder.py smoke --mode headless --vram-mib 1024 --config private/phase3-run-c/console.json --run ROLLBACK --attempt 1 --out private/phase3-run-c/rollback
   ```

5. Paste the output. `reservation_ok` true at 1,024 MiB confirms the rollback.
