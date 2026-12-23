#!/usr/bin/env python3
"""Turn a run-cpu-bench.sh results directory into summary.csv / summary.json / summary.md.

Usage: python3 bench/summarize.py RESULTS_DIR

Reads llama-bench.json (llama-bench -o json), environment.json and temps.log.
Standard library only.
"""
import csv
import json
import pathlib
import sys


def main(d: pathlib.Path) -> None:
    rows = json.loads((d / "llama-bench.json").read_text(encoding="utf-8"))
    env = json.loads((d / "environment.json").read_text(encoding="utf-8")) if (d / "environment.json").exists() else {}
    out = []
    for r in rows:
        test = f"pp{r['n_prompt']}" if r["n_gen"] == 0 else f"tg{r['n_gen']}"
        out.append({
            "model": env.get("model", r.get("model_type")),
            "model_type": r.get("model_type"),
            "backend": r.get("backends", r.get("backend")),
            "threads": r["n_threads"],
            "test": test,
            "kind": "prompt_processing" if r["n_gen"] == 0 else "generation",
            "n_prompt": r["n_prompt"],
            "n_gen": r["n_gen"],
            "repetitions": len(r.get("samples_ts", [])) or env.get("repetitions"),
            "tokens_per_s_mean": round(r["avg_ts"], 2),
            "tokens_per_s_stddev": round(r["stddev_ts"], 2),
            "samples_ts": [round(x, 3) for x in r.get("samples_ts", [])],
            "build_commit": r.get("build_commit"),
        })
    out.sort(key=lambda x: (x["kind"] != "prompt_processing", x["threads"]))

    temps = []
    if (d / "temps.log").exists():
        for line in (d / "temps.log").read_text(encoding="utf-8").split("\n"):
            parts = line.split()
            if len(parts) == 3 and parts[1] != "NA":
                temps.append((float(parts[1]) / 1000, int(parts[2])))
    thermal = None
    if temps:
        thermal = {
            "samples": len(temps),
            "k10temp_c_min": min(t for t, _ in temps), "k10temp_c_max": max(t for t, _ in temps),
            "cpu_mhz_mean_of_cores_min": min(m for _, m in temps),
            "cpu_mhz_mean_of_cores_max": max(m for _, m in temps),
        }

    # Other processes' CPU during the benchmark (top -b -d 2), excluding the benchmark and samplers.
    others = None
    if (d / "top.log").exists():
        peak, snaps, snap_busy = {}, 0, 0
        cur = []
        def flush():
            nonlocal snap_busy
            if any(c > 5 for _, c in cur):
                snap_busy += 1
        for line in (d / "top.log").read_text(errors="replace").splitlines():
            f = line.split()
            if f and f[0] == "PID":
                if snaps:
                    flush()
                snaps += 1
                cur = []
                continue
            if len(f) >= 12 and f[0].isdigit() and f[11] not in ("llama-bench", "top", "sleep", "awk", "cat", "date", "cut"):
                try:
                    cpu = float(f[8])
                except ValueError:
                    continue
                cur.append((f[11], cpu))
                peak[f[11]] = max(peak.get(f[11], 0.0), cpu)
        if snaps:
            flush()
        others = {
            "snapshots": snaps,
            "snapshots_with_other_process_over_5pct": snap_busy,
            "peak_cpu_pct_by_command": {k: v for k, v in sorted(peak.items(), key=lambda kv: -kv[1]) if v >= 1.0},
        }

    with open(d / "summary.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=[k for k in out[0] if k != "samples_ts"])
        w.writeheader()
        for r in out:
            w.writerow({k: v for k, v in r.items() if k != "samples_ts"})
    (d / "summary.json").write_text(json.dumps({"environment": env, "results": out, "thermal": thermal, "other_processes": others}, indent=2), encoding="utf-8")

    md = ["| threads | test | tokens/s (mean ± sd) | reps |", "|---:|---|---:|---:|"]
    for r in out:
        md.append(f"| {r['threads']} | {r['test']} | {r['tokens_per_s_mean']:.2f} ± {r['tokens_per_s_stddev']:.2f} | {r['repetitions']} |")
    if thermal:
        md.append("")
        md.append(f"k10temp {thermal['k10temp_c_min']:.1f}–{thermal['k10temp_c_max']:.1f} °C, "
                  f"mean core clock {thermal['cpu_mhz_mean_of_cores_min']}–{thermal['cpu_mhz_mean_of_cores_max']} MHz "
                  f"({thermal['samples']} samples).")
    if others:
        md.append("")
        md.append(f"Other processes: {others['snapshots_with_other_process_over_5pct']} of {others['snapshots']} two-second "
                  f"snapshots had a non-benchmark process above 5% CPU.")
    (d / "summary.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print("\n".join(md))


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(pathlib.Path(sys.argv[1]))
