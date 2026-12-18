# PS4 Research Resources

A maintained list of websites, repositories and wikis useful for this project
(cold-boot / secure-boot reverse engineering, the `firmware-re` decompiler
pipeline, and Linux-on-PS4). Update it as new material is found.

**Relevance key** — rated against *our* goals, not general PS4 modding:
🟢 directly relevant · 🟡 useful context / supporting · 🔴 tangential or not relevant.

Reviewed and annotated 2026-12-18.

> **Scope note.** Most of these tools operate on the **southbridge (EMC/EAP),
> syscon, and storage** layers — which the scene can already dump, decrypt and
> patch. They do **not** break the **main-APU secure boot** (SAMU BootROM →
> Secure Loader → signed Orbis kernel), which is the barrier to cold-booting
> Linux on the APU (see `../../private/firmware-re/ACQUISITION.md` and the Phase 3
> feasibility memo). Keep that line in mind when judging "relevance": a tool can be
> very useful for understanding the boot *periphery* without moving the actual wall.

---

## Bundled tool — PS4 WeeTools PRO v1.1.5  🟢

`ps4-wee-tools-pro-v1.1.5/` (in this folder). Closed-source Windows app
(`ps4-wee-tools-pro.exe`, ~17 MB, donationware by andy-man) for working with PS4
**NOR (sflash) and syscon dumps**. PRO adds Syscon Rebuilder, PUP decrypt/unpacker,
and a Stock Syscon flasher over the free version.

