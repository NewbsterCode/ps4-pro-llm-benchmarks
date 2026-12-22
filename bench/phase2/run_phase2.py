"""Phase 2 harness: time to first visible token, and the public extraction workload.

Runs on a desktop client and drives llama-server on the console (see
docs/phase2-protocol.md for the frozen procedure). Subcommands:

    smoke       short end-to-end check with smoke prompts only (not published as results)
    ttft        cold-process, loaded/fresh and loaded/cached-prefix runs for one model
    extraction  the inventory-extraction-v1 workload for one model

Examples:
    python bench/phase2/run_phase2.py ttft --config my-console.json --model qwen2.5-0.5b --out results/phase2/run
    python bench/phase2/run_phase2.py extraction --config my-console.json --model qwen2.5-1.5b --out results/phase2/run

The config file names the SSH target and console paths; see bench/phase2/console.example.json.
Rows are appended to <out>/<kind>-requests.jsonl and flushed immediately. Re-running
the same command resumes after the last completed step. --rerun ID[,ID...] re-collects
named steps (for the frozen contamination rule) and labels the new rows as reruns.
"""

import argparse
from contextlib import ExitStack
import json
import pathlib
import platform
import sys
import time

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(HERE))
from p2common import (HARNESS_VERSION, Console, Remote, Rows, Tunnel, flatten_stream, health_ok, load_config,  # noqa: E402
                      ms, ns, rtt_probe, sha256_file, stream_chat, utc_now)

TTFT_FIXTURE = ROOT / "workloads/ttft-prompts-v1/prompts.jsonl"
EXTRACT_DIR = ROOT / "workloads/inventory-extraction-v1"
LENGTHS = (128, 512, 2048)
MAX_TOKENS = 64
TTFT_REQUEST = {"max_tokens": MAX_TOKENS, "temperature": 0, "seed": 0, "cache_prompt": True}
HEALTH_POLL_S = 0.02
HEALTH_TIMEOUT_S = 300


def load_jsonl(p):
    return [json.loads(ln) for ln in pathlib.Path(p).read_text(encoding="utf-8").splitlines() if ln.strip()]


def rotate(seq, k):
    k %= len(seq)
    return list(seq[k:]) + list(seq[:k])


# ---------------------------------------------------------------- plans
def ttft_plan(prompts):
    """The frozen order. Returns a list of phases; each phase is a list of steps."""
    by = {p["prompt_id"]: p for p in prompts}
    cold = [dict(step_id=f"cold-{L}-{r:02d}", condition="cold_process", kind="measure", prompt=by[f"cold-{L}-{r:02d}"], rep=r)
            for r in range(1, 6) for L in rotate(LENGTHS, r - 1)]
    warm = [dict(step_id=f"warmup-{i}", condition="warmup", kind="warmup", prompt=by[f"warmup-{i}"], rep=i) for i in (1, 2, 3)]
    fresh = [dict(step_id=f"fresh-{L}-{r:02d}", condition="loaded_fresh", kind="measure", prompt=by[f"fresh-{L}-{r:02d}"], rep=r)
             for r in range(1, 21) for L in rotate(LENGTHS, r - 1)]
    cached = []
    for L in LENGTHS:
        cached.append(dict(step_id=f"cached-{L}-s00", condition="loaded_cached_prefix", kind="prime", prompt=by[f"cached-{L}-s00"], rep=0))
        cached += [dict(step_id=f"cached-{L}-s{r:02d}", condition="loaded_cached_prefix", kind="measure",
                        prompt=by[f"cached-{L}-s{r:02d}"], rep=r) for r in range(1, 21)]
    return cold, warm + fresh + cached


