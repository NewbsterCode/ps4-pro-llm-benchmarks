# Belize serial-flash (sflash) controller — register map

Recovered by static RE of the decrypted running kernel (Tier 1). All offline, local-only.

## Provenance

- Source image: `kernel-dumper/dumps/kernel.bin`
  (42 MiB),
  our own read-only GoldHEN kernel dump of CUH-7215B B01 / FW 10.50 (Belize 2, CXD90046).
- Tool: Ghidra 12.1.4, raw x86-64 load at ASLR base `0xFFFFFFFF974C0000`
  (project `ghidra-proj/KernelRE`; scripts `ghidra-scripts/Dump*.java`). Ghidra 12 Python
  needs PyGhidra, so the headless post-scripts are Java.
- Driver: **`aeolia_sflash`** PCI driver (device desc "Belize Serial Flash I/F").
  Sony source paths from debug strings:
  - `sys/dev/scesb/sflash/sflash.c`      (generic bio / dev-node layer)
  - `sys/dev/scesb/sflash/sflash_mvl.c`  (**Marvell** controller — Aeolia/Belize variant; ours)
  - `sys/dev/scesb/sflash/sflash_mtk.c`  (MediaTek controller — `baikal_sflash`, later APUs)
- Driver code region (this boot's slide): `0xFFFFFFFF975BB000 – 0x975BE000`.
  Key functions: `probe @0x975BB910`, `attach @0x975BBAC0`, IRQ handler `@0x975BC200`,
  per-vendor enter-read `FUN_975BC2E0`, WREN/status helper `FUN_975BCAB0`,
  `sflash_hrt_start FUN_975BCC20`, `sflash_read_dma FUN_975BCFC0` → core `FUN_975BDA40`.

## PCI identity (for finding the device on another OS)

`probe` matches **vendor `0x104D` (Sony)**, device **`0x90CC`** or **`0x90A1`**, a revision
check (`== 4`) and a class field (`dev+0x120 == 0xB`). Two desc variants:
`0x97C4A734` and `0x97C4A74C` ("Belize Serial Flash I/F").

## MMIO access pattern

Every register access goes through the softc and a FreeBSD `struct resource`:

```
softc   = *(device + 0x88)                 // FUN_977A7730
res     = *(softc + 0x38)                  // struct resource*  (the southbridge aperture)
base    = *(res + 0x10)                    // r_bushandle = mapped MMIO base (KVA)
is_port = (*(res + 0x8) != 0)              // r_bustag: !=0 => port I/O (in/out), ==0 => MMIO
reg(off) = base + off                      // 32-bit accesses
```

**The resource is NOT a per-device PCI BAR allocated with a RID.** `attach` fills `softc+0x38`
from `FUN_9771B050()`, which returns `*(DAT_ffffffff99712c90 + 0x10)` — a **global Belize
southbridge object**. So the sflash registers live in a **fixed southbridge MMIO aperture**
shared by every "Belize *" device (ICC, HPET, timer, UART, GBE, SATA, sflash, …); the
`0xC2000`/`0xC3000` offsets below are offsets **within that aperture**.

### Physical base (resolved from the live console via PS4-Linux)

The aperture's physical address is assigned at PCI enumeration; the heap object
`DAT_99712c90` points to lives outside our 42 MiB image, so it is not recoverable from the
dump alone. Read instead from the running system — our console booted to Arch Linux
(fail0verflow `aeolia_pcie` driver), `2026-12-18`:

```
lspci: 0000:00:14.4 [104d:90cc] "Belize PCI Express Glue and Miscellaneous Devices"
       (dmesg: "southbridge: Belize A1 [104d:90cc]")
BARs of 00:14.4:  BAR0 0xd0000000 (1 MiB)   BAR2 0xd0100000 (32 KiB)   BAR4 0xd0200000 (2 MiB)
/proc/iomem children:  apcie.chipid @ 0xd0101000 (BAR2+0x1000)
                       apcie.icc    @ 0xd0384000 (BAR4+0x184000)
                       apcie.glue   @ 0xd03c8000 (BAR4+0x1C8000)
```

**The sflash aperture is BAR4 → physical base `0xd0200000`.** Evidence: BAR4 is the peripheral
register aperture (icc/glue live there); only BAR4 decodes the companion `0xC3000` subsystem
block (reads `0x0`), while BAR0 floats (`0xFF`); and Orbis uses one aperture for both `0xC2000`
and `0xC3000`. The `0xC2000` block reads `0xFFFFFFFF` under Linux because it is **clock-gated**
(the `aeolia_pcie` driver never powers it; Orbis `attach` enables it via `0xC3004=1` then waits
`0xC3000 & 7 == 4`). Reads were confirmed to hit real hardware (the glue block returned real
data, not `0xFF`).

So: `reg_phys = 0xd0200000 + 0xC2000 + off` →

| Register | Phys addr |
|---|---|
| sflash window base | `0xd02C2000` |
| `CMD_PARAM` `+0x04` | `0xd02C2004` |
| `CMD` (opcode\|GO) `+0x08` | `0xd02C2008` |
| `DATA_IN` `+0x20` | `0xd02C2020` |
| `MODE`/`MODE2` `+0x28`/`+0x2C` | `0xd02C2028` / `0xd02C202C` |
| `ENABLE` `+0x30` | `0xd02C2030` |
| `IRQ_EN`/`IRQ_STAT` `+0x38`/`+0x3C` | `0xd02C2038` / `0xd02C203C` |
| `STATUS` `+0x40` | `0xd02C2040` |
| `SUBSYS_STAT`/`CTRL` | `0xd02C3000` / `0xd02C3004` |

Caveats for a reader: (1) these addresses are from this boot's PCI enumeration — re-read the
BAR, do not hardcode; (2) `aeolia_pcie` claims BAR4 regions, so a `/dev/mem` reader must map the
PCI `resourceN` (or unbind) and must run the enable+MODE sequence first, since the block is
gated at rest.

## Register map (aperture offset)

| Offset   | Name (inferred)   | Access | Notes |
|----------|-------------------|--------|-------|
| `0xC2004`| `CMD_PARAM`/addr  | W/RW   | address + length + mode bits. Values: `(st>>16)\|0x40`, `((st>>16)<<8)\|(x>>16)\|0x200`, `0x2`. |
| `0xC2008`| `CMD` / trigger   | W      | **bit31 = GO**; **low byte = SPI NOR opcode**. Seen: `0x9F` RDID, `0x05` RDSR, `0x01` WRSR, `0x06` WREN, `0x4001` (exec). |
| `0xC2020`| `DATA_IN`         | R      | readback / command result (e.g. the RDID byte read in `attach`). |
| `0xC2028`| `MODE`/control    | RMW    | byte fields: `[15:8]`←`0x03`/`0x6b`; `[23:16]`←`0x05`/`0x35`; `[31:24]`←opcode stage (`0x9f` in attach RDID). |
| `0xC202C`| `MODE2`/control   | RMW    | `[15:8]`←`0x06`; `[7:0]`←`0x02`; `[31:24]`←`0x20`. |
| `0xC2030`| `ENABLE`/kick     | RMW    | `[7:0]`←`1`/`0x31`. bit0 = enable. |
| `0xC2038`| `IRQ_ENABLE`/mask | W      | `attach` writes `0x7F0000` to enable. |
| `0xC203C`| `IRQ_STATUS`/ack  | R/W0   | IRQ handler reads then writes `0`; bit0 = op complete (wakeup), bit1 = error. |
| `0xC2040`| `STATUS`          | R      | **bit0 = BUSY/WIP** (`wait_busy_wip`), bit17 (`0x20000`) / bit22 (`0x400000`) error. `[31:16]` = readback fed into `CMD_PARAM`. |
| `0xC3000`| `SUBSYS_STAT`     | R      | poll `& 7 == 4` (ready state). |
| `0xC3004`| `SUBSYS_CTRL`     | W      | write `1` = start/reset, `0` = stop (subsystem/clock enable). `attach` pulses it at init. |

### Typical read sequence (`sflash_read_dma` → `FUN_975BDA40` → `FUN_975BC2E0`)
1. Stash op in softc shadow: `+0x60`=flash addr, `+0x68`=dst buf, `+0x70`=sub-page offset
   (`addr & 0x3FFF`; DMA aligns to **0x4000 / 16 KiB**), `+0x78`=length.
2. `FUN_975BC2E0` — per-vendor enter-read: program `MODE`, issue `CMD` (opcode), poll
   `STATUS.bit0`; set `ENABLE`/`CMD_PARAM`; issue exec `CMD`, poll; bail on error bits.
3. Kick DMA (`FUN_976A5E10` = bus_dma load + start), wait `softc+0x80 == 0`.
4. Finalize: `MODE[15:8]`←`0x03`, restore `MODE[15:8]`←`0x6b`.

## Flash-chip dispatch

`FUN_975BC2E0` (and `attach`'s RDID result) branch on `*(char*)(softc + 0x8c)` = the SPI NOR
**JEDEC manufacturer ID** read at attach from `DATA_IN`:

| softc+0x8c | JEDEC mfr | Vendor           |
|------------|-----------|------------------|
| `0xC2`     | `0xC2`    | Macronix         |
| `0xEF`     | `0xEF`    | Winbond          |
| `0x01`     | `0x01`    | Spansion/Cypress |

An unknown ID hits an assert/panic path. (Our console's actual ID is whatever was read into
`softc+0x8c` / global `0x99070C98` at boot — read it from a live dump if needed.)

## softc field map (partial)

| softc off | meaning |
|-----------|---------|
| `+0x00`   | back-pointer to `device_t` |
| `+0x38`   | `struct resource*` = Belize southbridge aperture (→ `+0x10` bushandle, `+0x8` bustag) |
| `+0x40`   | IRQ resource (`bus_alloc_resource` type=1) |
| `+0x48`   | interrupt cookie (`bus_setup_intr`, handler `0x975BC200`, flags `0x210`) |
| `+0x50`   | bus_dma tag (`bus_dma_tag_create`: maxsz `0x2000000`, nseg `0x10`) |
| `+0x58`   | DMA map |
| `+0x60`   | flash source address of current op |
| `+0x68`   | destination buffer pointer |
| `+0x70`   | sub-page offset (`addr & 0x3FFF`) |
| `+0x78`   | transfer length |
| `+0x80`   | completion status (0 = done OK) |
| `+0x88`   | softc back-pointer (returned by `FUN_977A7730`) |
| `+0x8c`   | SPI NOR JEDEC manufacturer ID (dispatch key; mirror at global `0x99070C98`) |
| `+0x90`   | error/abort flag (cleared in IRQ on bit1) |
| `+0xb8`   | HRT (high-res timer) callout state (`sflash_hrt_*`) |
| `+0xe8..0x110` | callout: fn ptr `+0xe8`, arg `+0xf0`, active `+0xf8`, deadline `+0x108`, mode `+0x110` |

## Live no-reboot reader attempt (PS4-Linux, 2026-12-18)

Tool: `nor-reader-linux/sflash_probe.py` (mmaps BAR4 `resource4`; read-only to flash — only
`0x9F`/`0x03`; restores the gated state). Results on the running console:

- **Works:** aperture access; subsystem enable (`SUB_CTRL=1` → `SUB_STAT & 7 == 4`); the `CMD`
  GO bit auto-clears (command is consumed). Confirms the register map + physical base.
- **Does NOT work:** every command leaves `STATUS = 0x00020000` set and `DATA_IN` stuck at
  `0x00000001` regardless of address/opcode — i.e. the controller is **not completing transfers
  to the SPI flash**. No valid RDID, no array read. (`0x01` is a stuck readout, not a real mfr ID.)
- **More register semantics learned** (from the WRITE path `FUN_975BD0C0` — opcode `0x02` Page
  Program; **do not use**): `0xC2000` = flash **address** register; `0xC2004` = **data** register;
  `CMD` byte layout `0x80`(GO) `0x10`(1 data unit) `dir`(`0x01`=write/`0x00`=read) `opcode`.

**Blocker — identified (2026-12-18, NOT ICC arbitration):** array reads are **DMA-only**. A bare
PIO `0x03` command does nothing because the data path is the DMA engine. The sflash path contains
**no ICC/EMC call** — ICC here is the separate `icc_nvs` device (`sys/dev/scesb/icc/icc_nvs.c`),
an EMC-mediated NVS interface, unrelated to the direct `aeolia_sflash` controller. RDID returning
`0x01` (not `0xFF`) is consistent with the flash responding, i.e. no arbitration gate.

### DMA read recipe (from `read_dma_callback` `FUN_975BDBB0`, channel "sfldma")

Called by `FUN_975BDA40` → `FUN_976A5E10` (= `bus_dmamap_load` wrapper) with a scatter-gather
segment list; per segment it programs:

| Register | Value | Meaning |
|---|---|---|
| `0xC203C` | `0` | clear IRQ status |
| `0xC2038` | `0x7D0000` | IRQ enable (DMA) |
| `0xC2000` | flash addr | source offset in flash (16 KiB-aligned base) |
| **`0xC2044`** | **dest phys** | DMA destination **physical/bus address** (seg.ds_addr + offset) |
| **`0xC2048`** | **len \| 0x80000000** | transfer length with GO/valid bit31 |
| `0xC2008` | **`0x82100103`** | CMD: opcode `0x03` READ, DMA mode (`0x82` GO+mode, byte1 `0x10`) |

then waits on the `sfldma` interrupt (→ `softc+0x80` = status, `0x23` = a specific error).
`FUN_975BDA40` also calls the per-vendor `FUN_975BC2E0` (MODE/enter-read prep) before the DMA,
and finalizes `MODE[15:8] ← 0x03` after.

### Feasibility of a no-reboot DMA reader

Feasible in principle, but gated by a **32-bit DMA address constraint** discovered live
(2026-12-18). The DMA dest register `0xC2044` takes only the **low 32 bits** of `seg.ds_addr`
(the callback never writes the high dword), so the engine can DMA **only to physical < 4 GiB**;
Orbis satisfies this via its `bus_dma` lowaddr constraint (bounce buffers for high memory).

On this PS4-Linux box (`7.1.7-Strawberry-FullLTO`, 7 GiB) the RAM layout (`/proc/iomem`) is
low `0–~2 GiB` + a gap + the bulk at **`0x140000000–0x27effffff` (5–10.7 GiB)**. Userspace
allocations (normal pages AND runtime hugepages) all come from the high zone → **0 pages < 4 GiB**,
so no userspace buffer is ever a valid DMA target. The DMA32 zone has ~1.9 GiB free but the kernel
only hands it out to in-kernel `dma_alloc_coherent(GFP_DMA32)`.

**RESULT (2026-12-18): the no-reboot DMA reader WORKS, full-chip validated.** Via path 2
(zone-exhaustion) it read all **32 MiB** over live hardware in 2.0 s (16 × 2 MiB DMAs through a
24 MiB DMA32 run) → full/low-16 MiB/high-16 MiB sha256 all **bit-for-bit identical** to
`nor-dumper/dumps/sflash0.bin` (FULL `39c97d79…`). High offsets (>16 MiB) read correctly too, so
the controller handles 4-byte addressing transparently. The initial `0x4000`@0 check gave sha256
`3fceec38…` (first bytes `SONY COMPUTER ENTERTAINMENT INC.`).
Working register state: `MODE=0x03056B00`, `MODE2=0x20600602`, `CMD=0x82100103`, `STATUS=0x20000`.
The read-enable prep is the Spansion (mfr `0x01`) path of `FUN_975BC2E0` **restricted to its
bit17-set branch** (`MODE[23:16]=0x35` → RDSR `0x05` → `MODE[23:16]=0x05` → `MODE[15:8]=0x6B`),
which skips the WREN/WRSR writes — so the reader stays strictly read-only. `IRQ_STAT` bit1 is a
benign flag here (data verified correct despite it). Tool: `nor-reader-linux/sflash_dma.py`.

Paths to a working reader (all no-reboot):
1. **Kernel module** (`dma_alloc_coherent`, 32-bit mask) — cleanest, but BLOCKED here: no
   kernel-headers/build tree for the custom FullLTO kernel, and `CONFIG_LTO_CLANG_FULL=y` makes
   out-of-tree modules impractical.
2. **Zone-exhaustion from userspace** — allocate+lock enough (~3.4 GiB) to fill the high zone so
   the allocator spills into DMA32, then grab a contiguous `<4 GiB` run, free the rest. Low OOM
   risk here (5.4 GiB free); protect with `oom_score_adj=1000`. No module needed.
3. Reboot with a `memmap=` reservation in low RAM — defeats "no-reboot".

**Safety for any path:** the controller DMAs to the physical address in `0xC2044`; a wrong address
corrupts kernel RAM. The reader (`sflash_dma.py`) enforces: dest inside a verified physically-
contiguous `<4 GiB` run, transfer ≤ run length, re-verify PFNs unchanged across the DMA (migration
guard; also set `vm.compact_unevictable_allowed=0`), and validate a small read against
`nor-dumper/dumps/sflash0.bin` (sha256 `3fceec38…` for `[0:0x4000]`) before any full dump.
Since a verified 32 MiB dump already exists, the reader is optional — convenience/repeatability.

## Open items

- **Aperture physical base** — runtime PCI value (see "Physical base" above); read from the
  live Belize southbridge BAR on whatever OS runs the reader.
- Non-DMA `sflash_read` PIO path (`~0x975BD5A4`, undisassembled method-table gap) — small /
  unaligned reads; same `CMD`/`STATUS`/`DATA_IN` registers expected.
- `CMD_PARAM` (0xC2004) bitfield split (address vs length vs mode) — confirm against an
  erase/program op (`FUN_975BD0C0` / `FUN_975BDED0`).
