"""Summarize Phase 3 boot attempts written by boot_recorder.py (standard library only).

Every attempt directory under --raw that matches run-<RUN>-attempt-NN is listed, success or not.
Medians and ranges are over successful attempts only. An attempt is successful when every stage
completed and the FIRST client request was exactly correct; a correct retry is reported in its own
column but does not make the attempt successful.

    python bench/phase3/summarize_run.py --raw private/phase3-run-a/raw --run A
"""

import argparse
import json
import pathlib
import statistics

STAGES = ["tcp22_first_accept", "ssh_first_auth", "tunnel_listening", "health_first_http_response", "health_first_ok",
          "warmup_complete", "client_first_response", "first_correct_client_response", "memory_point"]


def load(p):
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()]


def attempt_row(d):
    tl = load(d / "timeline.jsonl")
    by = {}
    for r in tl:
        by.setdefault(r["stage"], r)
    end = by.get("recorder_end", {})
    row = {"attempt": tl[0]["attempt"], "dir": d.name, "success": bool(end.get("success")),
           "failed_stage": end.get("failed_stage")}
    for s in STAGES:
        row[f"{s}_s"] = None if s not in by or by[s]["t_from_t0_ms"] is None else round(by[s]["t_from_t0_ms"] / 1000, 2)
    pw = by.get("power_on_mark", {})
    row["manual_power_to_handoff_s"] = None if pw.get("skipped", True) else round(pw["manual_power_to_handoff_ms"] / 1000, 2)
    ssh = by.get("ssh_first_auth", {})
    k0 = ssh.get("derived_kernel_clock_zero_from_t0_ms")
    row["derived_kernel_clock_zero_s"] = None if k0 is None else round(k0 / 1000, 2)
    row["ssh_polls"] = ssh.get("polls")
    row["health_polls"] = by.get("health_first_ok", {}).get("polls")
    tun = by.get("tunnel_listening", {})
    row["tunnel_setup_ms"] = tun.get("tunnel_setup_ms")
    row["persistent_shell_setup_ms"] = tun.get("persistent_shell_setup_ms")
    cf = by.get("client_first_response", {})
    row["client_first_exact"] = cf.get("exact")
    row["client_first_content"] = cf.get("content")
    rt = by.get("client_retry_response")
    row["client_retry_exact"] = None if rt is None else rt.get("exact")
    mp = by.get("memory_point", {})
    row["mem_available_mib_at_memory_point"] = (round(mp["meminfo_kb"]["MemAvailable"] / 1024, 1)
                                                if mp.get("meminfo_kb") else None)
    row["memory_point_boottime_s"] = mp.get("console_boottime_s")
    cap = d / "console-capture.json"
    if cap.exists():
        c = json.loads(cap.read_text(encoding="utf-8"))
        try:
            rp = json.loads(c.get("ready_probe_record", ""))
            row["probe_first_ok_boottime_s"] = rp.get("first_ok_boottime_s")
            row["probe_start_boottime_s"] = rp.get("probe_start_boottime_s")
            row["probe_mem_available_mib_at_first_ok"] = (round(rp["mem_available_kb_at_first_ok"] / 1024, 1)
                                                          if rp.get("mem_available_kb_at_first_ok") else None)
        except (ValueError, TypeError):
            pass
        if k0 is not None and row.get("probe_first_ok_boottime_s") is not None:
            # derived: console-side readiness placed on the desktop T0 axis via the kernel-clock-zero estimate
            row["derived_probe_first_ok_from_t0_s"] = round(k0 / 1000 + row["probe_first_ok_boottime_s"], 2)
    # Deviation 2 (added after attempt 1): anchor Linux startup on the first kernel message, read from the
    # supplementary capture, because the console's monotonic clock is not zero at kernel start.
    sup = d / "supplementary-capture.txt"
    if sup.exists() and k0 is not None:
        import re
        m = re.search(r"^\[\s*([0-9.]+)\]\s+\S+\s+kernel: Linux version", sup.read_text(encoding="utf-8"), re.M)
        if m:
            kmono = float(m.group(1))
            kt0 = k0 / 1000 + kmono
            row["first_kernel_message_monotonic_s"] = kmono
            row["t0_to_first_kernel_message_s"] = round(kt0, 2)
            for s in STAGES:
                v = row.get(f"{s}_s")
                row[f"{s}_from_kernel_s"] = None if v is None or s == "memory_point" else round(v - kt0, 2)
            if row.get("probe_first_ok_boottime_s") is not None:
                row["probe_first_ok_from_kernel_s"] = round(row["probe_first_ok_boottime_s"] - kmono, 2)
    if cap.exists():
        row["vram_total_mib"] = int(c["graphics_reservation"].split()[0]) // (1 << 20) if c.get("graphics_reservation") else None
    return row


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", required=True)
    ap.add_argument("--run", required=True)
    a = ap.parse_args()
    dirs = sorted(pathlib.Path(a.raw).glob(f"run-{a.run}-attempt-*"))
    rows = [attempt_row(d) for d in dirs if (d / "timeline.jsonl").exists()]
    ok = [r for r in rows if r["success"]]
    keys = [k for k in rows[0] if k.endswith("_s") or k.endswith("_mib") or k.endswith("_mib_at_memory_point")] if rows else []
    agg = {}
    for k in keys:
        vals = [r[k] for r in ok if isinstance(r.get(k), (int, float))]
        if vals:
            agg[k] = {"n": len(vals), "median": round(statistics.median(vals), 2), "min": min(vals), "max": max(vals)}
    out = {"run": a.run, "attempts": len(rows), "successful": len(ok), "rows": rows,
           "successful_median_range": agg}
    print(json.dumps(out, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
