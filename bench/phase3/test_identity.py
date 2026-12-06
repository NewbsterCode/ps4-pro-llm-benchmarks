"""Offline tests for boot_recorder's root-disk, boot-mode (1.0.1) and graphics-reservation (1.0.2) checks (standard library only).

    python bench/phase3/test_identity.py

The sdb fixture is the console's real `findmnt` + `lsblk -J -b` output (2026-12-06, the Run A attempt 3 boot,
where the clone enumerated as sdb), with serial numbers and UUIDs redacted before committing (the original
is kept outside Git). The sda case swaps the two disks' kernel names in that same tree, which is the
enumeration seen in the Run A attempt 2 boot; the rejection cases alter one fact at a time.
"""
import copy
import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from boot_recorder import verify_mode, verify_reservation, verify_root_disk  # noqa: E402

LIVE = (HERE / "fixtures/root-disk-clone-as-sdb.txt").read_text(encoding="utf-8")
SRC, JS = LIVE.strip().split("\n", 1)
TREE = json.loads(JS)


def text(src, tree):
    return src + "\n" + json.dumps(tree)


def renamed(tree, mapping):
    """Rename disks (and their partitions/pknames) as the kernel would on another boot."""
    t = copy.deepcopy(tree)
    for d in t["blockdevices"]:
        old = d["name"]
        if old in mapping:
            new = mapping[old]
            d["name"] = new
            for c in d.get("children") or []:
                c["name"] = new + c["name"][len(old):]
                c["pkname"] = new
    return t


def disk(tree, model):
    return next(d for d in tree["blockdevices"] if (d.get("model") or "").strip() == model)


def main():
    results = []

    def case(name, src, tree, expect_ok, expect_parent=None, must_mention=None):
        r = verify_root_disk(text(src, tree))
        ok = r["ok"] == expect_ok and (expect_parent is None or r["parent"] == expect_parent) and \
            (must_mention is None or any(must_mention in x for x in r["reasons"]))
        results.append((name, ok, r))

    # accepted: clone as sdb (live) and as sda (names swapped, as in Run A attempt 2)
    case("clone enumerated as sdb (live fixture)", "/dev/sdb2", TREE, True, "/dev/sdb")
    swapped = renamed(TREE, {"sda": "sdb", "sdb": "sda"})
    case("clone enumerated as sda (names swapped)", "/dev/sda2", swapped, True, "/dev/sda")

    # rejected: wrong parent. / reported on a partition of the internal SATA disk that carries the same label
    wrong = copy.deepcopy(TREE)
    internal = disk(wrong, "ST2000LX001-1RG174")
    internal["children"][1].update(label="psxitarch", fstype="ext4")  # sda3 made to look like the root fs
    case("wrong parent: psxitarch ext4 on the internal SATA disk", "/dev/sda3", wrong, False, "/dev/sda", "model")
    case("wrong parent after swap: / on the internal disk named sdb", "/dev/sdb3",
         renamed(wrong, {"sda": "sdb", "sdb": "sda"}), False, "/dev/sdb", "tran")

    # rejected: one fact changed at a time
    for field, value, mention in [("size", 500107862016 - 512, "size"), ("tran", "sata", "tran"),
                                  ("model", "ST9500325AS-X", "model")]:
        t = copy.deepcopy(TREE)
        disk(t, "ST9500325AS")[field] = value
        case(f"clone disk {field} changed", "/dev/sdb2", t, False, None, mention)
    t = copy.deepcopy(TREE)
    disk(t, "ST9500325AS")["children"][1]["label"] = "otherroot"
    case("root partition label changed", "/dev/sdb2", t, False, None, "label")
    t = copy.deepcopy(TREE)
    disk(t, "ST9500325AS")["children"][1]["fstype"] = "btrfs"
    case("root partition fstype changed", "/dev/sdb2", t, False, None, "fstype")
    case("root source not in tree", "/dev/sdc1", TREE, False, None, "not a partition")
    case("unparseable output", "/dev/sdb2", {"oops": []}, False, None, "unparseable")

    # boot-mode checks
    head = ("UNIT ps4-llm.service active 26763396 success\nUNIT ps4-ready.service inactive 26776488 success\n"
            'PROBE {"result": "ok"}\n')
    headless = "multi-user.target\nUNIT sddm.service inactive 0 success\nUNIT graphical.target inactive 0 \n" + head + \
        "".join(f"PROC {p} 0\n" for p in ["sddm", "Xorg", "Xwayland", "kwin_wayland", "plasmashell"])
    gui = "graphical.target\nUNIT sddm.service active 30024934 success\nUNIT graphical.target active 30426388 \n" + head + \
        "PROC sddm 1\nPROC Xorg 1\nPROC plasmashell 1\n"
    for name, txt, mode, want in [("headless boot accepted as headless", headless, "headless", True),
                                  ("graphical boot rejected as headless", gui, "headless", False),
                                  ("graphical boot accepted as graphical", gui, "graphical", True),
                                  ("headless boot with failed probe rejected", headless.replace('"ok"', '"timeout"'), "headless", False),
                                  ("headless boot with ps4-llm failed rejected",
                                   headless.replace("ps4-llm.service active", "ps4-llm.service failed"), "headless", False)]:
        r = verify_mode(txt, mode)
        results.append((name, r["ok"] == want, r))

    # graphics-reservation checks (recorder 1.0.2). The 1024 fixture is the console's real RESERVATION_CMD output
    # (2026-12-06, Run B attempt 4 boot); the 256 case is synthesized from it by changing only the reservation figures.
    r1024 = (HERE / "fixtures/reservation-1024-live.txt").read_text(encoding="utf-8")
    lines = r1024.splitlines()
    to256 = lines[:]
    to256[0] = to256[1] = str(256 << 20)
    to256 = ("\n".join(to256)
             .replace("VRAM: 1024M 0x0000000F00000000 - 0x0000000F3FFFFFFF (1024M used)",
                      "VRAM: 256M 0x0000000F00000000 - 0x0000000F0FFFFFFF (256M used)")
             .replace("Detected VRAM RAM=1024M, BAR=1024M", "Detected VRAM RAM=256M, BAR=256M")
             .replace("1024M of VRAM memory ready", "256M of VRAM memory ready"))
    mixed = r1024.replace(str(1 << 30), str(256 << 20), 2)  # sysfs says 256, kernel log says 1024
    limited = "\n".join(lines[:4] + ["256"] + lines[5:])  # a driver-side vramlimit of 256
    cmd_vram = "\n".join(lines[:7] + [lines[7] + " amdgpu.vramlimit=256"] + lines[8:])
    for name, txt, mib, want in [("live 1024 boot accepted as 1024", r1024, 1024, True),
                                 ("live 1024 boot rejected as 256", r1024, 256, False),
                                 ("256 boot accepted as 256", to256, 256, True),
                                 ("256 boot rejected as 1024", to256, 1024, False),
                                 ("sysfs 256 but kernel log 1024 rejected", mixed, 256, False),
                                 ("driver-side vramlimit rejected", limited, 1024, False),
                                 ("vram option on kernel cmdline rejected", cmd_vram, 1024, False),
                                 ("unparseable reservation output rejected", "garbage", 256, False)]:
        r = verify_reservation(txt, mib)
        results.append((name, r["ok"] == want, r))

    bad = 0
    for name, ok, r in results:
        print(("PASS " if ok else "FAIL ") + name)
        if not ok:
            bad += 1
            print("     ", json.dumps(r)[:400])
    print(f"{len(results) - bad}/{len(results)} passed")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
