"""Phase 3 boot-to-ready recorder (desktop side, Python standard library only).

Runs on the desktop. Every interval comes from one desktop monotonic clock,
time.perf_counter_ns(). Time zero (T0) is the operator's Enter press at the
desktop-observed launch handoff: the moment the manual Linux launch is handed
off, after which no person touches the console or the desktop until the
recorder finishes.

After T0 everything is automatic:
  1. TCP probe of console port 22 every 250 ms (connect timeout 500 ms);
  2. once the port accepts, an SSH authentication attempt every 500 ms
     (ConnectTimeout 3 s); the stamp is the moment ssh reports "Authenticated to";
  3. a persistent SSH shell and an `ssh -L` tunnel (setup delay recorded);
  4. GET /health through the tunnel every 100 ms, to the first {"status": "ok"};
  5. the frozen warm-up request (inventory-extraction-v1 smoke s01);
  6. the frozen client request (smoke s05), scored with scripts/phase2_scoring.py.
     A wrong first answer is kept as a failed first request; one retry gets its own row;
  7. the memory point: MemAvailable once console CLOCK_BOOTTIME >= 300 s;
  8. a read-only capture of console state (systemd unit timestamps on the monotonic clock,
     service journal, readiness-probe record, memory, processes, graphics reservation).

Subcommands:
  preflight  read-only checks on a running console before a shutdown (no changes)
  shutdown   preflight, then `sudo systemctl poweroff` on the console; waits for port 22 to close
  record     the timed boot recording described above
  smoke      `record` against an already running console, with no Enter prompts (not a result)

Example:
  python bench/phase3/boot_recorder.py record --config private/phase3-run-a/console.json \
      --run A --attempt 1 --out private/phase3-run-a/raw
"""

import argparse
import json
import pathlib
import platform
import re
import socket
import subprocess
import sys
import threading
import time

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(ROOT / "bench/phase2"))
sys.path.insert(0, str(ROOT / "scripts"))
from p2common import (Remote, Rows, Tunnel, flatten_stream, health_ok, http_json, load_config, ms, ns,  # noqa: E402
                      sha256_file, ssh_base, stream_chat, utc_now)
from phase2_scoring import score_case  # noqa: E402

RECORDER_VERSION = "phase3-boot-recorder-1.0.2"
# 1.0.2 (before Run C): a per-boot graphics-reservation check (--vram-mib) in the capture; preflight accepts
# either known reservation (1024 or 256 MiB) for the boot it shuts down. Measurement path unchanged.
# 1.0.1 (before Run B): root-disk identity resolved from the mounted / to its parent disk (preflight and capture);
# expected boot mode check (--mode graphical|headless); the Run A supplementary journal capture built in;
# a power-light-off mark with a 60 s countdown; a post-DONE operator report. Probes, polling, requests,
# scoring and the memory point are unchanged from 1.0 (kept at private/phase3-run-a/recorder-1.0/).
EXTRACT_DIR = ROOT / "workloads/inventory-extraction-v1"
WARMUP_ID, CLIENT_ID = "s01", "s05"
MODEL = "qwen2.5-1.5b"
TCP_POLL_S, TCP_TIMEOUT_S = 0.25, 0.5
SSH_POLL_S, SSH_CONNECT_TIMEOUT_S = 0.5, 3
HEALTH_POLL_S = 0.1
STAGE_LIMIT_S = 900           # per stage, from T0
MEM_POINT_BOOTTIME_S = 300    # the memory point: console CLOCK_BOOTTIME >= 300 s
CONSOLE_FILES = [             # baseline digests (BASELINE-KDE-2026-12-05.md) plus the Phase 3 files
    "/etc/sddm.conf.d/autologin.conf", "~/.config/kwinrc", "~/.config/plasma-org.kde.plasma.desktop-appletsrc",
    "~/.config/ksmserverrc", "~/.config/kdeglobals", "~/.config/plasmashellrc", "~/.config/baloofilerc",
    "/etc/environment", "/etc/systemd/system/ps4-llm.service", "/etc/systemd/system/ps4-ready.service",
    "~/.ps4-phase3/ps4_ready_probe.py"]
CLONE = {"label": "psxitarch", "fstype": "ext4", "tran": "usb", "model": "ST9500325AS", "size": 500107862016}
ROOT_DISK_CMD = "findmnt -no SOURCE /; lsblk -J -b -o NAME,PKNAME,MODEL,TRAN,SIZE,LABEL,FSTYPE,TYPE,SERIAL,UUID"
OFF_WAIT_S = 60
KNOWN_VRAM_MIB = (1024, 256)
RESERVATION_CMD = (
    "cat /sys/class/drm/card0/device/mem_info_vram_total /sys/class/drm/card0/device/mem_info_vis_vram_total "
    "/sys/class/drm/card0/device/mem_info_gtt_total; grep MemTotal /proc/meminfo; "
    "sudo -n cat /sys/module/amdgpu/parameters/vramlimit /sys/module/amdgpu/parameters/vis_vramlimit "
    "/sys/module/amdgpu/parameters/gttsize; cat /proc/cmdline; "
    "journalctl -b -k --no-pager -o cat | grep -E "
    "'VRAM: [0-9]+M 0x|Detected VRAM RAM=|of VRAM memory ready|of GTT memory ready|^Memory: [0-9]+K/|BIOS-e820: .mem 0x0000000100000000'")
