"""Shared pieces of the Phase 2 harness (Python standard library only).

The harness runs on a desktop client. It reaches llama-server on the console
through an `ssh -L` tunnel and starts or stops server processes through one
persistent SSH shell, so a process launch costs no new SSH handshake.

All intervals are measured with time.perf_counter_ns() on the client, which is
a monotonic clock. Wall-clock UTC timestamps are recorded only so rows can be
matched to the console's monitor log.
"""

import hashlib
import io
import http.client
import json
import pathlib
import shlex
import socket
import subprocess
import threading
import time
import uuid
from datetime import datetime, timezone

HARNESS_VERSION = "phase2-harness-1.0.1"  # 1.0.1: resume check is per model (see protocol, Deviations)


def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def ns():
    return time.perf_counter_ns()


def ms(a, b):
    """Milliseconds from perf_counter_ns stamp a to b (None-safe)."""
    if a is None or b is None:
        return None
    return round((b - a) / 1e6, 1)


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load_config(path):
    cfg = json.loads(pathlib.Path(path).read_text(encoding="utf-8"))
    cfg.setdefault("remote_port", 18080)
    cfg.setdefault("local_port", 28080)
    cfg.setdefault("threads", 8)
    cfg.setdefault("ctx", 4096)
    cfg.setdefault("parallel", 1)
    cfg.setdefault("ssh_options", [])
    return cfg


def ssh_base(cfg):
    cmd = ["ssh", "-o", "BatchMode=yes", "-o", "ServerAliveInterval=15"]
    if cfg.get("ssh_key"):
        cmd += ["-o", "IdentitiesOnly=yes", "-i", str(pathlib.Path(cfg["ssh_key"]).expanduser())]
    return cmd + list(cfg["ssh_options"])


