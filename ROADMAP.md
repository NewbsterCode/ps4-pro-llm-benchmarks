# Roadmap

| phase | status | scope |
|---|---|---|
| 0: evidence and workspace | **done** | Recover the 2026-11-26 console evidence, verify models, build and configuration, build the [evidence map](docs/evidence-map.md) |
| 1: CPU baseline release | **done (v1.0.0)** | Thread scaling, 30-minute sustained service, BotBrain application-deadline case study, runnable CPU benchmark, validation re-run |
| 2: latency and structured output | **done (v1.1.0)** | Time to first visible token (cold process, loaded fresh, loaded cached prefix) at 128 / 512 / 2,048 tokens; a public structured-extraction benchmark with an answer key ([protocol](docs/phase2-protocol.md), [results](results/phase2/README.md)) |
| 3: operations | planned | Boot recovery, service readiness, headless operation, wall power |
| 4: GPU | planned | Vulkan on a cloned USB install; verified GPU offload before any CPU/GPU comparison |

## Phase 2: time to first token, and a public structured-output benchmark (done, v1.1.0)

Delivered as planned, with two changes of detail:
- **Warm was split in two:** loaded with a fresh prompt, and loaded with a cached prefix.
- **Cold means a new server process,** with the OS page cache warm. A cold console boot is Phase 3.

The original plan follows.


- **Time to first token,** warm and cold, at input lengths of about **128, 512 and 2,048 tokens**.
  - The token counts will be verified with the model's tokenizer, not estimated.
  - Cold is the first request after a server start. Warm is a request after the shared prefix is cached.
- **A public synthetic structured-output benchmark** with an answer key. It replaces the private BotBrain data, so that the "fast enough but wrong" test can be fully reproduced. It will publish:
  - the inputs, expected outputs and scoring script;
  - latency and correctness reported separately.

## Phase 3: boot, readiness, headless operation, power

- **Boot recovery:** the time and steps from a cold power-on to a running Linux system, given that this console needs a manual Linux launch after a cold boot.
- **Service readiness:** time from boot to a healthy `llama-server` and a completed warm-up request.
- **Headless operation:** running without a display or keyboard attached, and what still needs a person.
- **Wall power:** at idle and under sustained load, where measuring equipment allows.

## Phase 4: Vulkan on a cloned USB install

- **Clone first:** work on a cloned USB copy of the Linux install, so the working CPU baseline is left untouched.
- **Build:** llama.cpp with the Vulkan backend.
- **Verify physical GPU offload before publishing any comparison.** Check the device enumeration and layer placement, and confirm that the work actually runs on the GPU, not a software or CPU fallback.
- **Compare against the CPU baseline** on the same models and workloads, crediting earlier PS4 Pro GPU work ([prior work](docs/prior-work.md)).

## Not in scope for v1.0.0

Round 4 of the BotBrain evaluation, which uses fresh chat with independent human annotation, is paused for annotation and is not part of this release.
