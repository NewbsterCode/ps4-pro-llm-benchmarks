#!/usr/bin/env python3
"""Draw the two README figures as standalone SVG from the published CSVs.

Usage: python3 scripts/make_figures.py   (run from the repository root)
Writes figures/thread-scaling.svg and figures/format-latency.svg. Standard library only.
"""
import csv
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
HIST = ROOT / "results/historical/2026-11-26-baseline"
OUT = ROOT / "figures"

# Validated with the dataviz palette checker (light surface): ΔE 33.5 normal, 26.0 worst CVD.
GEN, PP = "#244db8", "#c2410c"
INK, MUTED, GRID, SURFACE = "#161e2d", "#4f5a70", "#d9dfec", "#ffffff"
FONT = "font-family=\"system-ui,-apple-system,'Segoe UI',Roboto,sans-serif\""


def pct(xs, p):
    xs = sorted(xs); k = (len(xs) - 1) * p / 100; lo = int(k); hi = min(lo + 1, len(xs) - 1)
    return xs[lo] + (xs[hi] - xs[lo]) * (k - lo)


def text(x, y, s, size=13, fill=INK, anchor="start", weight="400"):
    return f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" fill="{fill}" text-anchor="{anchor}" font-weight="{weight}">{s}</text>'


def thread_scaling():
    rows = list(csv.DictReader(open(HIST / "thread-scaling.csv")))
    W, H, L, R, T, B = 640, 400, 64, 150, 70, 64
    pw, ph = W - L - R, H - T - B
    xs = [4, 6, 8]
    x = lambda t: L + 24 + (t - 4) / 4 * (pw - 48)
    y = lambda v: T + ph - v / 70 * ph
    s = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" {FONT} role="img" aria-labelledby="t d">',
         '<title id="t">Thread scaling on PS4 Pro CPU: Qwen2.5-0.5B-Instruct Q4_K_M</title>',
         '<desc id="d">Generation (tg64): 16.68, 22.76, 27.37 tokens/s at 4, 6, 8 threads. Prompt processing (pp128): 32.97, 48.12, 63.15 tokens/s.</desc>',
         f'<rect width="{W}" height="{H}" fill="{SURFACE}"/>',
         text(L, 26, "Thread scaling, PS4 Pro CPU (8× Jaguar, 2.1 GHz)", 16, weight="600"),
         text(L, 46, "Qwen2.5-0.5B-Instruct Q4_K_M · llama.cpp 9c003a9 · llama-bench pp128 / tg64", 12, MUTED)]
    for v in range(0, 71, 10):
        s.append(f'<line x1="{L}" x2="{L + pw}" y1="{y(v):.1f}" y2="{y(v):.1f}" stroke="{GRID}" stroke-width="1"/>')
        s.append(text(L - 8, y(v) + 4, str(v), 12, MUTED, "end"))
    for t in xs:
        s.append(text(x(t), T + ph + 20, str(t), 12, MUTED, "middle"))
    s.append(text(L + pw / 2, H - 14, "CPU threads (llama-bench -t)", 12, MUTED, "middle"))
    s.append(f'<text transform="translate(16 {T + ph / 2}) rotate(-90)" font-size="12" fill="{MUTED}" text-anchor="middle">tokens per second</text>')
    for kind, color, label in [("prompt_processing", PP, "Prompt processing (128 tokens)"), ("generation", GEN, "Generation (64 tokens)")]:
        pts = [(int(r["threads"]), float(r["tokens_per_s_mean"])) for r in rows if r["kind"] == kind]
        s.append(f'<polyline fill="none" stroke="{color}" stroke-width="2" points="{" ".join(f"{x(t):.1f},{y(v):.1f}" for t, v in pts)}"/>')
        for t, v in pts:
            s.append(f'<circle cx="{x(t):.1f}" cy="{y(v):.1f}" r="5" fill="{color}" stroke="{SURFACE}" stroke-width="2"><title>{label}, {t} threads: {v:.2f} tokens/s</title></circle>')
            s.append(text(x(t), y(v) - 11, f"{v:.2f}", 12, INK, "middle"))
        lt, lv = pts[-1]
        s.append(f'<circle cx="{x(lt) + 18:.1f}" cy="{y(lv) - 4:.1f}" r="4" fill="{color}"/>')
        s.append(text(x(lt) + 27, y(lv), label.split(" (")[0], 12, INK))
        s.append(text(x(lt) + 27, y(lv) + 15, "(" + label.split(" (")[1], 11, MUTED))
    s.append("</svg>")
    return "\n".join(s)


