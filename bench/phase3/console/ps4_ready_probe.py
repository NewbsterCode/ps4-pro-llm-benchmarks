"""Phase 3 console-side readiness probe (standard library only).

Started by ps4-ready.service at boot. Polls http://127.0.0.1:18080/health every 100 ms
and writes ready/<boot_id>.json with CLOCK_BOOTTIME stamps (seconds since the kernel
started its clock; unaffected by wall-clock corrections) for:
  - probe_start: the probe process started;
  - first_http: the first HTTP response of any status (the server is listening, e.g. 503 while loading);
  - first_ok: the first 200 response with {"status": "ok"};
and /proc/meminfo MemAvailable read immediately after first_ok. Gives up after 900 s.
This record is supporting evidence; the published intervals use the desktop clock.
"""
import json
import os
import pathlib
import time
import urllib.error
import urllib.request

URL = "http://127.0.0.1:18080/health"
INTERVAL_S = 0.1
LIMIT_S = 900


def bt():
    return round(time.clock_gettime(time.CLOCK_BOOTTIME), 3)


def mem_available_kb():
    for line in open("/proc/meminfo"):
        if line.startswith("MemAvailable:"):
            return int(line.split()[1])


def main():
    boot_id = open("/proc/sys/kernel/random/boot_id").read().strip()
    out = pathlib.Path("ready")
    out.mkdir(exist_ok=True)
    rec = {"probe": "ps4_ready_probe-1.0", "boot_id": boot_id, "url": URL, "poll_interval_s": INTERVAL_S,
           "probe_start_boottime_s": bt(), "first_http_boottime_s": None, "first_http_status": None,
           "first_ok_boottime_s": None, "mem_available_kb_at_first_ok": None, "polls": 0, "result": None}
    while bt() - rec["probe_start_boottime_s"] < LIMIT_S:
        rec["polls"] += 1
        status, body = None, None
        try:
            with urllib.request.urlopen(URL, timeout=1) as r:
                status, body = r.status, r.read()
        except urllib.error.HTTPError as e:
            status = e.code
        except Exception:
            pass
        if status is not None and rec["first_http_boottime_s"] is None:
            rec["first_http_boottime_s"], rec["first_http_status"] = bt(), status
        if status == 200:
            try:
                ok = json.loads(body).get("status") == "ok"
            except Exception:
                ok = False
            if ok:
                rec["first_ok_boottime_s"] = bt()
                rec["mem_available_kb_at_first_ok"] = mem_available_kb()
                rec["result"] = "ok"
                break
        time.sleep(INTERVAL_S)
    rec["result"] = rec["result"] or "timeout"
    tmp = out / f"{boot_id}.json.tmp"
    tmp.write_text(json.dumps(rec) + "\n")
    os.replace(tmp, out / f"{boot_id}.json")


if __name__ == "__main__":
    main()