UNITS = ["systemd-journald.service", "NetworkManager.service", "network-online.target", "sshd.service",
         "ps4-llm.service", "ps4-ready.service", "multi-user.target", "sddm.service", "graphical.target",
         "systemd-timesyncd.service", "time-sync.target"]


def load_jsonl(p):
    return [json.loads(ln) for ln in pathlib.Path(p).read_text(encoding="utf-8").splitlines() if ln.strip()]


def frozen_requests():
    prompt = json.loads((EXTRACT_DIR / "prompt.json").read_text(encoding="utf-8"))
    smoke = {c["id"]: c for c in load_jsonl(EXTRACT_DIR / "smoke.jsonl")}
    req = prompt["request"]

    def body(msg):
        msgs = [{"role": "system", "content": prompt["system"]}]
        for ex in prompt["examples"]:
            msgs += [{"role": "user", "content": ex["user"]}, {"role": "assistant", "content": ex["assistant"]}]
        msgs.append({"role": "user", "content": msg})
        return {"messages": msgs, "max_tokens": req["max_tokens"], "temperature": req["temperature"],
                "seed": req["seed"], "cache_prompt": True}
    return smoke[WARMUP_ID], smoke[CLIENT_ID], body


def file_hashes():
    files = [HERE / "boot_recorder.py", HERE / "console/ps4-llm.service", HERE / "console/ps4-ready.service",
             HERE / "console/ps4_ready_probe.py", ROOT / "bench/phase2/p2common.py", ROOT / "scripts/phase2_scoring.py",
             EXTRACT_DIR / "prompt.json", EXTRACT_DIR / "smoke.jsonl", EXTRACT_DIR / "MANIFEST.sha256"]
    return {str(f.relative_to(ROOT)).replace("\\", "/"): sha256_file(f) for f in files}


def verify_root_disk(text):
    """Resolve the mounted / partition to its parent disk and check it is the clone.
    text: output of ROOT_DISK_CMD (first line the / source, then lsblk JSON). Pure function, tested offline."""
    out = {"ok": False, "root_source": None, "parent": None, "reasons": []}
    try:
        src, js = text.strip().split("\n", 1)
        tree = json.loads(js)["blockdevices"]
    except Exception as e:
        out["reasons"].append(f"unparseable: {type(e).__name__}")
        return out
    src = src.strip()
    out["root_source"] = src
    name = src.rsplit("/", 1)[-1]
    part = disk = None
    for d in tree:
        for c in d.get("children") or []:
            if c.get("name") == name:
                part, disk = c, d
    if part is None:
        out["reasons"].append(f"{src} is not a partition of any listed disk")
        return out
    if part.get("pkname") not in (None, disk.get("name")):
        out["reasons"].append(f"pkname {part.get('pkname')} disagrees with tree parent {disk.get('name')}")
    out["parent"] = "/dev/" + disk["name"]
    out.update(label=part.get("label"), fstype=part.get("fstype"), fs_uuid=part.get("uuid"), model=(disk.get("model") or "").strip(),
               tran=disk.get("tran"), size=disk.get("size"), serial=disk.get("serial"))
    for k in ("label", "fstype", "tran", "model", "size"):
        got = out[k] if k != "size" else int(out[k] or 0)
        if got != CLONE[k]:
            out["reasons"].append(f"{k}: expected {CLONE[k]!r}, got {got!r}")
    out["ok"] = not out["reasons"]
    return out


MODE_CMD = ("systemctl get-default; for u in sddm.service graphical.target ps4-llm.service ps4-ready.service; do "
            "echo \"UNIT $u $(systemctl show -p ActiveState --value $u) $(systemctl show -p ActiveEnterTimestampMonotonic --value $u) "
            "$(systemctl show -p Result --value $u)\"; done; "
            "for p in sddm Xorg Xwayland kwin_wayland plasmashell startplasma-wayland startplasma-x11 ksmserver; do "
            "echo \"PROC $p $(pgrep -x $p | wc -l)\"; done; "
            "echo \"PROBE $(cat ~/.ps4-phase3/ready/$(cat /proc/sys/kernel/random/boot_id).json 2>/dev/null)\"")