def format_latency():
    rows = [r for r in csv.DictReader(open(HIST / "format-latency-requests.csv"))
            if r["phase"] == "measure" and r["set"] == "primary"]
    arms = [("A", "Production JSON", "≈28 output tokens"), ("C", "Compact pipe format", "≈10.5 output tokens")]
    W, H, L, R, T, B = 640, 270, 190, 40, 74, 62
    pw = W - L - R
    x = lambda ms: L + ms / 4000 * pw
    s = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" {FONT} role="img" aria-labelledby="t d">',
         '<title id="t">Warm classifier latency by output format, Qwen2.5-1.5B on PS4 Pro</title>']
    stats = {}
    for a, _, _ in arms:
        e = [float(r["e2e_ms"]) for r in rows if r["arm"] == a]
        stats[a] = (len(e), pct(e, 50), pct(e, 95))
    s.append(f'<desc id="d">Production JSON median {stats["A"][1]:.0f} ms, p95 {stats["A"][2]:.0f} ms; compact format median {stats["C"][1]:.0f} ms, p95 {stats["C"][2]:.0f} ms; n={stats["A"][0]} requests each. Deadline 2,500 ms.</desc>')
    s += [f'<rect width="{W}" height="{H}" fill="{SURFACE}"/>',
          text(24, 26, "Warm end-to-end latency per classification, by output format", 16, weight="600"),
          text(24, 46, f"Qwen2.5-1.5B-Instruct Q4_K_M · 1 server slot · n = {stats['A'][0]} timed requests per format (83 lines × 2 passes)", 12, MUTED)]
    for ms in range(0, 4001, 500):
        s.append(f'<line x1="{x(ms):.1f}" x2="{x(ms):.1f}" y1="{T}" y2="{H - B}" stroke="{GRID}"/>')
        s.append(text(x(ms), H - B + 18, f"{ms / 1000:.1f}", 12, MUTED, "middle"))
    s.append(text(L + pw / 2, H - 16, "seconds (desktop → SSH tunnel → PS4, client wall time)", 12, MUTED, "middle"))
    dl = x(2500)
    s.append(f'<line x1="{dl:.1f}" x2="{dl:.1f}" y1="{T - 8}" y2="{H - B}" stroke="{INK}" stroke-width="1.5" stroke-dasharray="5 4"/>')
    s.append(text(dl + 5, T - 2, "BotBrain deadline 2.5 s", 11, INK))
    for i, (a, name, sub) in enumerate(arms):
        cy = T + 34 + i * 62
        n, med, p95 = stats[a]
        s.append(text(24, cy - 2, f"{a}: {name}", 13, INK, weight="600"))
        s.append(text(24, cy + 14, sub, 11, MUTED))
        s.append(f'<line x1="{x(med):.1f}" x2="{x(p95):.1f}" y1="{cy}" y2="{cy}" stroke="{GEN}" stroke-width="2"/>')
        s.append(f'<circle cx="{x(med):.1f}" cy="{cy}" r="6" fill="{GEN}" stroke="{SURFACE}" stroke-width="2"><title>{name}: median {med:.0f} ms (n={n})</title></circle>')
        s.append(f'<rect x="{x(p95) - 5:.1f}" y="{cy - 5}" width="10" height="10" fill="{SURFACE}" stroke="{GEN}" stroke-width="2"><title>{name}: p95 {p95:.0f} ms (n={n})</title></rect>')
        s.append(text(x(med), cy - 12, f"median {med / 1000:.2f}", 11, INK, "middle"))
        s.append(text(x(p95), cy + 22, f"p95 {p95 / 1000:.2f}", 11, INK, "middle"))
    s.append("</svg>")
    return "\n".join(s)


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    # newline="\n" keeps the files byte-identical on Windows and Linux (CI regenerates and diffs them).
    (OUT / "thread-scaling.svg").write_text(thread_scaling(), encoding="utf-8", newline="\n")
    (OUT / "format-latency.svg").write_text(format_latency(), encoding="utf-8", newline="\n")
    print("wrote", OUT / "thread-scaling.svg", OUT / "format-latency.svg")
