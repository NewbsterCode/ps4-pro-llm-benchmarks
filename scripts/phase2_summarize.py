"""Recompute every published Phase 2 number from the request-level data (standard library only).

    python scripts/phase2_summarize.py results/phase2/<run>            # write <run>/summary.json
    python scripts/phase2_summarize.py results/phase2/<run> --check    # fail if summary.json differs

Applies the frozen rules in docs/phase2-protocol.md section 7: contaminated requests
(another process above 5% CPU in two or more monitor snapshots during the request or
the 5 s before it) are excluded and replaced by their rerun; failures are counted and
kept out of latency statistics; nothing else is removed.
"""

import argparse
import json
import math
import pathlib
import statistics
import sys
from datetime import datetime

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import phase2_scoring as scoring  # noqa: E402

EXTRACT_DIR = ROOT / "workloads/inventory-extraction-v1"
MODELS = ("qwen2.5-0.5b", "qwen2.5-1.5b")
LENGTHS = (128, 512, 2048)
CONDITIONS = ("cold_process", "loaded_fresh", "loaded_cached_prefix")
OWNED = {"awk", "sleep", "sshd-session", "date", "cat", "bash"}
PRE_WINDOW_S = 5.0
MAX_TOKENS = 64


def jl(p):
    p = pathlib.Path(p)
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()] if p.exists() else []


def epoch(t_utc):
    return datetime.fromisoformat(t_utc.replace("Z", "+00:00")).timestamp()


def stats(vals):
    v = [x for x in vals if x is not None]
    if not v:
        return None
    return {"n": len(v), "median": round(statistics.median(v), 1), "min": round(min(v), 1), "max": round(max(v), 1)}


# ------------------------------------------------------------ monitor / contamination
def load_busy(run):
    snaps, busy = {}, {}
    p = run / "monitor" / "busy.log"
    if not p.exists():
        return []
    cur = None
    for ln in p.read_text(encoding="utf-8").splitlines():
        f = ln.split()
        if not f:
            continue
        if f[0] == "SNAP":
            cur = float(f[2])
            snaps[cur] = True
        elif f[0] == "BUSY" and f[2] not in OWNED:
            busy.setdefault(float(f[1]), []).append(f"{f[2]} {f[3]}%")
    return sorted(busy.items())


def offsets(events):
    """Console-minus-desktop clock offset per (kind, model) run, from its environment row."""
    out = {}
    for e in events:
        if e.get("event") == "environment":
            out[(e.get("subcommand"), e.get("model"))] = e["console_clock_offset_s"]
    return out


def flag_contamination(rows, busy, offset, dur_key):
    for r in rows:
        end = epoch(r["t_utc"]) + offset
        start = end - (r.get(dur_key) or 0) / 1000.0
        hits = [b for t, b in busy if start - PRE_WINDOW_S <= t <= end]
        r["_busy_snapshots"] = len(hits)
        r["_contaminated"] = len(hits) >= 2


def select(rows):
    """One row per measured step: the original unless contaminated, else its uncontaminated rerun."""
    by = {}
    for r in rows:
        if r.get("kind") != "measure":
            continue
        by.setdefault((r["model"], r["step_id"]), []).append(r)
    chosen, excluded = [], []
    for key, rs in by.items():
        orig = [r for r in rs if not r.get("rerun")]
        reruns = [r for r in rs if r.get("rerun")]
        pick = None
        for r in orig + reruns:
            if not r["_contaminated"]:
                pick = r
                break
        excluded += [r for r in rs if r is not pick and r["_contaminated"]]
        chosen.append(pick if pick else rs[0])
    return chosen, excluded


