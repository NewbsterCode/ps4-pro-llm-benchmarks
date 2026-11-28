"""Build the frozen time-to-first-token prompt set (run once, before any headline measurement).

Every prompt is tuned so that its *rendered* chat prompt -- the model's own chat
template plus the user text, exactly as llama-server will tokenize it -- has the
target token count. The counts come from the pinned llama-server's own
/apply-template and /tokenize endpoints, so they include all template overhead.

Usage (with llama-server reachable at 127.0.0.1:<port>):
    python bench/phase2/build_fixtures.py --port 28080 --out workloads/ttft-prompts-v1/prompts.jsonl
    python bench/phase2/build_fixtures.py --port 28080 --verify workloads/ttft-prompts-v1/prompts.jsonl
"""

import argparse
import hashlib
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import textgen  # noqa: E402
from p2common import http_json  # noqa: E402

LENGTHS = (128, 512, 2048)
N_COLD, N_FRESH, N_CACHED = 5, 20, 20
SUFFIX_TOKENS = 32
FRESH_TAIL = "\n\nSummarize these notes in two or three sentences."
CACHED_HEAD = " depot reference log:\n"
CACHED_TAIL = "\n\nRead the reference log above. Then summarize the new entry below in two or three sentences.\nNew entry:\n"


class Tok:
    def __init__(self, port):
        self.port = port

    def render(self, content):
        st, d = http_json(self.port, "POST", "/apply-template", {"messages": [{"role": "user", "content": content}]})
        assert st == 200, d
        return d["prompt"]

    def ids(self, text):
        st, d = http_json(self.port, "POST", "/tokenize", {"content": text, "parse_special": True})
        assert st == 200, d
        return d["tokens"]

    def n(self, text):
        return len(self.ids(text))


def seed_of(pid):
    return int(hashlib.sha256(pid.encode()).hexdigest()[:12], 16)


def fit(tok, make, seed, target):
    """Largest word count whose rendered length is <= target, then single-token padding to hit target exactly."""
    pool = textgen.words(seed, target + 64)
    lo, hi = 0, len(pool)
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if tok.n(make(pool[:mid])) <= target:
            lo = mid
        else:
            hi = mid - 1
    # First attempt: cycle the pad words. If a pad merges with the text after it and
    # overshoots, retry with one repeated pad word, dropping up to 3 trailing words.
    attempts = [(0, None)] + [(d, p) for d in range(0, 4) for p in textgen.PAD_WORDS]
    for drop, pad in attempts:
        w = pool[: max(lo - drop, 0)]
        pads = 0
        while tok.n(make(w)) < target and pads <= 16:
            w = w + [pad or textgen.PAD_WORDS[pads % len(textgen.PAD_WORDS)]]
            pads += 1
        got = tok.n(make(w))
        if got == target:
            return w, pads, got
    raise RuntimeError(f"could not reach exactly {target} tokens")


def build(port):
    tok = Tok(port)
    for p in textgen.PAD_WORDS:
        assert tok.n(" " + p) == 1, f"pad word {p!r} is not a single token"
    openers = textgen.OPENERS
    assert len(set(openers)) == len(openers), "duplicate opener"
    op = iter(openers)
    rows = []

    def add(row, content, rendered):
        row["messages"] = [{"role": "user", "content": content}]
        row["rendered_sha256"] = hashlib.sha256(rendered.encode()).hexdigest()
        rows.append(row)

    for i in range(3):  # untimed warm-ups for a freshly started server; not length-tuned
        pid = f"warmup-{i + 1}"
        content = f"{next(op)} depot notes:\n" + " ".join(textgen.words(seed_of(pid), 20)) + FRESH_TAIL
        r = tok.render(content)
        add({"prompt_id": pid, "use": "warmup", "length_target": None, "rendered_tokens": tok.n(r)}, content, r)

    for use, count in (("cold", N_COLD), ("fresh", N_FRESH)):
        for L in LENGTHS:
            for k in range(1, count + 1):
                pid = f"{use}-{L}-{k:02d}"
                head = f"{next(op)} depot notes:\n"
                make = lambda w, head=head: tok.render(head + " ".join(w) + FRESH_TAIL)  # noqa: E731
                w, pads, got = fit(tok, make, seed_of(pid), L)
                content = head + " ".join(w) + FRESH_TAIL
                add({"prompt_id": pid, "use": use, "length_target": L, "rendered_tokens": got, "pad_words": pads},
                    content, tok.render(content))
                print(pid, got, file=sys.stderr)

    for L in LENGTHS:
        P = L - SUFFIX_TOKENS
        head = f"{next(op)}{CACHED_HEAD}"
        ppid = f"cached-{L}-prefix"

        def prefix_str(w, head=head):
            text = head + " ".join(w) + CACHED_TAIL
            r = tok.render(text + "@@")
            return r[: r.index("@@")], text

        mk = lambda w: prefix_str(w)[0]  # noqa: E731
        pw, ppads, pgot = fit(tok, mk, seed_of(ppid), P)
        pstr, ptext = prefix_str(pw)
        pids = tok.ids(pstr)
        sop = iter(openers)
        for k in range(0, N_CACHED + 1):
            pid = f"cached-{L}-s{k:02d}"
            sh = f"{next(sop)} "
            make = lambda w, sh=sh: tok.render(ptext + sh + " ".join(w))  # noqa: E731
            w, pads, got = fit(tok, make, seed_of(pid), L)
            content = ptext + sh + " ".join(w)
            r = tok.render(content)
            full = tok.ids(r)
            assert full[: len(pids)] == pids, f"{pid}: prefix tokens are not stable"
            add({"prompt_id": pid, "use": "prime" if k == 0 else "cached", "length_target": L, "rendered_tokens": got,
                 "prefix_tokens": len(pids), "suffix_tokens": got - len(pids), "pad_words": pads,
                 "prefix_id": ppid, "prefix_pad_words": ppads}, content, r)
            print(pid, got, len(pids), file=sys.stderr)
    return rows


def verify(port, path):
    """Re-render and re-count every frozen prompt with the server at `port`."""
    tok = Tok(port)
    bad = 0
    for ln in pathlib.Path(path).read_text(encoding="utf-8").splitlines():
        row = json.loads(ln)
        r = tok.render(row["messages"][0]["content"])
        n = tok.n(r)
        sha = hashlib.sha256(r.encode()).hexdigest()
        if n != row["rendered_tokens"] or sha != row["rendered_sha256"]:
            bad += 1
            print("MISMATCH", row["prompt_id"], n, row["rendered_tokens"])
    print(f"verified, {bad} mismatches")
    return bad


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=28080)
    ap.add_argument("--out")
    ap.add_argument("--verify")
    a = ap.parse_args()
    if a.verify:
        sys.exit(1 if verify(a.port, a.verify) else 0)
    rows = build(a.port)
    out = pathlib.Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8", newline="\n")
    print(f"wrote {len(rows)} prompts to {out}")
