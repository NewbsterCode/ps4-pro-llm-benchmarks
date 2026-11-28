# Hardware and software manifest

Recorded from the console on 2026-11-26 (build and baseline runs) and re-read on 2026-11-28.

## Starting point

- **The console was already able to boot Linux before this project started.** This project does not cover how Linux was installed or launched on the PS4, and nothing here changes the console's firmware or system software.
- **Linux had to be launched by hand after every cold boot.** It did not come up on its own after power-on, so each test session began with a manual Linux launch. Measuring how reliably and how quickly the console recovers is Phase 3 of the [roadmap](../ROADMAP.md).
- **The working Linux install was kept as the baseline.**
  - The historical runs live under `~/llm/` on the console.
  - The reproduction script uses a separate work directory (`~/ps4-llm-repro/` by default) and never writes to `~/llm/`.

## Hardware

| | |
|---|---|
| Console | Sony PS4 Pro **CUH-7215B** (owner-observed, from the chassis label; Linux cannot read it) |
| PS4 system software | **10.50** (owner-reported; Linux cannot read it) |
| CPU | 8× AMD Jaguar cores, 1 thread per core, max 2.1 GHz (`lscpu`: family 22, model 67) |
| SIMD | SSE4.2, AVX, F16C. **No AVX2, FMA or AVX-512** |
| Cache | L1d 32 KiB per core. L2 4 MiB in total (2 × 2 MiB, one per 4-core cluster) |
| Memory | 6.7 GiB visible to Linux, no swap |
| Storage | Linux root on a 58 GB partition |
| GPU | AMD "Gladius" (PCI ID 1002:9924), as reported by the kernel. Not used: all results are CPU-only (`GGML_VULKAN=OFF`) |
| Southbridge | **Two different reports; the reason for the difference is unresolved.** See [Southbridge](#southbridge) below |
| Sensors | `k10temp` (CPU Tctl) and `ps4_fan` hwmon devices |

### Southbridge

Two sources report the southbridge differently. We publish both and have not resolved why they differ:

| source | reported | when |
|---|---|---|
| GoldHEN, on the console's own system software | **Belize2 A0** (`0x40100`) | owner-reported |
| PS4 Linux driver (`ps4-hwinfo`), kernel log | **Belize A1** | the boot in which every baseline measurement was taken |

The kernel log line, exactly as printed:

```
[    0.533143] ps4-hwinfo: GPU: Gladius [1002:9924]  southbridge: Belize A1 [104d:90cc]
```

The kernel also prints a chip identifier line. It is not published, because it may identify this individual unit.

## Software

| | |
|---|---|
| OS | Arch Linux (rolling) |
| Kernel | `7.1.7-Strawberry-General-FullLTO+ #1 SMP PREEMPT_DYNAMIC Tue Aug 25 18:56:41 UTC 2026` (`uname -r` and `uname -v`), a build of the community Strawberry PS4 kernel ([source](https://gitlab.com/rmuxnet/linux); [prior work](prior-work.md)). The measurements were taken on this build, in the boot that started 2026-11-26 01:07:57 +01:00 |
| Compiler | GCC 15.2.1 |
| CMake | 4.2.1 |
| llama.cpp | [`9c003a97ab34a69cc49243f9b02014038205ffae`](https://github.com/ggml-org/llama.cpp/commit/9c003a97ab34a69cc49243f9b02014038205ffae), version `1.1.0-dev`, committed 2026-11-25 |

## llama.cpp build

The original build, recovered from the configure logs and the session that ran it:

```bash
git clone https://github.com/ggml-org/llama.cpp.git && cd llama.cpp
git checkout 9c003a97ab34a69cc49243f9b02014038205ffae
cmake -B build -DCMAKE_BUILD_TYPE=Release -DGGML_NATIVE=ON -DLLAMA_BUILD_TESTS=OFF -DLLAMA_BUILD_EXAMPLES=OFF -DLLAMA_BUILD_SERVER=OFF
cmake --build build --config Release -j 2 --target llama-cli llama-bench
# later, for the server runs:
cmake -B build -DCMAKE_BUILD_TYPE=Release -DGGML_NATIVE=ON -DLLAMA_BUILD_TESTS=OFF -DLLAMA_BUILD_EXAMPLES=OFF -DLLAMA_BUILD_SERVER=ON
cmake --build build --config Release -j 2 --target llama-server
```

- **CPU target:** configure printed `Adding CPU backend variant ggml-cpu: -march=native`. On this CPU, GCC resolves `-march=native` to `btver2` (AMD Jaguar), so the build uses AVX and F16C but not AVX2 or FMA.
- **Other settings:** OpenMP is on, llamafile sgemm is on, and only the CPU backend is available (`GGML_AVAILABLE_BACKENDS=ggml-cpu`).
- **Build time:** the first build, run with `-j 2`, took 1,865 s (about 31 minutes).
- **Version string:** `llama-cli --version` reports `version: 1.1.0-dev (build 1, commit 9c003a9) built with GNU 15.2.1 for Linux x86_64`.

`bench/run-cpu-bench.sh` uses the same configure flags, builds only `llama-bench`, and runs with `-j $(nproc)`.

## Models

| model | file | bytes | SHA-256 |
|---|---|---:|---|
| Qwen2.5-0.5B-Instruct Q4_K_M | [`qwen2.5-0.5b-instruct-q4_k_m.gguf`](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/tree/9217f5db79a29953eb74d5343926648285ec7e67) @ `9217f5d` | 491,400,032 | `74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db` |
| Qwen2.5-1.5B-Instruct Q4_K_M | [`qwen2.5-1.5b-instruct-q4_k_m.gguf`](https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF/tree/91cad51170dc346986eccefdc2dd33a9da36ead9) @ `91cad51` | 1,117,320,736 | `6a1a2eb6d15622bf3c96857206351ba97e1af16c30d7a74ee38970e434e9407e` |

- **Hash checks:** both files are the official Qwen GGUF releases on Hugging Face. Their SHA-256 matched the Hugging Face LFS object IDs when they were downloaded, and matched again when re-hashed on the console on 2026-11-28.
- **0.5B labelling:** `llama-bench` reports the 0.5B model as "qwen2 1B, 630.17 M params, 462.96 MiB". The parameter count includes the embedding matrix; it is the same file.

## Server configuration (sustained and application runs)

```bash
llama-server -m <model> -t 8 -c 4096 -np 1 --host 127.0.0.1 --port <port>
```

- **Slots:** one slot (`-np 1`), so concurrent requests queue first-in, first-out.
- **Prompt cache:** on by default. A repeated system prompt and examples are reused between requests.
- **Network exposure:** the server listened on loopback only.
- **Round 2 and 3 latency:** measured from a desktop client through an SSH port forward, with a median round trip of 15.2 ms.