# ---------------------------------------------------------------- shared
class Session:
    def __init__(self, a, kind):
        self.a = a
        self.cfg = load_config(a.config)
        self.out = pathlib.Path(a.out)
        self.out.mkdir(parents=True, exist_ok=True)
        self.rows = Rows(self.out / f"{kind}-requests.jsonl")
        self.events = Rows(self.out / "events.jsonl")
        self.kind = kind
        self.remote = Remote(self.cfg)
        self.console = Console(self.cfg, self.remote)
        self.tunnel = Tunnel(self.cfg)
        self.port = self.cfg["local_port"]
        self.run_dir = f"{self.cfg['remote_workdir']}/{self.out.name}"
        self.console.sh(f"mkdir -p {self.run_dir}")
        self.console.work = self.run_dir
        self.pid = None
        self.rerun = set(a.rerun.split(",")) if getattr(a, "rerun", None) else set()

    def event(self, what, **kw):
        row = dict(t_utc=utc_now(), kind=self.kind, model=self.a.model, event=what, **kw)
        self.events.write(row)
        print(json.dumps(row), flush=True)

    def preflight(self):
        for attempt in range(1, 11):
            busy = self.console.busy()
            self.event("busy_check", attempt=attempt, busy=busy or "none")
            if not busy:
                return
            time.sleep(60)
        raise SystemExit("console stayed busy; not measuring")

    def start_server(self, tag):
        pid, t_launch, console_epoch = self.console.launch(self.a.model, f"server-{self.a.model}-{tag}.log")
        self.pid = pid
        t_health, polls = None, 0
        deadline = time.time() + HEALTH_TIMEOUT_S
        while time.time() < deadline:
            polls += 1
            if health_ok(self.port, timeout=2):
                t_health = ns()
                break
            time.sleep(HEALTH_POLL_S)
        if t_health is None:
            self.event("server_not_healthy", tag=tag, pid=pid)
        return dict(pid=pid, t_launch=t_launch, t_health=t_health, health_polls=polls, console_launch_epoch=console_epoch)

    def stop_server(self, tag):
        if self.pid is None:
            return
        clean, out = self.console.stop(self.pid)
        self.event("server_stopped", tag=tag, pid=self.pid, clean=clean, detail=out)
        self.pid = None
        if not clean:
            raise SystemExit("server did not stop cleanly")

    def base_row(self, step):
        return dict(harness=HARNESS_VERSION, model=self.a.model, step_id=step["step_id"],
                    rerun=step["step_id"] in self.rerun, t_utc=utc_now())

    def close(self):
        with ExitStack() as cleanup:
            cleanup.callback(self.rows.close)
            cleanup.callback(self.events.close)
            cleanup.callback(self.remote.close)
            cleanup.callback(self.tunnel.close)
            if self.pid is not None:
                self.stop_server("cleanup")


def environment(s, extra):
    off, rt = s.console.clock_offset()
    env = dict(t_utc=utc_now(), harness=HARNESS_VERSION, model=s.a.model,
               model_sha256_expected=s.cfg["models"][s.a.model]["sha256"],
               server_args=s.console.server_args(s.a.model)[2:],
               client_python=platform.python_version(), client_os=platform.system(),
               console_clock_offset_s=off, clock_probe_rtt_ms=rt,
               fixture_sha256=sha256_file(TTFT_FIXTURE), **extra)
    env["model_sha256_console"] = s.console.sh(f"sha256sum {s.console.model_path(s.a.model)} | cut -d' ' -f1").strip()
    env["server_version"] = s.console.sh(f"{s.cfg['remote_server_bin']} --version 2>&1 | head -1").strip()
    env["kernel"] = s.console.sh("uname -r").strip()
    if env["model_sha256_console"] != env["model_sha256_expected"]:
        raise SystemExit("model hash mismatch; not measuring")
    return env


# ---------------------------------------------------------------- ttft
def ttft_row(s, step, rec, launch=None, page_cache=None):
    p = step["prompt"]
    row = s.base_row(step)
    row.update(condition=step["condition"], kind=step["kind"], length_target=p["length_target"], rep=step["rep"],
               prompt_id=p["prompt_id"], fixture_rendered_tokens=p["rendered_tokens"],
               fixture_prefix_tokens=p.get("prefix_tokens"), fixture_suffix_tokens=p.get("suffix_tokens"))
    row.update(flatten_stream(rec))
    if launch:
        row.update(launch_to_health_ms=ms(launch["t_launch"], launch["t_health"]),
                   launch_to_first_visible_ms=ms(launch["t_launch"], rec["t_first_visible"]),
                   health_polls=launch["health_polls"], server_pid=launch["pid"],
                   console_launch_epoch=launch["console_launch_epoch"], model_page_cache_resident_bytes=page_cache)
    tot = (row["server_prompt_n"] or 0) + (row["server_cache_n"] or 0) if row["server_prompt_n"] is not None else None
    row["server_prompt_total_tokens"] = tot
    row["token_count_deviation"] = None if tot is None else tot - p["rendered_tokens"]
    row["status"] = "ok" if (rec["error"] is None and rec["t_first_visible"] is not None and rec["done_marker"]) else "failed"
    return row