def verify_mode(text, mode):
    """Check the boot ran in the expected mode and both shared services ran. Pure function."""
    lines = text.strip().splitlines()
    units = {ln.split()[1]: ln.split()[2:] for ln in lines if ln.startswith("UNIT ")}
    procs = {ln.split()[1]: int(ln.split()[2]) for ln in lines if ln.startswith("PROC ")}
    probe_line = next((ln[6:] for ln in lines if ln.startswith("PROBE ")), "")
    try:
        probe = json.loads(probe_line)
    except ValueError:
        probe = {}
    gui_procs = {k: v for k, v in procs.items() if v}
    sddm_started = units.get("sddm.service", ["", "0"])[1] not in ("0", "")
    checks = {
        "ps4-llm.service active": units.get("ps4-llm.service", [""])[0] == "active",
        "ps4-ready.service ran, record ok": probe.get("result") == "ok",
    }
    if mode == "headless":
        checks.update({
            "default target multi-user.target": lines[0] == "multi-user.target",
            "sddm.service never started this boot": not sddm_started,
            "graphical.target not reached": units.get("graphical.target", ["", "0"])[1] in ("0", ""),
            "no SDDM/Xorg/Xwayland/kwin/Plasma processes": not gui_procs,
        })
    else:
        checks.update({
            "default target graphical.target": lines[0] == "graphical.target",
            "sddm.service started": sddm_started,
            "plasmashell running": procs.get("plasmashell", 0) > 0,
        })
    return {"ok": all(checks.values()), "mode": mode, "checks": checks, "gui_processes": gui_procs,
            "default_target": lines[0] if lines else None}