# ------------------------------------------------------------ TTFT
def ttft_summary(rows):
    out = []
    for m in MODELS:
        for c in CONDITIONS:
            for L in LENGTHS:
                g = [r for r in rows if r["model"] == m and r["condition"] == c and r["length_target"] == L]
                if not g:
                    continue
                ok = [r for r in g if r["status"] == "ok"]
                s = {"model": m, "condition": c, "length_target": L, "n": len(g), "n_ok": len(ok),
                     "n_failed": len(g) - len(ok), "n_reruns_used": sum(1 for r in g if r.get("rerun")),
                     "request_to_first_visible_ms": stats(r["request_to_first_visible_ms"] for r in ok),
                     "request_to_complete_ms": stats(r["request_to_complete_ms"] for r in ok),
                     "server_prompt_ms": stats(r["server_prompt_ms"] for r in ok),
                     "server_prompt_n": stats(r["server_prompt_n"] for r in ok),
                     "server_cache_n": stats(r["server_cache_n"] for r in ok),
                     "server_predicted_n": stats(r["server_predicted_n"] for r in ok),
                     "early_stops": sum(1 for r in ok if (r["server_predicted_n"] or 0) < MAX_TOKENS),
                     "token_count_deviation": stats(r["token_count_deviation"] for r in ok),
                     "first_visible_after_first_content": sum(
                         1 for r in ok if r["request_to_first_visible_ms"] != r["request_to_first_content_ms"])}
                if c == "cold_process":
                    s["launch_to_health_ms"] = stats(r.get("launch_to_health_ms") for r in ok)
                    s["launch_to_first_visible_ms"] = stats(r.get("launch_to_first_visible_ms") for r in ok)
                    s["page_cache_resident_bytes_min"] = min(
                        (r["model_page_cache_resident_bytes"] for r in g if r.get("model_page_cache_resident_bytes") is not None),
                        default=None)
                if c == "loaded_cached_prefix":
                    s["prefix_tokens"] = sorted({r["fixture_prefix_tokens"] for r in g})
                    s["suffix_tokens"] = sorted({r["fixture_suffix_tokens"] for r in g})
                    s["cache_hit_full_prefix"] = sum(1 for r in ok if r["server_cache_n"] == r["fixture_prefix_tokens"])
                out.append(s)
    return out


# ------------------------------------------------------------ extraction
def sign_test(b, c):
    n = b + c
    if n == 0:
        return None
    k = min(b, c)
    p = 2 * sum(math.comb(n, i) for i in range(k + 1)) / 2 ** n
    return round(min(1.0, p), 4)


def extraction_summary(rows):
    cases = {c["id"]: c for c in jl(EXTRACT_DIR / "cases.jsonl")}
    key = {k["id"]: k for k in jl(EXTRACT_DIR / "answer-key.jsonl")}
    per_model, scored = {}, {}
    for m in MODELS:
        g = {r["case_id"]: r for r in rows if r["model"] == m}
        if not g:
            continue
        assert set(g) == set(cases), f"{m}: extraction rows do not cover the 60 cases exactly"
        sc = {}
        for cid in cases:
            r = g[cid]
            raw = r["content"] if r["status"] == "ok" else None
            res = scoring.score_case(raw, key[cid], cases[cid]["message"])
            res["finish_reason"] = r.get("finish_reason")
            sc[cid] = res
        scored[m] = sc
        n = len(cases)
        ok = [g[c] for c in cases if g[c]["status"] == "ok"]
        per_model[m] = {
            "n": n,
            "failed_requests": n - len(ok),
            "truncated": sum(1 for c in cases if g[c].get("finish_reason") == "length"),
            "valid_json": sum(s["valid_json"] for s in sc.values()),
            "schema_valid": sum(s["schema_valid"] for s in sc.values()),
            "exact": sum(s["exact"] for s in sc.values()),
            "item_correct": sum(s["item_ok"] for s in sc.values()),
            "quantity_correct": sum(s["quantity_ok"] for s in sc.values()),
            "action_correct": sum(s["action_ok"] for s in sc.values()),
            "invented_fields": sum(len(s["invented"]) for s in sc.values()),
            "invented_records": sum(1 for s in sc.values() if s["invented"]),
            "ungrounded_fields": sum(len(s["ungrounded"]) for s in sc.values()),
            "request_to_complete_ms": stats(r["request_to_complete_ms"] for r in ok),
            "request_to_first_visible_ms": stats(r["request_to_first_visible_ms"] for r in ok),
            "server_predicted_n": stats(r["server_predicted_n"] for r in ok),
            "server_cache_n": stats(r["server_cache_n"] for r in ok),
            "server_prompt_n": stats(r["server_prompt_n"] for r in ok),
            "by_tag": {},
        }
        tags = sorted({t for c in cases.values() for t in c["tags"]})
        for t in tags:
            ids = [cid for cid, c in cases.items() if t in c["tags"]]
            per_model[m]["by_tag"][t] = {"n": len(ids), "exact": sum(sc[i]["exact"] for i in ids)}
    paired = None
    if len(scored) == 2:
        a, b = scored[MODELS[0]], scored[MODELS[1]]
        only_small = [c for c in cases if a[c]["exact"] and not b[c]["exact"]]
        only_large = [c for c in cases if b[c]["exact"] and not a[c]["exact"]]
        rows_by = {(r["model"], r["case_id"]): r for r in rows}
        paired = {
            "both_exact": sum(1 for c in cases if a[c]["exact"] and b[c]["exact"]),
            "neither_exact": sum(1 for c in cases if not a[c]["exact"] and not b[c]["exact"]),
            "only_0.5b_exact": len(only_small), "only_1.5b_exact": len(only_large),
            "sign_test_p_two_sided": sign_test(len(only_small), len(only_large)),
            "differing_cases": [{
                "id": c, "message": cases[c]["message"], "tags": cases[c]["tags"],
                "expected": {k: key[c][k] for k in ("item", "quantity", "action")},
                "qwen2.5-0.5b": rows_by[(MODELS[0], c)]["content"], "qwen2.5-1.5b": rows_by[(MODELS[1], c)]["content"],
                "exact_by": MODELS[0] if c in only_small else MODELS[1]} for c in only_small + only_large],
        }
    return per_model, paired


