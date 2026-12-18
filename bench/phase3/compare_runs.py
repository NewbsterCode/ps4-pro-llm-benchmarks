"""Compare two Phase 3 runs: A vs B (KDE vs headless) or B vs C (1,024 vs 256 MiB reservation).

    python bench/phase3/compare_runs.py --a private/phase3-run-a/raw --b private/phase3-run-b/raw \
        [--a-offtimes private/phase3-run-a/off-times-run-A.json]
    python bench/phase3/compare_runs.py --a private/phase3-run-b/raw --a-run B --a-vram-mib 1024 \
        --b private/phase3-run-c/raw --b-run C --b-vram-mib 256 --scheduled-b 3

--a/--b are the baseline and the changed configuration; B - A (changed minus baseline) is the difference of medians.

Endpoints:
  primary    first_correct_client_response_s              desktop T0 (operator handoff Enter) -> first correct response
  secondary  first_correct_client_response_from_kernel_s  first kernel message -> first correct response
  memory     mem_available_mib_at_memory_point             MemAvailable at console CLOCK_BOOTTIME >= 300 s
  mem_total  mem_total_mib                                 Linux MemTotal (added for Run C)
  vram       vram_total_mib                                active graphics reservation (added for Run C)
Valid attempts: the recorder's success (every stage completed, first answer exactly correct) and, when --x-vram-mib is
given, an active reservation equal to it (the recorder's reservation check where it exists, else sysfs VRAM).
Medians and ranges use valid attempts only; every attempt is listed. Overlap: whether the ranges overlap, and of the
cross pairs, how many have the changed run below the baseline. No significance test is made with three boots each.
"""
import argparse
import json
import pathlib
import statistics
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
ENDPOINTS = [("primary", "first_correct_client_response_s", "s"),
             ("secondary", "first_correct_client_response_from_kernel_s", "s"),
             ("memory", "mem_available_mib_at_memory_point", "MiB"),
             ("mem_total", "mem_total_mib", "MiB"),
             ("vram", "vram_total_mib", "MiB")]
SECONDARY_ROWS = ["manual_power_to_handoff_s", "t0_to_first_kernel_message_s", "tcp22_first_accept_s", "ssh_first_auth_s",
                  "health_first_ok_s", "warmup_complete_s", "tcp22_first_accept_from_kernel_s", "ssh_first_auth_from_kernel_s",
                  "probe_first_ok_from_kernel_s", "health_first_ok_from_kernel_s", "warmup_complete_from_kernel_s",
                  "warmup_request_s", "client_first_request_s", "probe_mem_available_mib_at_first_ok", "gtt_total_mib"]


def summarize(raw, run):
    out = subprocess.run([sys.executable, str(HERE / "summarize_run.py"), "--raw", raw, "--run", run],
                         capture_output=True, text=True, check=True).stdout
    return json.loads(out)


def mark_valid(rows, vram_mib):
    for r in rows:
        ok = bool(r["success"])
        if vram_mib is not None:
            if r.get("reservation_ok") is not None:
                ok = ok and r["reservation_ok"] and r.get("vram_mib_expected") == vram_mib
            else:
                ok = ok and r.get("vram_total_mib") == vram_mib
        r["valid"] = ok
    return rows


def stats(rows, key):
    v = [r[key] for r in rows if r["valid"] and isinstance(r.get(key), (int, float))]
    return None if not v else {"n": len(v), "median": round(statistics.median(v), 2), "min": min(v), "max": max(v), "values": v}


def compare(a, b, key):
    sa, sb = stats(a, key), stats(b, key)
    if not sa or not sb:
        return {"a": sa, "b": sb}
    pairs = [(x, y) for x in sa["values"] for y in sb["values"]]
    return {"a": sa, "b": sb, "b_minus_a_median": round(sb["median"] - sa["median"], 2),
            "ranges_overlap": not (sb["max"] < sa["min"] or sb["min"] > sa["max"]),
            "cross_pairs_b_below_a": sum(y < x for x, y in pairs), "cross_pairs": len(pairs)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--a", required=True)
    ap.add_argument("--b", required=True)
    ap.add_argument("--a-run", default="A")
    ap.add_argument("--b-run", default="B")
    ap.add_argument("--a-vram-mib", type=int)
    ap.add_argument("--b-vram-mib", type=int)
    ap.add_argument("--scheduled-b", type=int, help="attempts scheduled for the changed run (the success denominator)")
    ap.add_argument("--a-offtimes")
    x = ap.parse_args()
    A, B = summarize(x.a, x.a_run), summarize(x.b, x.b_run)
    mark_valid(A["rows"], x.a_vram_mib)
    mark_valid(B["rows"], x.b_vram_mib)
    if x.a_offtimes:
        ot = json.loads(pathlib.Path(x.a_offtimes).read_text(encoding="utf-8"))["attempts"]
        for r in A["rows"]:
            r.setdefault("off_time_journal_to_power_mark_s", None)
            if r["off_time_journal_to_power_mark_s"] is None and str(r["attempt"]) in ot:
                r["off_time_journal_to_power_mark_s"] = ot[str(r["attempt"])]["off_time_journal_to_power_mark_s"]
    lab = {"a": x.a_run, "b": x.b_run}
    res = {"labels": lab, "attempts": {x.a_run: A["attempts"], x.b_run: B["attempts"]},
           "successful_inference": {x.a_run: A["successful"], x.b_run: B["successful"]},
           "valid": {x.a_run: sum(r["valid"] for r in A["rows"]), x.b_run: sum(r["valid"] for r in B["rows"])},
           "scheduled": {x.b_run: x.scheduled_b},
           "endpoints": {name: dict(key=k, unit=u, **compare(A["rows"], B["rows"], k)) for name, k, u in ENDPOINTS},
           "other": {k: compare(A["rows"], B["rows"], k) for k in SECONDARY_ROWS},
           "rows": {x.a_run: A["rows"], x.b_run: B["rows"]}}
    print(json.dumps(res, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