class Remote:
    """One persistent `bash -s` over SSH. run() sends a command and waits for a sentinel."""

    def __init__(self, cfg):
        self.p = subprocess.Popen(ssh_base(cfg) + [cfg["ssh_target"], "bash -s"], stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        # Explicit LF-only text wrappers: text-mode pipes on Windows would send CRLF to the remote bash.
        self.stdin = io.TextIOWrapper(self.p.stdin, encoding="utf-8", newline="\n", line_buffering=True)
        self.stdout = io.TextIOWrapper(self.p.stdout, encoding="utf-8", newline="\n")
        self.lock = threading.Lock()
        self.run("true")

    def run(self, cmd, before_send=None):
        """Run cmd remotely; return its stdout (stderr is merged). before_send() is called just before the write."""
        tag = uuid.uuid4().hex
        with self.lock:
            # newline rather than ';' before '}', so a command ending in '&' stays valid shell
            payload = f"{{ {cmd}\n}} 2>&1; echo __END_{tag}__\n"
            if before_send:
                before_send()
            self.stdin.write(payload)
            self.stdin.flush()
            out = []
            for line in self.stdout:
                if line.rstrip("\n") == f"__END_{tag}__":
                    return "".join(out)
                out.append(line)
            raise RuntimeError("remote shell closed")

    def close(self):
        try:
            self.stdin.close()
            self.p.wait(timeout=10)
        except Exception:
            self.p.kill()


class Tunnel:
    def __init__(self, cfg):
        self.p = subprocess.Popen(ssh_base(cfg) + ["-N", "-o", "ExitOnForwardFailure=yes", "-L",
                                  f"{cfg['local_port']}:127.0.0.1:{cfg['remote_port']}", cfg["ssh_target"]],
                                  stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        deadline = time.time() + 20
        while time.time() < deadline:
            try:
                socket.create_connection(("127.0.0.1", cfg["local_port"]), timeout=1).close()
                return
            except OSError:
                time.sleep(0.2)
        raise RuntimeError("tunnel did not come up")

    def close(self):
        self.p.terminate()
        try:
            self.p.wait(timeout=10)
        except Exception:
            self.p.kill()


def _conn(port, timeout):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
    c.connect()
    c.sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    return c


def http_json(port, method, path, body=None, timeout=120):
    c = _conn(port, timeout)
    try:
        data = None if body is None else json.dumps(body).encode()
        c.request(method, path, body=data, headers={"Content-Type": "application/json"} if data else {})
        r = c.getresponse()
        raw = r.read()
        return r.status, (json.loads(raw) if raw else None)
    finally:
        c.close()


def health_ok(port, timeout=2):
    try:
        st, body = http_json(port, "GET", "/health", timeout=timeout)
        return st == 200 and isinstance(body, dict) and body.get("status") == "ok"
    except Exception:
        return False


def rtt_probe(port, n=10):
    """Median client round trip of GET /health on a fresh connection (includes tunnel channel open)."""
    vals = []
    for _ in range(n):
        t0 = ns()
        ok = health_ok(port)
        t1 = ns()
        if ok:
            vals.append((t1 - t0) / 1e6)
    vals.sort()
    return round(vals[len(vals) // 2], 1) if vals else None


def visible(text):
    """First-visible-token rule: a nonempty content string with at least one non-whitespace character."""
    return isinstance(text, str) and text.strip() != ""


def stream_chat(port, body, timeout=600):
    """POST a streaming chat completion. Returns timing stamps (perf_counter_ns) and the parsed stream.

    Stamps: t_send (just before the request is written; includes connecting to the
    tunnel's local end), t_headers, t_first_event (any SSE data event), t_first_content
    (first nonempty content string), t_first_visible (first content with a
    non-whitespace character), t_complete ([DONE] or end of stream).
    """
    body = dict(body, stream=True)
    body.setdefault("stream_options", {"include_usage": True})
    data = json.dumps(body).encode()
    rec = {"t_send": None, "t_headers": None, "t_first_event": None, "t_first_content": None,
           "t_first_visible": None, "t_complete": None, "http_status": None, "error": None,
           "content": "", "n_data_events": 0, "n_content_events": 0, "n_empty_events": 0,
           "n_keepalive_lines": 0, "finish_reason": None, "usage": None, "timings": None, "done_marker": False}
    rec["t_send"] = ns()
    try:
        c = _conn(port, timeout)
        c.request("POST", "/v1/chat/completions", body=data, headers={"Content-Type": "application/json"})
        r = c.getresponse()
        rec["t_headers"] = ns()
        rec["http_status"] = r.status
        if r.status != 200:
            rec["error"] = f"HTTP {r.status}: {r.read()[:300]!r}"
            rec["t_complete"] = ns()
            c.close()
            return rec
        while True:
            line = r.readline()
            if not line:
                break
            now = ns()
            s = line.decode("utf-8", "replace").rstrip("\r\n")
            if not s:
                continue
            if s.startswith(":"):
                rec["n_keepalive_lines"] += 1
                continue
            if not s.startswith("data:"):
                continue
            payload = s[5:].strip()
            if payload == "[DONE]":
                rec["done_marker"] = True
                rec["t_complete"] = now
                break
            ev = json.loads(payload)
            rec["n_data_events"] += 1
            if rec["t_first_event"] is None:
                rec["t_first_event"] = now
            if "error" in ev:
                rec["error"] = f"stream error: {json.dumps(ev['error'])[:300]}"
            for ch in ev.get("choices") or []:
                piece = (ch.get("delta") or {}).get("content")
                if isinstance(piece, str) and piece != "":
                    rec["n_content_events"] += 1
                    rec["content"] += piece
                    if rec["t_first_content"] is None:
                        rec["t_first_content"] = now
                    if rec["t_first_visible"] is None and visible(piece):
                        rec["t_first_visible"] = now
                else:
                    rec["n_empty_events"] += 1
                if ch.get("finish_reason"):
                    rec["finish_reason"] = ch["finish_reason"]
            if ev.get("usage"):
                rec["usage"] = ev["usage"]
            if ev.get("timings"):
                rec["timings"] = ev["timings"]
        if rec["t_complete"] is None:
            rec["t_complete"] = ns()
        c.close()
    except Exception as e:  # keep failures as rows
        rec["error"] = f"{type(e).__name__}: {e}"[:300]
        rec["t_complete"] = ns()
    return rec


def flatten_stream(rec):
    """Turn a stream_chat record into the published row fields (intervals in ms)."""
    tm = rec.get("timings") or {}
    us = rec.get("usage") or {}
    return {
        "http_status": rec["http_status"],
        "error": rec["error"],
        "request_to_headers_ms": ms(rec["t_send"], rec["t_headers"]),
        "request_to_first_event_ms": ms(rec["t_send"], rec["t_first_event"]),
        "request_to_first_content_ms": ms(rec["t_send"], rec["t_first_content"]),
        "request_to_first_visible_ms": ms(rec["t_send"], rec["t_first_visible"]),
        "request_to_complete_ms": ms(rec["t_send"], rec["t_complete"]),
        "n_data_events": rec["n_data_events"],
        "n_content_events": rec["n_content_events"],
        "n_empty_events": rec["n_empty_events"],
        "n_keepalive_lines": rec["n_keepalive_lines"],
        "done_marker": rec["done_marker"],
        "finish_reason": rec["finish_reason"],
        "usage_prompt_tokens": us.get("prompt_tokens"),
        "usage_completion_tokens": us.get("completion_tokens"),
        "usage_cached_tokens": (us.get("prompt_tokens_details") or {}).get("cached_tokens"),
        "server_cache_n": tm.get("cache_n"),
        "server_prompt_n": tm.get("prompt_n"),
        "server_prompt_ms": tm.get("prompt_ms"),
        "server_predicted_n": tm.get("predicted_n"),
        "server_predicted_ms": tm.get("predicted_ms"),
        "content": rec["content"],
    }


class Console:
    """Console-side operations: server launch/stop, busy check, page-cache residency, monitor, clock offset."""

    BUSY_CHECK = ("top -b -d 2 -n 3 -w 512 | awk '/^ *PID /{n++; next} n>=2 && $1 ~ /^[0-9]+$/ && $9+0 > 5 "
                  "&& $12 != \"top\" {print $12\" \"$9\"%\"}' | sort -u")

    def __init__(self, cfg, remote):
        self.cfg, self.r = cfg, remote
        self.work = cfg["remote_workdir"]

    def sh(self, cmd):
        return self.r.run(cmd)

    def port_open(self):
        return "OPEN" in self.sh(f"ss -ltn | grep -q ':{self.cfg['remote_port']} ' && echo OPEN || echo CLOSED")

    def busy(self):
        return self.sh(self.BUSY_CHECK).strip()

    def clock_offset(self):
        """Console epoch minus desktop epoch, estimated at the midpoint of one remote round trip."""
        t0 = time.time()
        out = self.sh("date +%s.%N").strip()
        t1 = time.time()
        return round(float(out) - (t0 + t1) / 2, 3), round((t1 - t0) * 1000, 1)

    def model_path(self, model):
        return f"{self.cfg['remote_model_dir']}/{self.cfg['models'][model]['file']}"

    def page_cache_resident_bytes(self, model):
        out = self.sh(f"fincore -b -n -o RES {shlex.quote(self.model_path(model))} 2>/dev/null").strip()
        try:
            return int(out.split()[0])
        except (ValueError, IndexError):
            return None

    def server_args(self, model):
        c = self.cfg
        return ["-m", self.model_path(model), "-t", str(c["threads"]), "-c", str(c["ctx"]), "-np", str(c["parallel"]),
                "--host", "127.0.0.1", "--port", str(c["remote_port"])]

    def launch(self, model, log_name):
        """Start llama-server. Returns (pid, t_launch_ns, console_epoch_at_launch)."""
        if self.port_open():
            raise RuntimeError("server port already in use on the console; refusing to start")
        stamp = {}
        args = " ".join(shlex.quote(a) for a in self.server_args(model))
        # ';' not '&&': with '&&' the trailing '&' would background the whole list and $! would not be the server
        cmd = (f"cd {shlex.quote(self.work)} || exit 1; date +%s.%N; setsid nohup {shlex.quote(self.cfg['remote_server_bin'])} {args} "
               f"> {shlex.quote(log_name)} 2>&1 < /dev/null & echo PID $!")
        out = self.r.run(cmd, before_send=lambda: stamp.__setitem__("t", ns()))
        lines = out.strip().splitlines()
        pid = int([ln for ln in lines if ln.startswith("PID ")][-1].split()[1])
        return pid, stamp["t"], float(lines[0])

    def stop(self, pid):
        out = self.sh(f"kill {pid} 2>/dev/null; for i in $(seq 1 40); do kill -0 {pid} 2>/dev/null || break; sleep 0.25; done; "
                      f"kill -0 {pid} 2>/dev/null && kill -9 {pid} && echo KILLED9; "
                      f"ss -ltn | grep -q ':{self.cfg['remote_port']} ' && echo OPEN || echo CLOSED")
        return "CLOSED" in out and "KILLED9" not in out, out.strip()

    def start_monitor(self, run_dir):
        """Background sampler: temps.log every 2 s (epoch, k10temp m°C, mean MHz) and busy.log, a top snapshot
        every 5 s listing any process other than llama-server/top above 5% CPU, stamped with epoch."""
        script = (
            "H=''; for h in /sys/class/hwmon/hwmon*; do [ \"$(cat $h/name 2>/dev/null)\" = k10temp ] && H=$h; done; "
            "( while :; do t=NA; [ -n \"$H\" ] && t=$(cat $H/temp1_input); "
            "m=$(awk '/cpu MHz/{s+=$4;n++} END{if(n) printf \"%.0f\", s/n}' /proc/cpuinfo); "
            "echo \"$(date +%s.%N | cut -c1-14) $t $m\"; sleep 2; done ) >> temps.log & echo $! > monitor.pids; "
            "( top -b -d 5 -w 512 | awk '/^top -/{snap++; cmd=\"date +%s\"; cmd | getline e; close(cmd); print \"SNAP \" snap \" \" e; fflush(); next} "
            "snap>=2 && $1 ~ /^[0-9]+$/ && $9+0 > 5 && $12 != \"top\" && $12 != \"llama-server\" {print \"BUSY \" e \" \" $12 \" \" $9; fflush()}' ) "
            ">> busy.log & echo $! >> monitor.pids"
        )
        self.sh(f"mkdir -p {shlex.quote(run_dir)} && cd {shlex.quote(run_dir)} && setsid bash -c {shlex.quote(script)} < /dev/null > /dev/null 2>&1 &")
        time.sleep(1)

    def stop_monitor(self, run_dir):
        return self.sh(f"cd {shlex.quote(run_dir)} && for p in $(cat monitor.pids 2>/dev/null); do pkill -P $p 2>/dev/null; kill $p 2>/dev/null; done; "
                       f"sleep 1; pkill -f '[t]op -b -d 5 -w 512'; echo stopped")


class Rows:
    """Append-only JSONL writer; every row is flushed as soon as it exists."""

    def __init__(self, path):
        self.path = pathlib.Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.f = open(self.path, "a", encoding="utf-8", newline="\n")

    def close(self):
        self.f.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def write(self, row):
        self.f.write(json.dumps(row, ensure_ascii=False) + "\n")
        self.f.flush()

    def done_ids(self, model):
        """Steps already completed for this model (steps of the other model never count)."""
        if not self.path.exists():
            return set()
        out = set()
        for ln in self.path.read_text(encoding="utf-8").splitlines():
            if ln.strip():
                r = json.loads(ln)
                if r.get("model") == model and (r.get("status") == "ok" or r.get("kind") in ("prime", "warmup")):
                    out.add(r["step_id"])
        return out
