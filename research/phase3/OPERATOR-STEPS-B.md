# Run B: operator steps (exact)

Use a separate PowerShell window in `C:\Projects\PS4_Pro`. The console must be running Linux, which is true now. Nobody else may use the console or the SSH key until `DONE`.

## For each attempt N = 1, 2, 3

**1. Shut down cleanly:**

```powershell
python bench/phase3/boot_recorder.py shutdown --mode headless --config private/phase3-run-b/console.json --expect-hashes private/phase3-run-b/expected-console-sha256.json --out private/phase3-run-b/raw
```

- `WARN` lines are expected; they cover KDE-owned files and do not block.
- If any line says `FAIL`, stop and send it to Claude. Do not use the power button.

**2. Start the recorder immediately,** while the console is still powering down:

```powershell
python bench/phase3/boot_recorder.py record --mode headless --config private/phase3-run-b/console.json --run B --attempt N --out private/phase3-run-b/raw
```

**3. [0/2] Light off:** press Enter when you see the PS4 power light **fully off**.
- A 60 s countdown starts. Do not press the power button.
- When it beeps and prints `60 s have elapsed`, continue. If you missed the moment the light went off, type `s` and then Enter; the miss is recorded.

**4. [1/2] Power mark:** press Enter as you press the PS4 power button, as close to it as you can, the same as in Run A.

**5. Do the manual console steps** as usual: exploit, then send the payload.

**6. [2/2] T0:** press Enter right after sending the payload command, as close to it as possible, the same as in Run A.

**7. Hands off until `DONE`.**
- The console shows no desktop in this run. A text console or a blank screen is expected.
- It takes about 5 minutes, because the recorder waits for 300 s of console uptime.

**8. Answer the four questions** after `DONE`:
- exploit attempts, counting the one that worked;
- payload sends;
- missed or late marks;
- anything else.

Then paste the window to Claude.

## After attempt 3

**Stop.** Leave the console headless until the A/B results are reviewed. The rollback is in `PROTOCOL-RUN-B.md` section 1.
