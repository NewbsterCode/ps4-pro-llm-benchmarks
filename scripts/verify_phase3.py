"""Verify Phase 3 using only published attempts. Run from the repository root."""
import json
import sys
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "bench/phase3"))
from summarize_run import successful_metrics  # noqa: E402

DATA = ROOT / "results/phase3"
TIMES = ("ssh_first_auth_s", "health_first_ok_s", "warmup_complete_s",
         "first_correct_client_response_s")


def check(value, message):
    if not value:
        raise ValueError(message)


def one(value):
    return str(Decimal(str(value)).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))


def cell(stat):
    return "{} ({}–{})".format(*(one(stat[k]) for k in ("median", "min", "max")))


def verify(run, reservation):
    data = json.loads((DATA / f"run-{run.lower()}/summary-run-{run}.json").read_bytes())
    rows = data["rows"]
    ok = [r for r in rows if r["success"]]
    failures = [(r["attempt"], r["failed_stage"]) for r in rows if not r["success"]]
    check(failures == ([(1, "tcp22_first_accept")] if run == "B" else []), run + " failures")
    check(data["run"] == run and data["attempts"] == len(rows)
          and data["successful"] == len(ok) == 3, run + " counts")
    check(all(r["vram_total_mib"] == reservation and r["client_first_exact"] for r in ok),
          run + " configuration or answer")
    stats = data["successful_median_range"]
    check(successful_metrics(rows) == stats, run + " summarizer mismatch")
    # Independently check coverage and statistics, including late-appearing metrics.
    keys = {k for r in ok for k, v in r.items() if type(v) in (int, float)
            and k.endswith(("_s", "_mib", "_mib_at_memory_point"))}
    check(keys == stats.keys(), run + " missing or extra metric")
    for k in keys:
        values = [r[k] for r in ok if type(r.get(k)) in (int, float)]
        check(stats[k] == dict(n=len(values), min=min(values), max=max(values),
                               median=round(median(values), 2)), run + " " + k)
    mem = stats["mem_available_mib_at_memory_point"]["median"]
    seconds = stats["first_correct_client_response_from_kernel_s"]["median"]
    for path in (ROOT / "README.md", DATA / "README.md"):
        lines = path.read_text(encoding="utf-8").splitlines()
        table = [[s.strip() for s in line.split("|")[1:-1]]
                 for line in lines if line.startswith(f"| {run} |")]
        expected = [cell(stats[k]) for k in TIMES]
        check(len(table) == 2 and table[0][1] == f"{reservation:,} MiB"
              and table[0][3:] == expected
              and table[1] == [run, f"{mem:,.1f}", f"{seconds:.2f}"],
              f"{path}: stale Phase 3 row {run}")
    print(f"Run {run}: {len(stats)} metrics and both READMEs verified")


if __name__ == "__main__":
    for label, mib in zip("ABC", (1024, 1024, 256)):
        verify(label, mib)
    check(successful_metrics([]) == {}, "empty input")
    check(successful_metrics([{"success": False, "late_s": 99}, {"success": True},
                              {"success": True, "late_s": 0}]) ==
          {"late_s": dict(n=1, median=0, min=0, max=0)}, "sparse observations")
    check(successful_metrics([{"success": True, "time_s": True, "flag_mib": False},
                              {"success": True, "time_s": 0},
                              {"success": True, "time_s": 2.5}]) ==
          {"time_s": dict(n=2, median=1.25, min=0, max=2.5)}, "exclude Boolean flags")