def monitor_summary(run):
    p = run / "monitor" / "temps.log"
    if not p.exists():
        return None
    t, mhz = [], []
    for ln in p.read_text(encoding="utf-8").splitlines():
        f = ln.split()
        if len(f) == 3 and f[1] != "NA":
            t.append(int(f[1]) / 1000)
            mhz.append(int(f[2]))
    return {"samples": len(t), "k10temp_c_min": min(t), "k10temp_c_max": max(t), "mean_mhz_min": min(mhz),
            "mean_mhz_max": max(mhz)}


def summarize(run):
    run = pathlib.Path(run)
    events = jl(run / "events.jsonl")
    off = offsets(events)
    busy = load_busy(run)
    ttft = jl(run / "ttft-requests.jsonl")
    ext = jl(run / "extraction-requests.jsonl")
    for m in MODELS:
        flag_contamination([r for r in ttft if r["model"] == m], busy, off.get(("ttft", m), 0.0), "request_to_complete_ms")
        flag_contamination([r for r in ext if r["model"] == m], busy, off.get(("extraction", m), 0.0), "request_to_complete_ms")
    t_sel, t_exc = select(ttft)
    e_sel, e_exc = select(ext)
    per_model, paired = extraction_summary(e_sel)
    return {
        "phase": "phase2",
        "protocol": "docs/phase2-protocol.md v1.0",
        "row_counts": {"ttft_rows": len(ttft), "ttft_measured_selected": len(t_sel),
                       "ttft_warmup_rows": sum(1 for r in ttft if r["kind"] == "warmup"),
                       "ttft_prime_rows": sum(1 for r in ttft if r["kind"] == "prime"),
                       "extraction_rows": len(ext), "extraction_measured_selected": len(e_sel)},
        "contamination": {"busy_snapshots_non_owned": len(busy),
                          "excluded": sorted(f"{r['model']}:{r['step_id']}" for r in t_exc + e_exc),
                          "single_snapshot_flagged": sorted(f"{r['model']}:{r['step_id']}" for r in t_sel + e_sel
                                                            if r["_busy_snapshots"] == 1)},
        "ttft": ttft_summary(t_sel),
        "extraction": per_model,
        "extraction_paired": paired,
        "monitor": monitor_summary(run),
        "rtt_probe_ms": [e["median"] for e in events if e.get("event") == "rtt_probe_ms"],
        "clock_offsets_s": {f"{k[0]}:{k[1]}": v for k, v in sorted(off.items())},
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("run")
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    s = json.dumps(summarize(a.run), indent=1, ensure_ascii=False, sort_keys=False) + "\n"
    out = pathlib.Path(a.run) / "summary.json"
    if a.check:
        cur = out.read_text(encoding="utf-8") if out.exists() else ""
        if cur != s:
            print(f"{out} does not match a fresh recomputation", file=sys.stderr)
            sys.exit(1)
        print(f"{out}: matches the request-level data")
        return
    out.write_text(s, encoding="utf-8", newline="\n")
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