def body_for(prompt):
    return dict(TTFT_REQUEST, messages=prompt["messages"])


def cmd_ttft(a):
    s = Session(a, "ttft")
    prompts = load_jsonl(TTFT_FIXTURE)
    cold, loaded = ttft_plan(prompts)
    done = s.rows.done_ids(a.model) - s.rerun
    if s.rerun:
        cold = [x for x in cold if x["step_id"] in s.rerun]
        loaded_ids = {x["step_id"] for x in loaded if x["step_id"] in s.rerun}
        # a cached-prefix rerun is re-primed first; fresh reruns get the usual warm-ups
        keep = set(loaded_ids)
        for x in loaded:
            if x["step_id"] in loaded_ids and x["condition"] == "loaded_cached_prefix":
                keep.add(x["step_id"][: x["step_id"].rindex("-")] + "-s00")
        if keep:
            keep |= {"warmup-1", "warmup-2", "warmup-3"}
        loaded = [x for x in loaded if x["step_id"] in keep]
        done = set()
    try:
        s.events.write(dict(event="environment", **environment(s, dict(subcommand="ttft", rerun=sorted(s.rerun)))))
        s.preflight()
        s.console.start_monitor(s.run_dir)
        for step in cold:
            if step["step_id"] in done:
                continue
            pc = s.console.page_cache_resident_bytes(a.model)
            launch = s.start_server(step["step_id"])
            rec = stream_chat(s.port, body_for(step["prompt"])) if launch["t_health"] else {
                "t_send": None, "t_headers": None, "t_first_event": None, "t_first_content": None, "t_first_visible": None,
                "t_complete": None, "http_status": None, "error": "server not healthy", "content": "", "n_data_events": 0,
                "n_content_events": 0, "n_empty_events": 0, "n_keepalive_lines": 0, "finish_reason": None,
                "usage": None, "timings": None, "done_marker": False}
            s.rows.write(ttft_row(s, step, rec, launch, pc))
            s.stop_server(step["step_id"])
        if loaded and not all(x["step_id"] in done for x in loaded if x["kind"] == "measure"):
            launch = s.start_server("loaded")
            s.event("loaded_server_up", launch_to_health_ms=ms(launch["t_launch"], launch["t_health"]))
            s.event("rtt_probe_ms", median=rtt_probe(s.port, 10))
            primed = None
            for step in loaded:
                if step["kind"] == "measure" and step["step_id"] in done:
                    continue
                if step["condition"] == "loaded_cached_prefix" and step["kind"] == "measure":
                    L = step["prompt"]["length_target"]
                    if primed != L:  # resumed mid-block: prime again before measuring
                        pr = next(x for x in loaded if x["step_id"] == f"cached-{L}-s00")
                        s.rows.write(ttft_row(s, pr, stream_chat(s.port, body_for(pr["prompt"]))))
                        primed = L
                rec = stream_chat(s.port, body_for(step["prompt"]))
                s.rows.write(ttft_row(s, step, rec))
                if step["kind"] == "prime":
                    primed = step["prompt"]["length_target"]
            s.event("rtt_probe_ms", median=rtt_probe(s.port, 10))
            s.stop_server("loaded")
        s.event("clock_offset_end", offset_s=s.console.clock_offset()[0])
    finally:
        s.console.stop_monitor(s.run_dir)
        s.close()


# ---------------------------------------------------------------- extraction
def extraction_messages(prompt, message):
    msgs = [{"role": "system", "content": prompt["system"]}]
    for ex in prompt["examples"]:
        msgs += [{"role": "user", "content": ex["user"]}, {"role": "assistant", "content": ex["assistant"]}]
    return msgs + [{"role": "user", "content": message}]


def extraction_body(prompt, message):
    req = prompt["request"]
    return {"messages": extraction_messages(prompt, message), "max_tokens": req["max_tokens"],
            "temperature": req["temperature"], "seed": req["seed"], "cache_prompt": True}