- **NOR tool:** parse a dump (MD5, SKU, region, serials, **Southbridge**, Board ID,
  **EMC version**, Torus/WiFi, MAC, **HDD + FW version**); toggle boot/safe/update/
  kiosk flags; extract/rebuild partitions; **recover HDD EAP keys → `keys.bin`**;
  EMC CFW for Aeolia/**Belize**; southbridge & Torus patchers; downgrade by slot switch.
- **Syscon tool:** info, patchable check, debug-flag toggle, SNVS/NVS viewers,
  auto/manual SNVS patch, factory reset, FW recovery.
- **Common:** UART terminal, **SPIway** NOR flasher, **RL78flash** stock syscon
  flasher, syscon r/w (Abkarino/EgyCnq, DarkNESmonk), 2BLS pack/unpack,
  **decrypted-PUP unpacker**, EMC errlog reader.
- Bundles hardware assets: `assets/hw/` (mobo pinouts, SPIway, syscon flasher/reader
  wiring) and `assets/bin/rl78flash`; shell scripts in `shell/win` and `shell/linux`.
- `fws/README.md` is itself a strong reference (EMC = Marvell ARM Cortex-M3 running
  FreeBSD; EAP = Marvell PJ4C ARMv7 Cortex-A8 FreeBSD 9; **syscon codename Colwick**;
  Torus module table). The actual firmware DB (zecoxao's `eap/emc/torus` `.2bls`
  collection) is fetched by the app, not shipped here.

**Relevance:** the practical companion to the hardware-dump step in our acquisition
map — it reads/validates NOR dumps, pulls **HDD EAP keys** (storage decryption), and
decrypts/patches **EMC/EAP (incl. Belize)** firmware. Does **not** touch the SAMU/APU
secure-boot chain. Current to FW 14.00 (v1.1.5), so it knows our 10.50 unit.
**Caution:** closed-source binary — not yet executed or vetted here; run only on
copies of dumps, ideally isolated, after you trust it.

---

## Original list (annotated)

### 🟢 https://github.com/andy-man/ps4-wee-tools/wiki
Documentation hub for the WeeTools app above (the free version shares the engine).
Covers NOR/syscon dump workflows, flashing hardware (SPIway, RL78flash) and feature
reference. **Relevance:** operating manual for our dump/analysis workbench.

### 🟡 https://www.psdevwiki.com/ps4/Mounting_HDD_in_Linux
How to mount a PS4 internal drive on a Linux PC (partition layout, FreeBSD UFS/PFS).
**Relevance:** storage-side exploration and the Linux-on-PS4 angle; useful alongside
the HDD-EAP-key recovery, but peripheral to secure-boot RE.

### 🟢 https://github.com/andy-man/ps4-wee-tools/wiki/sFlash-tools
NOR-dump feature docs: info extraction, flag edits, partition extract/build, EAP key
recovery. **Relevance:** direct how-to for reading what's in a NOR dump.

### 🟢 https://github.com/andy-man/ps4-wee-tools/wiki/Advanced-sFlash-tools
Advanced NOR operations: southbridge patcher, legit CoreOS patch, downgrade/slot
switch, **EMC CFW**, entropy/validation, partition recovery. **Relevance:** shows
exactly how the southbridge layer is manipulated — and, by contrast, where the APU
wall begins.

### 🟢 https://github.com/andy-man/ps4-wee-tools/wiki/Syscon-tools
Syscon dump/patch reference: SNVS/NVS, debug flag, factory reset, FW recovery,
flasher modes. **Relevance:** the one pre-APU processor we can analyze (RL78/Colwick,
why we installed the RL78 SLEIGH).

### 🟡 https://github.com/andy-man/ps4-wee-tools/wiki/Common-tools
Shared utilities: file browser, UART terminal, 2BLS pack/unpack, multi-file compare,
decrypted-PUP unpacker. **Relevance:** supporting tooling; the PUP unpacker ties into
firmware acquisition.

### 🟢 https://github.com/andy-man/ps4-pup-decrypt
Payload that decrypts Sony **PUP** update files using the console's own kernel/SAMU as
a decryption **oracle** (runs on a jailbroken console; the canonical implementation is
idc's `ps4-pup_decrypt`). Output is then unpacked (e.g. WeeTools / Zer0xFF unpacker).
Limits: needs a jailbreak, generally won't decrypt versions older than the installed
one. **Relevance:** a concrete, scene-standard way to obtain **decrypted firmware
modules** — exactly the kind of input GhidraOrbis needs. This is the "oracle-reachable"
path from our acquisition map in practice. (Grey area: Sony-owned firmware; analyze
from hardware you own, don't redistribute.)

### 🟢 https://github.com/andy-man/ps4-ic-fw
A collection of PS4 **IC firmware** — southbridge EAP/EMC, syscon, and Torus — organized
by processor / type / version+MD5 (provided by zecoxao; same DB WeeTools uses).
**Relevance:** a source of EAP/EMC/syscon firmware samples to study. Note states of
matter differ: **EAP core software is unsigned/unencrypted**; EMC/syscon images may need
the decrypt tooling below. None of this is the APU secure chain.

### 🟢 https://github.com/Al-Azif/ps4-cfw-toolkit
Tools to **decrypt/encrypt various PS4 firmware files**. **Relevance:** directly
addresses the "a dump is only ciphertext" problem for the **southbridge/firmware-file**
layer — i.e. turning some dumped blobs into analyzable code. (Does not provide
APU/SAMU boot-chain keys.)

### 🟡 https://github.com/Al-Azif/sdk
Fork of the open-source `ps4-payload-sdk` (stooged lineage) for building homebrew
**payloads** that run after a kernel exploit. **Relevance:** useful for building test
payloads and for the Linux-loader step; for building a *validation fSELF* to exercise
GhidraOrbis, the OpenOrbis toolchain is the better-matched option (see firmware-re notes).

### 🟡 https://github.com/Al-Azif/elfldr
ELF loader payload: after a kernel exploit, receives and runs homebrew **ELF** binaries
on the PS4 (GPLv3+). **Relevance:** this is the mechanism class that PS4-Linux loaders
use to launch from within Orbis post-jailbreak — relevant to *how* Linux gets started,
not to cold-boot.

### 🟡 https://github.com/Al-Azif/ps4-exploit-kpatches
Kernel patch set applied after an exploit (debug settings, fake-self, mount/syscall
patches) — i.e. the "jailbreak" step's patches. **Relevance:** relevant to the per-boot
jailbreak prerequisite. ⚠️ Likely tied to older firmware (5.05-era); **not applicable to
our 10.50 unit as-is** — treat as a pattern reference, not a drop-in.

---

## Added during 2026-12-18 review

High-value references surfaced from the bundled docs and verification searches:

### 🟢 https://www.psdevwiki.com/ps4/ (PS4 Dev Wiki — main index)
The top-level hub of the whole PS4 developer wiki (921 articles) and parent of nearly
every psdevwiki page cited here. **Relevance:** the best single index for PS4 internals
across all three tiers. High-value subpages for *our* work, read off the index:
- **Boot chain (Tier 3):** `Bootprocess`, `SBL`, `Secure Loader`, `Secure Kernel`,
  `Secure Modules`, `Kernel`, `Kernel Patches`, `SLB2`.
- **Keys/crypto:** `KeySlots`, `Keys`, `Fail Keys`, `Bruteforcing`, `Crypto / DRM`,
  `Digests`, `Magics`, `AES binaries`; plus `sealedkey / pfsSKKey`, `VTRM`.
- **Dumps:** `Flash-Main` (the main NOR / `sflash0`), `Flash-Bridge`, `Flash-Hub`, and
  each one's `/strings` and `/content` — i.e. actual dump references.
- **Bugs:** `Vulnerabilities`, `Bugs`, `WebKit Bugs`.
- **Firmware formats:** `PUP`, `SLB2`, `SELF - SPRX`, `PFS`, `Partitions`.
- **Our hardware (confirmed on the index):** Pro consoles `CUH-70xx/71xx/72xx` (our
  7215B is 72xx); Pro motherboards `NVA-001`, `NVB-003/004`, `NVG-001…004`; **syscon
  revisions `A00-COL … A06-COL2`** (confirms "Colwick"); southbridge APUs
  `CXD90025G/36G/42GG/46GG` (Belize family); **Serial Flash (Main NOR) =
  `MX25L25635FMI-10G`** and variants (matches our acquisition map), with the
  Communication Processor on its own `MX66L1G45GMI-10G`.
- **Flashing / Linux:** `JAISPI`, `SPIway`, `QSB` (NOR flashing); `Mounting HDD in
  Linux`; Fedora28 install notes. **SDKs:** `Open Orbis SDK`, `SCEI PS4 SDK`.
(Read in a normal browser — 403 to automated fetches.)

### 🟢 https://www.psdevwiki.com/ps4/Southbridge
Authoritative EMC/EAP southbridge reference (Aeolia/Belize/Baikal). **Relevance:**
primary doc for our unit's southbridge.

### 🟢 https://www.psdevwiki.com/ps4/Syscon_Hardware
Syscon (Colwick / Renesas RL78/G13) hardware reference, revisions and pinouts.
**Relevance:** backs the RL78 analysis path.

### 🟢 https://fail0verflow.com/blog/2018/ps4-aeolia/ · /ps4-syscon/ · /ps4-cec/
fail0verflow's "PS4 Aux Hax" series — the foundational RE writeups for Aeolia (1),
Syscon (2) and **Belize via CEC (4)**. **Relevance:** Aux Hax 4 targets our exact
southbridge family; the series is the best public teardown of the pre-APU hardware.

### 🟡 https://www.psdevwiki.com/ps4/PUP
PUP firmware-container format reference. **Relevance:** supports the pup-decrypt →
unpack → analyze workflow.

---

## Secure boot / SAMU — Tier 3 (added 2026-12-18)

> **Note:** psdevwiki blocks automated fetches (HTTP 403); these two pages were read
> 2026-12-18 via the browser (Claude in Chrome) from an open session, not scraped.

### 🟢 https://www.psdevwiki.com/ps4/AMD_SAMU
The page itself is a **one-paragraph stub**. Verbatim substance: *"AMD Secure
Asset/Access Management Unit (SAMU) is a separate processor that handles lots of the
encryption/decryption tasks on the PS4,"* must not be confused with the AMD **System
Management Unit** (thermal/power), and its **PS5 equivalent is the AMD PSP**. That is
all the page asserts — no architecture, key hierarchy, or command-interface detail.
**Relevance:** confirms SAMU = the APU crypto processor at the core of secure boot (our
**Tier 3 wall**) and names the PS5 analogue, but the real technical content lives in the
pages it links, not here. Follow those instead:
- **Secure Loader**, **Secure Kernel**, **Secure Modules**, **SBL**, **Bootprocess** —
  the actual boot-chain stages.
- **KeySlots**, **Keys**, **Fail Keys**, **Bruteforcing**, **Crypto / DRM**, **Digests**,
  **Magics** — the key/crypto surface (incl. the CCP keyring bruteforce; see below).
- **Vulnerabilities** / **Bugs** — known attack surface.
(The richer SAMU/CCP description in prior notes came from these linked pages + secondary
sources, not the AMD_SAMU page.)

### 🟢 https://www.psdevwiki.com/ps4/Vulnerabilities (and .../Bugs_&_Vulnerabilities)
Catalogue of PS4 bugs including the **SAMU CCP "keyring bruteforce"** (CTurt, found
Sep 2021, disclosed 2022-09-14 with flatz/balika011/theflow0): a missing HMAC length
check let an HMAC be issued with a <16-byte key, recovering SAMU key slots a byte at a
time. **Relevance / caveats for us:** (1) **fixed between FW 7.55 and 9.00 → patched on
our 10.50 unit**; (2) it yielded **storage/save keys (PFS/portability/VTRM), not the
boot-chain signing keys** cold-boot needs; (3) no reliable public exploit (CTurt noted
it wasn't practical as a brute-forcer). Net: the one documented SAMU crack neither
applies to 10.50 nor unlocks the boot chain — it reinforces that Tier 3 is closed for us.

### 🟡 https://cturt.github.io/ps4.html (Hacking the PS4 series)
CTurt's foundational PS4 security write-ups (kernel exploit chain, FreeBSD base, early
SAMU/CCP observations). **Relevance:** background on how code-exec footholds are reached
(the Tier 1 prerequisite) and early SAMU surface notes.

### 🟡 https://x.com/flat_z/status/1472243592815169546
flatz's original disclosure thread on the CCP/SAMU key-slot bruteforce. **Relevance:**
primary-source detail on the one documented SAMU key-extraction bug (see caveats above).

---

## Boot chain & flash internals — read 2026-12-18 (via browser)

Read directly off psdevwiki; the technical specifics below are captured here so the
doc is self-contained without re-opening the (403-to-fetch) wiki.

### 🟢 https://www.psdevwiki.com/ps4/Secure_Loader  (Tier 3 — the wall, in detail)
The **single most valuable page** for understanding the wall. The Secure Loader is the
**IPL running on the AMD SAMU** processor (codename **80000001**; loads Secure Kernel
`80010001` and Kernel `80010002`). Documents its exact on-flash format and crypto:
- magic `5E D7 9A 0B`, header 0x280, entry 0x100;
- `0x20`: **SHA-256 of the decrypted body**;
- `0x120`: **Revision Nonce** — past this point the body is **encrypted with two layers
  of AES-CBC**;
- `0x140`: MetaData (contains KeyRings) + **HMAC-SHA256** digest;
- `0x180`: **RSA-2048 header signature, verified against the RSA modulus held in SAMU
  BootROM**; plus an RSA footer signature over header+body.
- A Revision-Nonce table incl. one entry **"Present in Internal Pro 3.70"** (Pro-specific).
**Relevance:** this is precisely the crypto that must fall for a cold boot — per-stage
SHA-256 + double AES-CBC + RSA-2048 rooted in the immutable BootROM. Confirms, in format
detail, why Tier 3 is closed.

### 🟢 https://www.psdevwiki.com/ps4/Flash-Main  (Tier 2/3 — the NOR map)
Complete layout of the **main NOR** (`MX25L25635F`, size **0x2000000 / 32 MB**). Tells
us exactly where each component sits when we dump the chip:
- Segment 0 (plain): `0x4000` **emc_ipl** (+ slot b `0x64000`), `0xC4000` **eap_kbl**,
  `0x144000` torus (WiFi/BT) fw, `0x1C4000` **nvs**.
- **Segment 1 (XTS-encrypted):** `0x204000` **sam_ipl = the Secure Loader**, `0x280000`
  idata, `0x380000` **VTRM**, `0x3C0000` **secure kernel + secure modules** (+ slot b).
- Container = **SLB2**; encrypted bodies tagged `DEADBEEF CAFEBEBE`; MBR structs given.
- Console-info offsets: MAC `0x1C4021`, mobo S/N `0x1C8000`, console S/N `0x1C8030`,
  SKU `0x1C8040`, HDD info `0x1C9C00`, FW counter `0x1CA5D8`, FW version `0x1CA604`.
**Relevance:** the dump map for Tier 2 work and the proof that Tier 3 bits (sam_ipl,
secure kernel) sit inside an XTS-encrypted segment. Note the sample dump is for Aeolia
(`CXD90025G`); Belize offsets may differ in detail, but the structure is the reference.

### 🟡 https://www.psdevwiki.com/ps4/SLB2  (boot/PUP container format)
The **SLB2** container used for PUP and for flash partitions (EMC IPL etc.):
`SceSlb2Header` (magic `SLB2`, version, entryNum, sizeInSector) + `SceSlb2Entry`
(startSector, size, 32-char name). Lists open-source unpackers — flatz `pupunpack.py`,
`ps4tools` (hykem/harlequin/zecoxao forks), `PS4_AC1D_Flash-Tool`, `slb2tools`. Notes
OFW 7.55+ images carry extra data at 0x200–0x270 the console requires. **Relevance:**
the format + tooling to unpack `emc_ipl`/`eap_kbl` (Tier 2) out of a NOR dump or PUP.

### 🟡 https://www.psdevwiki.com/ps4/Bootprocess  (boot overview + logs)
Thin narrative over a long raw FreeBSD/Orbis cold-boot log (old Aeolia TestKit). Two
useful nuggets: (1) **boot integrity model** — OrbisOS files on NOR/HDD are hash-checked
and the **digests compared against values stored in Syscon SNVS**; some files are
**per-console personalized** (encrypted with per-console keys); (2) the **encrypted
partition layout** — `/system`, `/system_ex`, `/system_data`, `/user`, `/eap_user`,
`/update`, `/preinst(2)` are all `.crypt` mounts; first init is `mini-syscore.elf`.
**Relevance:** ties syscon (Tier 2) to boot verification and shows the on-disk crypto
partitioning. Log is illustrative, not specific to our 10.50/Belize unit.

## Keys, crypto surface & the decryption oracle — read 2026-12-18 (via browser)

### 🟢 https://www.psdevwiki.com/ps4/KeySlots  (the key hierarchy of the wall)
The SAMU keyslot table — the root of all PS4 crypto:
- **Slot 0 `KCA`** = per-console master key (128-bit) → derives all per-console keys.
- **Slot 1 `KGA`** = global static master key (256-bit) → derives all static keys
  (slot 2 `KRA` reserved/unused).
- **Slot 5** = Sflash **XTS** key (256-bit, per-console, derived from slot 0) →
  decrypts the per-console layer of NOR (the Segment-1 XTS from Flash-Main).
- **Slot 6** = Overenc **CBC IPL** key (per-console, from slot 0); **Slots 8/9/0xE** =
  IPL metadata/body keys; **0xA** = RSA-2048 IPL-validation key.
**Relevance:** explains precisely why a NOR dump is ciphertext — the XTS/CBC layers need
per-console keys derived from **KCA, which never leaves SAMU**. The whole key tree roots
in SAMU; that root is the Tier 3 wall.

### 🟢 https://www.psdevwiki.com/ps4/Keys  (big key catalogue — 175 KB)
Exhaustive catalogue of PS4 key material. Two facts that matter most to us:
- **Firmware pin:** System-Modules keyset table maps **keyset `0.14` → FW 10.50–10.70**
  (our unit); southbridge keysets indexed separately (idx 36 → `0x30000`, etc.).
- **Tier 2 confirmed for Belize:** a documented **"EMC IPL Cipher Key for Belize"**
  (plus Aeolia EMC/EAP cipher+hasher keys and the `eap_hdd_key` blob seeds) — concrete
  proof our southbridge's EMC IPL is scene-decryptable.
Also: portability EncDec keys (e.g. `0x20 SCE_EAP_HDD__KEY`, `0x54 pfs_sbl`), PKG
RSA-2048 keysets (incl. fake-package private keys), PFS keystone, VTRM, DS4, HDCP.
**Relevance:** the key inventory — and note what's **absent**: no plaintext KCA /
Sflash-XTS / IPL-body keys. The published keys stop exactly at the SAMU boundary, which
*is* the Tier 2 / Tier 3 line, visible in the data.

### 🟢 https://www.psdevwiki.com/ps4/SBL  (the decryption oracle, concretely)
The **SBL** ("Secure Block") kernel device exposes SAMU's crypto to the kernel via
**IOCTL** and hosts the **Secure Modules**: `pup_mgr` (verify/decrypt PUP),
**`auth_mgr_sm`** (verify/load SELF/PRX, NPDRM — the SELF-decrypt path),
`individual_data_mgr` (per-console data), `key_mgr` (PFS keys), `manu_mode_mgr`,
`sm_service` (loads the other SMs). Key line: *"Reading the raw Serial Flash can be done
by the **icc** IOCTL commands but obtaining **decrypted** content relies on **SBL**
IOCTL commands."* **Relevance:** this is the Tier boundary stated by Sony's own design —
raw read (icc) = ciphertext; decrypted = SBL/SAMU oracle, which needs kernel code exec
(the jailbreak prerequisite). `auth_mgr_sm` is exactly what a SELF-decrypter payload
drives. The boot chain it completes: **Secure Loader `80000001` → Secure Kernel
`80010001` → Kernel `80010002`**, all in Serial Flash (per the Secure Kernel stub).

## Storage, activation & peripheral flash — read 2026-12-18 (via browser)

### 🟡 https://www.psdevwiki.com/ps4/VTRM  (activation / anti-rollback store)
Virtual TRM lives in NOR Segment 1 (`0x380000`, XTS region per Flash-Main): `SCEVTRM`
magic, Region0/Region1 (retail has two, Dev/Test one), monotonic **activation/
deactivation counters**, and a per-console **Region digest** (0x60 bytes, constant
across FW on a given console — a unique console identifier). **Relevance:** peripheral
to cold-boot, but it's the secure monotonic-counter / anti-rollback store (matters for
downgrade reasoning) and a way to fingerprint/identify a NOR dump.

### 🟡 https://www.psdevwiki.com/ps4/Sealedkey_/_pfsSKKey  (save/trophy key sealing)
96-byte `pfsSKKey` structure (magic, keyset→FW table, AES-128-CBC IV + encrypted sealed
key + HMAC-SHA256 digest) used to encrypt Save Data and Trophy data. Decryption is done
by asking the kernel via **`sceSblSsDecryptSealedKey`** (or portability master keys from
the SAMU keyring bruteforce). **Relevance:** save-data crypto, not boot — included
because it's another concrete instance of the **SBL decrypt oracle** and the per-console
portability-key path.

> Checked and **not** worth their own entries (as of 2026-12-18): `Bruteforcing`,
> `Fail Keys` (both empty); `AMD SAMU`, `Secure Kernel`, `Secure Modules` (stubs — chain
> codenames folded into the Secure Loader / SBL entries); `Crypto / DRM` (mostly media
> DRM — PlayReady/Marlin/AACS/CSS/Cinavia; only notable aside is a southbridge TrustZone
> TEE for trusted boot + a time-seeded app PRNG); `Flash-Bridge`/`Flash-Hub` (peripheral
> SATA/USB-bridge chip flashes — MX25L1006E/128 KB — **not** the secure NOR, no
> per-console data). Genuinely remaining if ever needed: `Digests`, `Magics`, and the
> `Flash-Main/strings` dump. **Assessment: the secure-boot picture is now fully mapped;
> further pages are detail, not new structure.**

---

## Practical modding & exploits (read 2026-12-18 via browser)

### 🟢 https://consolemods.org/wiki/PS4:PS4_Mods_Wiki  (the "how-to" companion)
The practical, user-facing counterpart to psdevwiki (which is RE/dev-focused). This is
the hub for *actually jailbreaking and loading Linux* — i.e. our **Tier 1 prerequisite**
and the end-goal launch path. Highly relevant pages:
- **"How can I hack my PS4?" (5.05–14.04)** + **Exploit Chart** — the exploit landscape
  by firmware. Pages spanning `9.00–12.52`, `7.00–13.00`, and `4.50–5.07 & 6.00–14.04`
  **all cover our 10.50**, so a practical (per-boot) jailbreak path exists for our unit.
  Consistent with the feasibility memo: these are Tier 1 userland/kernel exploits needing
  an entrypoint (WebKit / network sender), not anything that touches Tier 3.
- **Linux Loader** and **Bin Loader** payloads — how Linux is actually launched from
  within Orbis after a jailbreak (per-boot). Directly our end goal.
- **Update Disabler/Enabler** and **Reverting to previous Firmware** — how to *stay* on
  exploitable 10.50 and avoid being forced up.
- **OpenOrbis SDK** (under Utilities) — the toolchain for building homebrew/fSELF (our
  deferred GhidraOrbis-validation route).
- **CBOMB / CMOS Battery Information** — preservation gotcha (a dead CMOS battery can
  brick/relock a console); worth knowing before long-term hardware work.
- Exploit hosts (Al Azif, Sleirsgoevy, es7in1site, ArabPixel) and payloads (GoldHEN,
  PS4HEN, MiraCFW, nexHEN); plus PS4Debug, FTP, PKG tools, storage/disc-drive repair.
**Relevance:** everything here is Tier 1 / post-jailbreak practical tooling — it does
**not** move Tier 3, but it's the concrete recipe for the jailbreak-then-load-Linux path
our cold-boot feasibility work already identified as the only viable route on 10.50.
