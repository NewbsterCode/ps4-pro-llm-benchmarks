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
import re
import statistics
from datetime import datetime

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
    t0_utc = by.get("t0_launch_handoff", {}).get("t_utc")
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
    # Run A: the separate supplementary capture; recorder 1.0.1 (Run B) carries the same lines in console-capture.json.
    sup = d / "supplementary-capture.txt"
    ktext = sup.read_text(encoding="utf-8") if sup.exists() else ""
    if cap.exists():
        ktext += "\n" + json.loads(cap.read_text(encoding="utf-8")).get("kernel_first_messages", "")
    if ktext.strip() and k0 is not None:
        m = re.search(r"^\[\s*([0-9.]+)\]\s+\S+\s+kernel: Linux version", ktext, re.M)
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
    # added before Run B (1.0.1 fields; absent in Run A rows unless noted)
    row["warmup_request_s"] = round(by["warmup_complete"]["request_to_complete_ms"] / 1000, 2)         if by.get("warmup_complete", {}).get("request_to_complete_ms") is not None else None
    row["client_first_request_s"] = round(by["client_first_response"]["request_to_complete_ms"] / 1000, 2)         if by.get("client_first_response", {}).get("request_to_complete_ms") is not None else None
    lo = by.get("power_light_off_mark")
    row["light_off_to_power_mark_s"] = None if not lo or lo.get("light_off_to_power_mark_ms") is None         else round(lo["light_off_to_power_mark_ms"] / 1000, 1)
    row["light_off_mark_skipped"] = None if not lo else lo.get("skipped")
    row["power_mark_skipped"] = pw.get("skipped")
    rep = by.get("operator_report", {})
    for k in ("exploit_attempts", "payload_sends", "missed_or_late_marks", "notes"):
        row[f"operator_{k}"] = rep.get(k)
    cd = by.get("capture_done", {})
    row["model_sha256_match"] = cd.get("model_sha256_match")
    row["root_disk_ok"] = cd.get("root_disk_ok")
    row["boot_mode_ok"] = cd.get("boot_mode_ok")
    # added before Run C (1.0.2 fields). MemTotal comes from the memory-point row, so it exists for Runs A and B too.
    row["mem_total_mib"] = round(mp["meminfo_kb"]["MemTotal"] / 1024, 1) if mp.get("meminfo_kb", {}).get("MemTotal") else None
    row["reservation_ok"] = cd.get("reservation_ok")
    row["vram_mib_expected"] = cd.get("vram_mib_expected")
    resv = by.get("identity_check", {}).get("reservation") or {}
    row["kernel_vram_mib"] = resv.get("kernel_vram_mib")
    row["gtt_total_mib"] = resv.get("gtt_total_mib")
    row["e820_block_at_4gib"] = resv.get("e820_block_at_4gib")
    if cap.exists():
        c = json.loads(cap.read_text(encoding="utf-8"))
        row["failed_units"] = [x for x in c.get("failed_units", "").splitlines() if x.strip()]
        row["coredumps_this_boot"] = "No coredumps found" not in c.get("coredumps_this_boot", "")
        row["drkonqi_running"] = "no-drkonqi" not in c.get("coredumps_this_boot", "")
        prev = c.get("previous_boot_end", "").split(" ")[0]
        if prev and t0_utc and row["manual_power_to_handoff_s"] is not None:
            # off time: previous boot's last journal entry (console wall clock, ~2 s offset) to the power mark (desktop)
            pend = datetime.fromisoformat(prev)
            pmark = datetime.fromisoformat(t0_utc.replace("Z", "+00:00")).timestamp() - row["manual_power_to_handoff_s"]
            row["previous_boot_last_journal_entry"] = prev
            row["off_time_journal_to_power_mark_s"] = round(pmark - pend.timestamp(), 1)
    return row


def successful_metrics(rows):
    """Collect each metric even when earlier attempts lack a capture."""
    ok = [r for r in rows if r["success"]]
    keys = dict.fromkeys(k for r in ok for k in r
                         if k.endswith(("_s", "_mib", "_mib_at_memory_point")))
    agg = {}
    # JSON booleans are flags, even though bool subclasses int.
    for k in keys:
        vals = [r[k] for r in ok if type(r.get(k)) in (int, float)]
        if vals:
            agg[k] = {"n": len(vals), "median": round(statistics.median(vals), 2), "min": min(vals), "max": max(vals)}
    return agg


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", required=True)
    ap.add_argument("--run", required=True)
    a = ap.parse_args()
    dirs = sorted(pathlib.Path(a.raw).glob(f"run-{a.run}-attempt-*"))
    rows = [attempt_row(d) for d in dirs if (d / "timeline.jsonl").exists()]
    successes = sum(1 for r in rows if r["success"])
    agg = successful_metrics(rows)
    out = {"run": a.run, "attempts": len(rows), "successful": successes, "rows": rows,
           "successful_median_range": agg}
    print(json.dumps(out, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