def cmd_extraction(a, smoke=False):
    s = Session(a, "smoke-extraction" if smoke else "extraction")
    prompt = json.loads((EXTRACT_DIR / "prompt.json").read_text(encoding="utf-8"))
    cases = load_jsonl(EXTRACT_DIR / ("smoke.jsonl" if smoke else "cases.jsonl"))
    smokes = load_jsonl(EXTRACT_DIR / "smoke.jsonl")
    done = s.rows.done_ids(a.model) - s.rerun
    try:
        s.events.write(dict(event="environment", **environment(s, dict(
            subcommand="extraction", workload_manifest_sha256=sha256_file(EXTRACT_DIR / "MANIFEST.sha256")
            if (EXTRACT_DIR / "MANIFEST.sha256").exists() else None))))
        s.preflight()
        s.console.start_monitor(s.run_dir)
        launch = s.start_server("extraction")
        s.event("extraction_server_up", launch_to_health_ms=ms(launch["t_launch"], launch["t_health"]))
        s.event("rtt_probe_ms", median=rtt_probe(s.port, 10))
        warm = [] if smoke else smokes[:3]
        for i, c in enumerate(warm, 1):
            rec = stream_chat(s.port, extraction_body(prompt, c["message"]))
            row = s.base_row(dict(step_id=f"warmup-{i}"))
            row.update(kind="warmup", case_id=c["id"], **flatten_stream(rec))
            row["status"] = "ok" if rec["error"] is None and rec["done_marker"] else "failed"
            s.rows.write(row)
        for seq, c in enumerate(cases, 1):
            sid = c["id"]
            if sid in done or (s.rerun and sid not in s.rerun):
                continue
            rec = stream_chat(s.port, extraction_body(prompt, c["message"]))
            row = s.base_row(dict(step_id=sid))
            row.update(kind="measure", case_id=sid, seq=seq, **flatten_stream(rec))
            row["status"] = "ok" if rec["error"] is None and rec["done_marker"] else "failed"
            s.rows.write(row)
        s.event("rtt_probe_ms", median=rtt_probe(s.port, 10))
        s.stop_server("extraction")
    finally:
        s.console.stop_monitor(s.run_dir)
        s.close()


def cmd_smoke(a):
    """Harness smoke test: one cold launch, a few loaded requests, a cached pair, and the smoke extraction cases.
    Uses only warm-up and smoke prompts plus three fixture prompts at 128 tokens; rows go to <out>/ and are not results."""
    s = Session(a, "smoke-ttft")
    prompts = {p["prompt_id"]: p for p in load_jsonl(TTFT_FIXTURE)} if TTFT_FIXTURE.exists() else {}
    try:
        s.preflight()
        s.console.start_monitor(s.run_dir)
        launch = s.start_server("smoke-cold")
        step = dict(step_id="smoke-cold", condition="smoke", kind="smoke", prompt=prompts["warmup-1"], rep=0)
        rec = stream_chat(s.port, body_for(step["prompt"]))
        s.rows.write(ttft_row(s, step, rec, launch, s.console.page_cache_resident_bytes(a.model)))
        for pid in ("warmup-2", "warmup-3", "cached-128-s00", "cached-128-s01"):
            step = dict(step_id=f"smoke-{pid}", condition="smoke", kind="smoke", prompt=prompts[pid], rep=0)
            s.rows.write(ttft_row(s, step, stream_chat(s.port, body_for(step["prompt"]))))
        s.event("rtt_probe_ms", median=rtt_probe(s.port, 10))
        s.stop_server("smoke-loaded")
    finally:
        s.console.stop_monitor(s.run_dir)
        s.close()
    cmd_extraction(a, smoke=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["smoke", "ttft", "extraction"])
    ap.add_argument("--config", required=True)
    ap.add_argument("--model", required=True, choices=["qwen2.5-0.5b", "qwen2.5-1.5b"])
    ap.add_argument("--out", required=True)
    ap.add_argument("--rerun", help="comma-separated step ids to re-collect under the contamination rule")
    a = ap.parse_args()
    {"smoke": cmd_smoke, "ttft": cmd_ttft, "extraction": cmd_extraction}[a.command](a)