def verify_reservation(text, expect_mib):
    """Check the active graphics reservation from sysfs and the kernel log. Pure function, tested offline.
    Output of RESERVATION_CMD: vram, vis_vram, gtt (bytes); MemTotal line; amdgpu vramlimit, vis_vramlimit,
    gttsize; /proc/cmdline; then the matching kernel-log lines."""
    lines = text.strip().splitlines()
    out = {"ok": False, "expect_mib": expect_mib, "reasons": []}
    try:
        vram, vis, gtt = (int(x) for x in lines[:3])
        memtotal_kb = int(lines[3].split()[1])
        vramlimit, vis_vramlimit, gttsize = (x.strip() for x in lines[4:7])
        cmdline = lines[7]
    except (ValueError, IndexError) as e:
        out["reasons"].append(f"unparseable: {type(e).__name__}")
        return out
    klog = "\n".join(lines[8:])
    m_vram = re.search(r"VRAM: (\d+)M 0x", klog)
    m_det = re.search(r"Detected VRAM RAM=(\d+)M", klog)
    m_e820 = re.search(r"BIOS-e820: \[mem 0x0000000100000000-0x([0-9a-f]+)\]\s+(.+)", klog)
    out.update(vram_total_mib=vram // (1 << 20), vis_vram_total_mib=vis // (1 << 20), gtt_total_mib=gtt // (1 << 20),
               mem_total_kb=memtotal_kb, amdgpu_vramlimit=vramlimit, amdgpu_vis_vramlimit=vis_vramlimit,
               amdgpu_gttsize=gttsize, cmdline=cmdline,
               kernel_vram_mib=int(m_vram.group(1)) if m_vram else None,
               kernel_detected_vram_mib=int(m_det.group(1)) if m_det else None,
               e820_block_at_4gib=None if not m_e820 else {"end": "0x" + m_e820.group(1), "type": m_e820.group(2).strip(),
                                                           "mib": (int(m_e820.group(1), 16) + 1 - (1 << 32)) // (1 << 20)},
               kernel_lines=klog.splitlines())
    if out["vram_total_mib"] != expect_mib:
        out["reasons"].append(f"sysfs mem_info_vram_total {out['vram_total_mib']} MiB, expected {expect_mib}")
    if out["kernel_vram_mib"] != expect_mib:
        out["reasons"].append(f"kernel 'VRAM:' line {out['kernel_vram_mib']} MiB, expected {expect_mib}")
    if out["kernel_detected_vram_mib"] != expect_mib:
        out["reasons"].append(f"kernel 'Detected VRAM RAM=' {out['kernel_detected_vram_mib']} MiB, expected {expect_mib}")
    if vramlimit not in ("-1", "0"):  # <= 0 means no driver-side VRAM limit; this kernel's default is -1
        out["reasons"].append(f"amdgpu vramlimit is {vramlimit!r}: a driver-side VRAM limit is set")
    if "vram" in cmdline.lower():
        out["reasons"].append("kernel cmdline sets a vram option")
    out["ok"] = not out["reasons"]
    return out


def host_of(cfg):
    return cfg["ssh_target"].split("@")[-1]


# ---------------------------------------------------------------- probes
def tcp_open(host, port=22, timeout=TCP_TIMEOUT_S):
    try:
        socket.create_connection((host, port), timeout=timeout).close()
        return True
    except OSError:
        return False


def ssh_auth_attempt(cfg):
    """One SSH login that runs a tiny command. Returns (ok, t_start, t_auth, t_end, stdout).
    t_auth is stamped when ssh's VERBOSE log reports authentication; stdout carries the console's
    CLOCK_BOOTTIME and boot id, read right after login."""
    cmd = ssh_base(cfg) + ["-o", f"ConnectTimeout={SSH_CONNECT_TIMEOUT_S}", "-o", "LogLevel=VERBOSE",
                           cfg["ssh_target"], "cat /proc/uptime /proc/sys/kernel/random/boot_id"]
    t_start = ns()
    p = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    stamp = {}

    def watch():
        for raw in p.stderr:
            line = raw.decode("utf-8", "replace")
            if "t_auth" not in stamp and ("Authenticated to" in line or "Authentication succeeded" in line):
                stamp["t_auth"] = ns()
    th = threading.Thread(target=watch, daemon=True)
    th.start()
    try:
        out = p.stdout.read().decode("utf-8", "replace")
        rc = p.wait(timeout=SSH_CONNECT_TIMEOUT_S + 10)
    except subprocess.TimeoutExpired:
        p.kill()
        out, rc = "", -1
    t_end = ns()
    th.join(timeout=2)
    return rc == 0, t_start, stamp.get("t_auth"), t_end, out


# ---------------------------------------------------------------- the recording
class Recorder:
    def __init__(self, a):
        self.a = a
        self.cfg = load_config(a.config)
        self.host = host_of(self.cfg)
        self.dir = pathlib.Path(a.out) / f"run-{a.run}-attempt-{a.attempt:02d}"
        if (self.dir / "timeline.jsonl").exists():
            raise SystemExit(f"{self.dir} already has a timeline; an attempt is never overwritten. Use a new --attempt.")
        self.dir.mkdir(parents=True, exist_ok=True)
        self.timeline = Rows(self.dir / "timeline.jsonl")
        self.requests = Rows(self.dir / "requests.jsonl")
        self.t0 = None
        self.remote = self.tunnel = None
        self.failed_stage = None

    def row(self, stage, t=None, **kw):
        r = dict(recorder=RECORDER_VERSION, run=self.a.run, attempt=self.a.attempt, stage=stage, t_utc=utc_now(),
                 t_from_t0_ms=ms(self.t0, t) if t is not None else None, **kw)
        self.timeline.write(r)
        print(json.dumps(r), flush=True)
        return r

    def over(self):
        return (ns() - self.t0) / 1e9 > STAGE_LIMIT_S

    def fail(self, stage, **kw):
        self.failed_stage = stage
        self.row("failed", ns(), failed_stage=stage, **kw)

    # -- stages
    def marks(self):
        if self.a.no_prompt:
            self.t0 = ns()
            self.row("t0_launch_handoff", self.t0, mode="smoke: no prompt, T0 = recorder start")
            return
        off = input("\n[0/2] Press Enter when you see the PS4 power light fully OFF "
                    "(or type s then Enter if you missed it): ")
        t_off = ns()
        off_skipped = off.strip().lower() == "s"
        if not off_skipped:
            print(f"Power-off mark taken. Counting {OFF_WAIT_S} s; do not press the power button yet.")
            for left in range(OFF_WAIT_S, 0, -10):
                print(f"  {left} s left", flush=True)
                time.sleep(max(0.0, (t_off + (OFF_WAIT_S - left + 10) * 1e9 - ns()) / 1e9))
            print(f"\a*** {OFF_WAIT_S} s have elapsed. You may press the power button. ***", flush=True)
        try:  # discard keys typed during the countdown, so a stray Enter cannot become the power mark
            import msvcrt
            while msvcrt.kbhit():
                msvcrt.getwch()
        except ImportError:
            pass
        first = input("\n[1/2] Press Enter at the moment you press the PS4 power button "
                      "(or type s then Enter to skip this mark): ")
        t_power = ns()
        skipped = first.strip().lower() == "s"
        print("\nPower-on mark taken. Do the manual console steps now.")
        ans = input("[2/2] Press Enter at the launch handoff (the moment the final launch action is taken): ")
        self.t0 = ns()
        self.row("t0_launch_handoff", self.t0, mode="operator Enter on the desktop")
        self.row("power_light_off_mark", t_off, skipped=off_skipped,
                 light_off_to_power_mark_ms=None if off_skipped or skipped else ms(t_off, t_power),
                 countdown_s=None if off_skipped else OFF_WAIT_S)
        self.row("power_on_mark", t_power, skipped=skipped,
                 manual_power_to_handoff_ms=None if skipped else ms(t_power, self.t0), note=ans.strip() or None)
        print("\nT0 recorded. Hands off the console and the desktop until the recorder prints DONE.\n")

    def wait_tcp22(self):
        n = 0
        while not self.over():
            n += 1
            t = ns()
            if tcp_open(self.host):
                return self.row("tcp22_first_accept", ns(), polls=n, poll_interval_ms=TCP_POLL_S * 1000,
                                connect_timeout_ms=TCP_TIMEOUT_S * 1000, attempt_started_from_t0_ms=ms(self.t0, t))
            time.sleep(max(0.0, TCP_POLL_S - (ns() - t) / 1e9))
        self.fail("tcp22_first_accept", polls=n)

    def wait_ssh(self):
        n = 0
        while not self.over():
            n += 1
            ok, t_s, t_auth, t_e, out = ssh_auth_attempt(self.cfg)
            if ok:
                lines = out.split()
                uptime = float(lines[0]) if lines else None
                boot_id = lines[2] if len(lines) > 2 else None
                return self.row("ssh_first_auth", t_auth or t_e, polls=n, poll_interval_ms=SSH_POLL_S * 1000,
                                stamp_source="ssh VERBOSE 'Authenticated to'" if t_auth else "ssh process exit",
                                attempt_started_from_t0_ms=ms(self.t0, t_s), attempt_ended_from_t0_ms=ms(self.t0, t_e),
                                console_boottime_s_at_login=uptime, boot_id=boot_id,
                                # derived: desktop time of the console's CLOCK_BOOTTIME zero, using the command's
                                # completion stamp (error bounded by the login round trip; see protocol)
                                derived_kernel_clock_zero_from_t0_ms=round(ms(self.t0, t_e) - uptime * 1000, 1)
                                if uptime is not None else None)
            time.sleep(SSH_POLL_S)
        self.fail("ssh_first_auth", polls=n)

    def open_channels(self):
        t_r = ns()
        self.remote = Remote(self.cfg)
        t_r2 = ns()
        t_tun = ns()
        self.tunnel = Tunnel(self.cfg)  # returns once the local forward accepts connections
        t_tun2 = ns()
        self.row("tunnel_listening", t_tun2, persistent_shell_setup_ms=ms(t_r, t_r2), tunnel_setup_ms=ms(t_tun, t_tun2),
                 tunnel=f"desktop 127.0.0.1:{self.cfg['local_port']} -> console 127.0.0.1:{self.cfg['remote_port']}")

    def wait_health(self):
        port = self.cfg["local_port"]
        n, first_http = 0, None
        while not self.over():
            n += 1
            t = ns()
            try:
                st, body = http_json(port, "GET", "/health", timeout=2)
            except Exception:
                st, body = None, None
            if st is not None and first_http is None:
                first_http = self.row("health_first_http_response", ns(), polls=n, http_status=st, body=body)
            if st == 200 and isinstance(body, dict) and body.get("status") == "ok":
                return self.row("health_first_ok", ns(), polls=n, poll_interval_ms=HEALTH_POLL_S * 1000)
            time.sleep(max(0.0, HEALTH_POLL_S - (ns() - t) / 1e9))
        self.fail("health_first_ok", polls=n)

    def request(self, role, case, body, seq):
        rec = stream_chat(self.cfg["local_port"], body(case["message"]))
        flat = flatten_stream(rec)
        ok_transport = rec["error"] is None and rec["done_marker"]
        sc = score_case(rec["content"] if ok_transport else None, case["expected"], case["message"])
        row = dict(recorder=RECORDER_VERSION, run=self.a.run, attempt=self.a.attempt, seq=seq, role=role,
                   case_id=case["id"], t_utc=utc_now(), send_from_t0_ms=ms(self.t0, rec["t_send"]),
                   complete_from_t0_ms=ms(self.t0, rec["t_complete"]), status="ok" if ok_transport else "failed",
                   exact=sc["exact"], score=sc, **flat)
        self.requests.write(row)
        return rec, row

    def requests_stage(self):
        warm, client, body = frozen_requests()
        rec, row = self.request("warmup", warm, body, 1)
        self.row("warmup_complete", rec["t_complete"], status=row["status"], exact=row["exact"],
                 request_to_complete_ms=row.get("request_to_complete_ms"), content=rec["content"])
        if row["status"] != "ok":
            self.fail("warmup_complete")
            return
        rec, row = self.request("client_first", client, body, 2)
        self.row("client_first_response", rec["t_complete"], status=row["status"], exact=row["exact"],
                 request_to_complete_ms=row.get("request_to_complete_ms"),
                 request_to_first_visible_ms=row.get("request_to_first_visible_ms"), content=rec["content"])
        if row["status"] == "ok" and row["exact"]:
            self.row("first_correct_client_response", rec["t_complete"], from_request="client_first")
            return
        self.row("client_first_failed", rec["t_complete"], reason="transport" if row["status"] != "ok" else "wrong answer")
        rec, row = self.request("client_retry", client, body, 3)
        self.row("client_retry_response", rec["t_complete"], status=row["status"], exact=row["exact"],
                 request_to_complete_ms=row.get("request_to_complete_ms"), content=rec["content"])
        if row["status"] == "ok" and row["exact"]:
            self.row("first_correct_client_response", rec["t_complete"], from_request="client_retry")
        else:
            self.fail("first_correct_client_response")

    def memory_point(self):
        sh = self.remote.run
        waited = False
        while True:
            up = float(sh("cut -d' ' -f1 /proc/uptime").strip())
            if up >= MEM_POINT_BOOTTIME_S:
                break
            waited = True
            time.sleep(min(5.0, MEM_POINT_BOOTTIME_S - up + 0.05))
        t = ns()
        out = sh("cut -d' ' -f1 /proc/uptime; grep -E '^(MemTotal|MemFree|MemAvailable|Buffers|Cached|Shmem|AnonPages):' /proc/meminfo")
        lines = out.strip().splitlines()
        mem = {ln.split(":")[0]: int(ln.split()[1]) for ln in lines[1:]}
        self.row("memory_point", t, definition=f"first read with console CLOCK_BOOTTIME >= {MEM_POINT_BOOTTIME_S} s, "
                 "after the client stage, server loaded and idle", console_boottime_s=float(lines[0]),
                 waited_for_boottime=waited, boottime_already_past_at_first_check=not waited, meminfo_kb=mem)

    def capture(self):
        sh = self.remote.run
        units = " ".join(UNITS)
        cmds = {
            "identity": "cat /proc/sys/kernel/hostname; cat /proc/sys/kernel/random/boot_id; uname -r; cat /proc/cmdline; "
                        "findmnt -no SOURCE,LABEL /; lsblk -dno NAME,MODEL,SIZE,TRAN /dev/sda",
            "graphics_reservation": "cat /sys/class/drm/card0/device/mem_info_vram_total /sys/class/drm/card0/device/mem_info_vis_vram_total "
                                    "/sys/class/drm/card0/device/mem_info_vram_used /sys/class/drm/card0/device/mem_info_gtt_total "
                                    "/sys/class/drm/card0/device/mem_info_gtt_used",
            "startup_mode": "systemctl get-default; systemctl is-enabled sddm ps4-llm ps4-ready; systemctl is-active sddm ps4-llm; "
                            "loginctl list-sessions --no-legend; loginctl show-session $(loginctl list-sessions --no-legend | awk '$3==\"abc\" && $7==\"tty1\"{print $1}' | head -1) -p Type -p Service -p Desktop 2>/dev/null",
            "unit_timestamps_monotonic_us": f"for u in {units}; do echo \"$u $(systemctl show -p ActiveEnterTimestampMonotonic --value $u) $(systemctl show -p InactiveExitTimestampMonotonic --value $u)\"; done",
            "systemd_analyze": "systemd-analyze 2>&1; systemd-analyze blame --no-pager 2>&1 | head -25",
            "service_journal_monotonic": "journalctl -b -u ps4-llm -u ps4-ready -o short-monotonic --no-pager 2>&1 | tail -60",
            "ready_probe_record": "cat ~/.ps4-phase3/ready/$(cat /proc/sys/kernel/random/boot_id).json 2>&1",
            "server_process": "systemctl show -p MainPID -p ExecMainStartTimestampMonotonic ps4-llm; pid=$(systemctl show -p MainPID --value ps4-llm); "
                              "ps -o pid,etimes,rss,args -p $pid; tr '\\0' ' ' < /proc/$pid/cmdline; echo",
            "memory": "free -m; grep -E '^(MemTotal|MemFree|MemAvailable|Buffers|Cached|Shmem|AnonPages)' /proc/meminfo",
            "processes_rss_top25": "ps -eo rss,pid,user,comm --sort=-rss | head -26",
            "display_servers": "ps -eo pid,ppid,user,etimes,args | grep -E '[X]org|[X]wayland|[k]win_wayland|[p]lasmashell|[s]ddm'; "
                               "x=$(pgrep -x Xorg | head -1); [ -n \"$x\" ] && ps -o pid,ppid,comm -p $(ps -o ppid= -p $x) ; ls -la /tmp/.X11-unix/ 2>&1",
            "kde_packages": "pacman -Q plasma-workspace plasma-desktop kwin sddm xorg-server xorg-xwayland mesa-ps4 xf86-video-amdgpu-ps4 linux-firmware 2>&1; "
                            "pacman -Qi plasma-workspace kwin sddm xorg-server 2>&1 | grep -E '^(Name|Version|Build Date|Install Date|Packager)'",
            "cpu_busy_check": "top -b -d 2 -n 3 -w 512 | awk '/^ *PID /{n++; next} n>=2 && $1 ~ /^[0-9]+$/ && $9+0 > 5 && $12 != \"top\" {print $12\" \"$9\"%\"}' | sort -u; echo end",
            "failed_units": "systemctl --failed --no-legend --no-pager; systemctl --user --failed --no-legend --no-pager 2>/dev/null",
            "coredumps_this_boot": "coredumpctl list --since \"$(uptime -s)\" --no-pager 2>&1 | tail -5; pgrep -a drkonqi || echo no-drkonqi",
            "other_sessions": "who; pgrep -a sshd-session",
            "config_sha256": "sha256sum " + " ".join(CONSOLE_FILES),
            "model_sha256": f"sha256sum {self.cfg['remote_model_dir']}/{self.cfg['models'][MODEL]['file']}",
            "server_version": f"{self.cfg['remote_server_bin']} --version 2>&1 | head -1",
            "root_disk": ROOT_DISK_CMD,
            "boot_mode": MODE_CMD,
            "reservation": RESERVATION_CMD,
            # formerly the Run A supplementary capture (deviation 3), now built in:
            "kernel_first_messages": "journalctl -b -k -o short-monotonic --no-pager | head -2",
            "network_dhcp": "journalctl -b -u NetworkManager -o short-monotonic --no-pager | grep -E 'eth0|dhcp4|carrier' | head -25",
            "sshd_logins": "journalctl -b -o short-monotonic --no-pager | grep -E 'sshd|Accepted publickey|Connection closed' | head -12",
            "sddm_plasma": "journalctl -b -o short-monotonic --no-pager | grep -m6 -E 'sddm.*(Starting|Display server|Session started)|startplasma|Starting Wayland user session' || echo none",
            "previous_boot_end": "journalctl -b -1 -o short-iso-precise --no-pager | tail -1",
            "clock_offset_info_only": "date +%s.%N",
        }
        cap = {}
        for k, c in cmds.items():
            t1 = time.time()
            cap[k] = sh(c)
            if k == "clock_offset_info_only":
                t2 = time.time()
                try:
                    cap[k] = f"console_minus_desktop_s={float(cap[k]) - (t1 + t2) / 2:.3f} (wall clocks, information only)"
                except ValueError:
                    pass
        (self.dir / "console-capture.json").write_text(json.dumps(cap, indent=1, ensure_ascii=False), encoding="utf-8")
        exp = self.cfg["models"][MODEL]["sha256"]
        disk = verify_root_disk(cap["root_disk"])
        mode = verify_mode(cap["boot_mode"], self.a.mode)
        resv = verify_reservation(cap["reservation"], self.a.vram_mib)
        self.row("identity_check", ns(), root_disk=disk, boot_mode=mode, reservation=resv)
        self.row("capture_done", ns(), model_sha256_match=exp in cap["model_sha256"], root_disk_ok=disk["ok"], boot_mode_ok=mode["ok"],
                 reservation_ok=resv["ok"], vram_mib_expected=self.a.vram_mib, mem_total_kb=resv.get("mem_total_kb"),
                 vram_total_bytes=cap["graphics_reservation"].split()[0] if cap["graphics_reservation"].split() else None)

    def run(self):
        env = dict(event="environment", recorder=RECORDER_VERSION, run=self.a.run, attempt=self.a.attempt,
                   smoke=bool(self.a.no_prompt), t_utc=utc_now(), desktop_clock="time.perf_counter_ns (monotonic)",
                   client_python=platform.python_version(), client_os=platform.platform(), file_sha256=file_hashes(),
                   model=MODEL, model_sha256_expected=self.cfg["models"][MODEL]["sha256"], warmup_case=WARMUP_ID,
                   client_case=CLIENT_ID, polling=dict(tcp22_s=TCP_POLL_S, tcp22_timeout_s=TCP_TIMEOUT_S, ssh_s=SSH_POLL_S,
                   ssh_connect_timeout_s=SSH_CONNECT_TIMEOUT_S, health_s=HEALTH_POLL_S),
                   stage_limit_s=STAGE_LIMIT_S, memory_point_boottime_s=MEM_POINT_BOOTTIME_S, operator_note=self.a.note,
                   expected_mode=self.a.mode, off_wait_s=OFF_WAIT_S, expected_vram_mib=self.a.vram_mib)
        (self.dir / "environment.json").write_text(json.dumps(env, indent=1), encoding="utf-8")
        self.marks()
        try:
            for stage in (self.wait_tcp22, self.wait_ssh):
                if stage() is None:
                    return
            self.open_channels()
            if self.wait_health() is None:
                return
            self.requests_stage()
            if self.remote:
                self.memory_point()
                self.capture()
        except Exception as e:  # keep the attempt: an exception is a recorded failure, never a silent retry
            self.fail("exception", error=f"{type(e).__name__}: {e}")
            try:
                if self.remote:
                    self.capture()
            except Exception:
                pass
        finally:
            self.row("recorder_end", ns(), failed_stage=self.failed_stage,
                     success=self.failed_stage is None and self.first_correct_from_first_request())
            for x in (self.tunnel, self.remote):
                if x:
                    x.close()
            print("\nDONE. The console may now be used.")
            if not self.a.no_prompt:
                rep = {}
                rep["exploit_attempts"] = input("How many exploit attempts did this boot take (including the one that worked)? ").strip()
                rep["payload_sends"] = input("How many times was the Linux payload sent? ").strip()
                rep["missed_or_late_marks"] = input("Any missed or late Enter mark? (blank = none) ").strip() or None
                rep["notes"] = input("Anything else unusual? (blank = none) ").strip() or None
                self.timeline.write(dict(recorder=RECORDER_VERSION, run=self.a.run, attempt=self.a.attempt,
                                         stage="operator_report", t_utc=utc_now(), t_from_t0_ms=None, **rep))
                print("Report saved.")

    def first_correct_from_first_request(self):
        for ln in (self.dir / "timeline.jsonl").read_text(encoding="utf-8").splitlines():
            r = json.loads(ln)
            if r["stage"] == "first_correct_client_response":
                return r.get("from_request") == "client_first"
        return False


# ---------------------------------------------------------------- preflight / shutdown
MODE_TARGET = {"graphical": "graphical.target", "headless": "multi-user.target"}
PREFLIGHT = {
    "boot_id_uptime": "cat /proc/sys/kernel/random/boot_id /proc/uptime",
    "root_disk": ROOT_DISK_CMD,
    "vram_total_bytes": "cat /sys/class/drm/card0/device/mem_info_vram_total",
    "default_target": "systemctl get-default",
    "sddm_enabled": "systemctl is-enabled sddm",
    "service_enabled": "systemctl is-enabled ps4-llm ps4-ready",
    "autologin": "cat /etc/sddm.conf.d/autologin.conf",
    "other_ssh_sessions": "pgrep -c sshd-session",
    "drkonqi": "pgrep -a drkonqi || echo none",
    "config_sha256": "sha256sum " + " ".join(CONSOLE_FILES),
}


def cmd_preflight(a, quiet=False):
    cfg = load_config(a.config)
    r = Remote(cfg)
    try:
        res = {k: r.run(c).strip() for k, c in PREFLIGHT.items()}
    finally:
        r.close()
    vram_now = int(res["vram_total_bytes"]) // (1 << 20) if res["vram_total_bytes"].isdigit() else None
    checks = {
        "root / resolves to the clone: psxitarch ext4 on ST9500325AS, usb, 500107862016 B": verify_root_disk(res["root_disk"])["ok"],
        f"running boot's graphics reservation is a known configuration {KNOWN_VRAM_MIB} MiB (now {vram_now} MiB)":
            vram_now in KNOWN_VRAM_MIB,
        f"default target {MODE_TARGET[a.mode]}": res["default_target"] == MODE_TARGET[a.mode],
        "sddm enabled": res["sddm_enabled"] == "enabled",
        "autologin abc/plasma": "User=abc" in res["autologin"] and "Session=plasma" in res["autologin"],
        "ps4-llm and ps4-ready enabled": res["service_enabled"].split() == ["enabled", "enabled"],
    }
    warn = {}
    if a.expect_hashes:
        exp = json.loads(pathlib.Path(a.expect_hashes).read_text(encoding="utf-8"))
        got = {ln.split()[1]: ln.split()[0] for ln in res["config_sha256"].splitlines() if len(ln.split()) == 2}
        home = "/home/abc/"
        for f, h in exp.items():
            same = got.get(f.replace("~/", home)) == h
            if f.startswith("~/.config/"):  # KDE rewrites its own user config (Run A deviation 5): recorded, not gating
                warn[f"sha256 unchanged (KDE-owned, warning only): {f}"] = same
            else:
                checks[f"sha256 unchanged: {f}"] = same
    row = dict(event="preflight", recorder=RECORDER_VERSION, mode=a.mode, t_utc=utc_now(), results=res, checks=checks,
               warnings=warn, root_disk=verify_root_disk(res["root_disk"]), all_ok=all(checks.values()))
    if a.out:
        Rows(pathlib.Path(a.out) / "preflight.jsonl").write(row)
    if not quiet:
        for k, v in checks.items():
            print(("OK   " if v else "FAIL ") + k)
        for k, v in warn.items():
            print(("OK   " if v else "WARN ") + k)
    return row


def cmd_shutdown(a):
    row = cmd_preflight(a)
    if not row["all_ok"]:
        raise SystemExit("preflight failed; not shutting down")
    cfg = load_config(a.config)
    subprocess.run(ssh_base(cfg) + [cfg["ssh_target"], "sudo -n systemctl poweroff"], stdin=subprocess.DEVNULL)
    host = host_of(cfg)
    t = time.time()
    while time.time() - t < 120:
        if not tcp_open(host):
            print("Console port 22 closed. Wait for the console to power off fully before the cold start.")
            return
        time.sleep(1)
    print("WARNING: port 22 still open after 120 s")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["preflight", "shutdown", "record", "smoke"])
    ap.add_argument("--config", required=True)
    ap.add_argument("--out")
    ap.add_argument("--run", default="A")
    ap.add_argument("--attempt", type=int, default=0)
    ap.add_argument("--note", help="free-text operator note stored with the attempt")
    ap.add_argument("--mode", choices=["graphical", "headless"], required=True,
                    help="expected boot mode: graphical (Run A) or headless (Run B); checked in preflight and capture")
    ap.add_argument("--vram-mib", type=int, choices=KNOWN_VRAM_MIB, default=1024,
                    help="expected graphics reservation of the recorded boot (Run A/B 1024, Run C 256); checked in the capture")
    ap.add_argument("--expect-hashes", help="JSON {path: sha256} the console files must still match")
    a = ap.parse_args()
    if a.command in ("record", "smoke"):
        if not a.out:
            ap.error("--out is required")
        a.no_prompt = a.command == "smoke"
        Recorder(a).run()
    elif a.command == "preflight":
        cmd_preflight(a)
    else:
        cmd_shutdown(a)
