"""Compare Phase 3 Run A (KDE) with Run B (headless): endpoints fixed before Run B attempt 1.

    python bench/phase3/compare_runs.py --a private/phase3-run-a/raw --b private/phase3-run-b/raw \
        [--a-offtimes private/phase3-run-a/off-times-run-A.json]

Endpoints (frozen in private/phase3-run-b/PROTOCOL-RUN-B.md):
  primary    first_correct_client_response_s              desktop T0 (operator handoff Enter) -> first correct response
  secondary  first_correct_client_response_from_kernel_s  first kernel message -> first correct response
  memory     mem_available_mib_at_memory_point             MemAvailable at console CLOCK_BOOTTIME >= 300 s
Medians and ranges use successful attempts only; every attempt is listed. B - A is the difference of medians.
Overlap: whether the two ranges overlap, and of the 3 x 3 cross pairs, how many have B below A.
No significance test is made with three boots per configuration.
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
             ("memory", "mem_available_mib_at_memory_point", "MiB")]
SECONDARY_ROWS = ["manual_power_to_handoff_s", "t0_to_first_kernel_message_s", "tcp22_first_accept_s", "ssh_first_auth_s",
                  "health_first_ok_s", "warmup_complete_s", "tcp22_first_accept_from_kernel_s", "ssh_first_auth_from_kernel_s",
                  "probe_first_ok_from_kernel_s", "health_first_ok_from_kernel_s", "warmup_complete_from_kernel_s",
                  "warmup_request_s", "client_first_request_s", "probe_mem_available_mib_at_first_ok"]


def summarize(raw, run):
    out = subprocess.run([sys.executable, str(HERE / "summarize_run.py"), "--raw", raw, "--run", run],
                         capture_output=True, text=True, check=True).stdout
    return json.loads(out)


def stats(rows, key):
    v = [r[key] for r in rows if r["success"] and isinstance(r.get(key), (int, float))]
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
    ap.add_argument("--a-offtimes")
    x = ap.parse_args()
    A, B = summarize(x.a, "A"), summarize(x.b, "B")
    if x.a_offtimes:
        ot = json.loads(pathlib.Path(x.a_offtimes).read_text(encoding="utf-8"))["attempts"]
        for r in A["rows"]:
            r.setdefault("off_time_journal_to_power_mark_s", None)
            if r["off_time_journal_to_power_mark_s"] is None and str(r["attempt"]) in ot:
                r["off_time_journal_to_power_mark_s"] = ot[str(r["attempt"])]["off_time_journal_to_power_mark_s"]
    res = {"attempts": {"A": A["attempts"], "B": B["attempts"]}, "successful": {"A": A["successful"], "B": B["successful"]},
           "endpoints": {name: dict(key=k, unit=u, **compare(A["rows"], B["rows"], k)) for name, k, u in ENDPOINTS},
           "other": {k: compare(A["rows"], B["rows"], k) for k in SECONDARY_ROWS},
           "rows": {"A": A["rows"], "B": B["rows"]}}
    print(json.dumps(res, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
