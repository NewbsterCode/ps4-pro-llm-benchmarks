# Roadmap

| phase | status | scope |
|---|---|---|
| 0: evidence and workspace | **done** | Recover the 2026-11-26 console evidence, verify models, build and configuration, build the [evidence map](docs/evidence-map.md) |
| 1: CPU baseline release | **done (v1.0.0)** | Thread scaling, 30-minute sustained service, BotBrain application-deadline case study, runnable CPU benchmark, validation re-run |
| 2: latency and structured output | **done (v1.1.0)** | Time to first visible token (cold process, loaded fresh, loaded cached prefix) at 128 / 512 / 2,048 tokens; a public structured-extraction benchmark with an answer key ([protocol](docs/phase2-protocol.md), [results](results/phase2/README.md)) |
| 3: operations | **done (v1.2.0)** | Boot recovery, service readiness, headless operation ([protocol](docs/phase3-protocol.md), [results](results/phase3/README.md)) |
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

## Phase 3: boot recovery, service readiness, headless operation (done, v1.2.0)

Delivered as three runs recorded with a boot recorder; see the [protocol](docs/phase3-protocol.md)
and [results](results/phase3/README.md).

- **Boot recovery:** the console has no standalone cold-boot path to Linux on our unit — a manual
  launch is always required. Phase 3 times the automatic sequence after that handoff.
- **Service readiness:** measured from manual handoff, median SSH login times ranged from
  51.3 to 63.8 seconds and median times to the first correct answer ranged from 76.7 to 84.3 seconds.
- **Headless operation:** confirmed on `multi-user.target` with no display attached (Runs B and C);
  the readiness path needs no person after the handoff.
- **Graphics reservation:** 256 MiB (Run C) still boots and serves, freeing the most RAM for the
  model.

Wall-power measurement was dropped from scope.

## Phase 4: Vulkan on a cloned USB install

- **Clone first:** work on a cloned USB copy of the Linux install, so the working CPU baseline is left untouched.
- **Build:** llama.cpp with the Vulkan backend.
- **Verify physical GPU offload before publishing any comparison.** Check the device enumeration and layer placement, and confirm that the work actually runs on the GPU, not a software or CPU fallback.
- **Compare against the CPU baseline** on the same models and workloads, crediting earlier PS4 Pro GPU work ([prior work](docs/prior-work.md)).

## Not in scope for v1.0.0

Round 4 of the BotBrain evaluation, which uses fresh chat with independent human annotation, is paused for annotation and is not part of this release.
