#!/usr/bin/env python3
"""Recompute every headline number in results/headline.json from the published data.

Usage: python3 scripts/verify_results.py [VALIDATION_RUN_DIR ...]

Exits non-zero if any recomputed value differs from headline.json. Each optional
VALIDATION_RUN_DIR (a bench/run-cpu-bench.sh output) is also checked: its
summary.json must match its own raw llama-bench.json. Standard library only.
"""
import csv
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
HIST = ROOT / "results/historical/2026-11-26-baseline"
failures = []


def pct(xs, p):
    """Linear interpolation between closest ranks (the method the original harness used)."""
    xs = sorted(xs); k = (len(xs) - 1) * p / 100; lo = int(k); hi = min(lo + 1, len(xs) - 1)
    return xs[lo] + (xs[hi] - xs[lo]) * (k - lo)


def rows(name):
    return list(csv.DictReader(open(HIST / name, encoding="utf-8")))


def check(key, got, want, tol=0.0):
    ok = abs(got - want) <= tol if isinstance(want, (int, float)) and not isinstance(want, bool) else got == want
    print(f"{'ok  ' if ok else 'FAIL'} {key}: recomputed {got!r}, published {want!r}")
    if not ok:
        failures.append(key)


H = json.loads((ROOT / "results/headline.json").read_text(encoding="utf-8"))
claims = {c["id"]: c for c in H["claims"]}
v = lambda cid: claims[cid]["value"]

# 1. thread scaling: CSV must match the verbatim llama-bench table
md = (HIST / "llama-bench-thread-scaling.md").read_text(encoding="utf-8")
md_vals = {(int(t), k + n): float(m) for t, k, n, m in re.findall(r"\|\s*(\d+)\s*\|\s*(pp|tg)(\d+)\s*\|\s*([\d.]+) ±", md)}
ts = rows("thread-scaling.csv")
for r in ts:
    check(f"thread-scaling.csv {r['threads']}t {r['test']} == llama-bench table",
          float(r["tokens_per_s_mean"]), md_vals[(int(r["threads"]), r["test"])])
for kind, cid in [("generation", "tg64_tokens_per_s"), ("prompt_processing", "pp128_tokens_per_s")]:
    got = {r["threads"]: float(r["tokens_per_s_mean"]) for r in ts if r["kind"] == kind}
    check(cid, got, v(cid))

# 2. 30-minute soak
s = rows("soak-requests.csv")
wall = [float(r["wall_ms"]) for r in s]
last = s[-1]
dur = float(last["t_start_s"]) + float(last["wall_ms"]) / 1000
check("soak_requests", len(s), v("soak_requests"))
check("soak_request_failures", sum(1 - int(r["request_ok"]) for r in s), v("soak_request_failures"))
check("soak_parse_failures", sum(1 - int(r["parse_ok"]) for r in s), v("soak_parse_failures"))
check("soak_duration_s", round(dur, 1), v("soak_duration_s"))
check("soak_requests_per_min", round(len(s) / (dur / 60), 2), v("soak_requests_per_min"))
check("soak_median_ms", round(pct(wall, 50), 1), v("soak_median_ms"))
check("soak_p95_ms", round(pct(wall, 95), 1), v("soak_p95_ms"))
check("soak_max_ms", max(wall), v("soak_max_ms"))
check("soak_cold_requests", sum(int(r["cache_n"]) == 0 for r in s), v("soak_cold_requests"))
warm = [float(r["wall_ms"]) for r in s if int(r["cache_n"]) > 0]
check("soak_warm_max_ms", max(warm), v("soak_warm_max_ms"))
check("soak_warm_over_5s", sum(x > 5000 for x in warm), v("soak_warm_over_5s"))
check("soak_gen_tps_median", round(pct([float(r["gen_tps"]) for r in s], 50), 2), v("soak_gen_tps_median"))
check("soak_label_accuracy", round(sum(int(r["label_correct"]) for r in s) / len(s), 3), v("soak_label_accuracy"))
st = rows("soak-temps.csv")
check("soak_k10temp_c_range", [min(float(r["k10temp_c"]) for r in st), max(float(r["k10temp_c"]) for r in st)], v("soak_k10temp_c_range"))
check("soak_cpu_mhz_range", [min(int(r["cpu_mhz_mean_of_cores"]) for r in st), max(int(r["cpu_mhz_mean_of_cores"]) for r in st)], v("soak_cpu_mhz_range"))
check("soak_temp_samples", len(st), v("soak_temp_samples"))

# 3. output-format latency (Round 3)
fl = rows("format-latency-requests.csv")
for arm in "AC":
    e = [float(r["e2e_ms"]) for r in fl if r["arm"] == arm and r["phase"] == "measure" and r["set"] == "primary"]
    check(f"format_{arm}_n", len(e), v(f"format_{arm}_n"))
    check(f"format_{arm}_warm_median_ms", round(pct(e, 50), 1), v(f"format_{arm}_warm_median_ms"))
    check(f"format_{arm}_warm_p95_ms", round(pct(e, 95), 1), v(f"format_{arm}_warm_p95_ms"))
    check(f"format_{arm}_within_2500ms", sum(x <= 2500 for x in e), v(f"format_{arm}_within_2500ms"))
    check(f"format_{arm}_cache_misses", sum(int(r["cache_n"]) == 0 for r in fl if r["arm"] == arm and r["phase"] == "measure"), 0)
    cold = [float(r["e2e_ms"]) for r in fl if r["arm"] == arm and r["phase"] == "cold"]
    check(f"format_{arm}_cold_ms", cold[0], v(f"format_{arm}_cold_ms"))

# 4. offline pipeline replay (Round 3)
pr = rows("pipeline-replay.csv")
for arm in "AC":
    prim = [r for r in pr if r["arm"] == arm and r["set"] == "primary"]
    reached = [r for r in prim if r["classifier_consulted"] == "1"]
    usable = [r for r in reached if not r["fallback_reason"]]
    check(f"replay_{arm}_primary", len(prim), v("replay_primary_per_format"))
    check(f"replay_{arm}_reached_classifier", len(reached), v("replay_reached_classifier"))
    check(f"replay_{arm}_usable", len(usable), v(f"replay_{arm}_usable"))
    allr = [r for r in pr if r["arm"] == arm]
    check(f"replay_{arm}_handoff_craft_inventory",
          sum(int(r["permits_item_handoff"]) + int(r["permits_crafting"]) + int(r["inventory_changed"]) for r in allr), 0)

# 5. optional validation runs
for d in map(pathlib.Path, sys.argv[1:]):
    raw = json.loads((d / "llama-bench.json").read_text(encoding="utf-8"))
    summ = json.loads((d / "summary.json").read_text(encoding="utf-8"))["results"]
    for r in raw:
        t = f"pp{r['n_prompt']}" if r["n_gen"] == 0 else f"tg{r['n_gen']}"
        m = [x for x in summ if x["threads"] == r["n_threads"] and x["test"] == t][0]
        check(f"{d.name} {r['n_threads']}t {t} summary == raw", m["tokens_per_s_mean"], round(r["avg_ts"], 2))

print(f"\n{'ALL CHECKS PASSED' if not failures else f'{len(failures)} FAILED: ' + ', '.join(failures)}")
sys.exit(1 if failures else 0)
