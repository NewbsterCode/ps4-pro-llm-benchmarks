# Limitations

## Scope

- **One console, one session.**
  - Every baseline number comes from a single PS4 Pro on one boot, on 2026-11-26.
  - We did not test other units, other PS4 models or other kernels.
  - Run-to-run variation is only partly measured: 3 repetitions per thread-scaling test, and 2 passes for the format comparison.
- **CPU only.** The GPU was not used. Other people have run llama.cpp on the PS4 Pro GPU through Vulkan ([prior work](prior-work.md)). We have not yet verified GPU offload on this console; that is Phase 4.
- **Two small models.** Only Qwen2.5-0.5B and 1.5B Instruct, both at Q4_K_M. Larger models, other quantizations, other architectures and other llama.cpp versions were not measured.
- **Thread scaling used one workload:** a 128-token prompt and 64 generated tokens, from an empty context. Throughput at longer contexts, and time to first token at realistic input lengths, are Phase 2.
- **The soak was 30 minutes of sequential requests.** It does not show multi-hour stability, behaviour under concurrent load, memory growth over days, or recovery from crashes and reboots.
- **No power measurements.** Wall power is planned for Phase 3, if the equipment allows.
- **Startup is manual.** This console needs Linux launched by hand after every cold boot, so it is not yet a headless, self-recovering server.

## Measurement boundaries

- **Different clients and paths.**
  - Thread-scaling numbers are `llama-bench`'s in-process timings.
  - Soak latency is client wall time over loopback on the console.
  - Round 2 and Round 3 latency is client wall time from a desktop through an SSH tunnel (about 15 ms round trip).
  - These numbers are not directly interchangeable.
- **Temperatures are the CPU's `k10temp` Tctl sensor.** Clock speeds are the mean of the per-core `cpu MHz` values in `/proc/cpuinfo`, sampled every 1–5 s. Brief throttling between samples would not show.
- **The soak had five unexplained slow warm requests** (5.4–8.2 s), all within one 45-second window. Clock and temperature were normal at the time. They are kept in every statistic.

## Application case study (BotBrain)

- **The pipeline replay was offline.** It ran on a desktop, using BotBrain's test fixture with measured latencies injected. No game server, real bot or real player was involved.
- **Private inputs.** BotBrain's prompt, code and chat data are private, so the classifier results cannot be fully reproduced from this repository. Timings can be recomputed. Quality figures are published as aggregates only.
- **Small, reused test set.**
  - The 83 human-labelled lines come from BotBrain's own development set, labelled by its author, and the production prompt may have been written with them in view.
  - The ambiguity tags and 7 extra cases were added by a single annotator.
  - Round 3 reused Round 2's set.
- **Temperature 0 was not deterministic across passes** (3–4 of 92 labels flipped per format), because of llama-server's prompt-cache restore. Differences of about ±0.03 macro F1 are within noise.
- **Not verified in this work:**
  - real reply wording;
  - the game-side executor's refusal of item and craft actions, which was read from code but not run;
  - BotBrain's deployed configuration switches;
  - burst behaviour inside the production classification stage.

## Phase 2 (time to first token, extraction)

- **Cold means a new process, not a cold machine.**
  - Every cold observation restarted `llama-server` with the model file already in the OS page cache (recorded with `fincore`).
  - A first request after a console boot also has to read the model from storage, and that was not measured; it belongs to Phase 3.
- **Small samples:**
  - 5 cold and 20 warm observations per model, length and condition. We publish medians and ranges, and no percentiles.
  - The extraction workload has 60 cases. Differences of a few cases between the models are within what chance could produce; see the sign test in the [results](../results/phase2/README.md).
- **One synthetic task, written by one author.**
  - `inventory-extraction-v1` tests a narrow skill: three fields from one short message.
  - The answer key and the accepted item spellings are one person's reading of the rules.
  - Accuracy on this task says nothing about other tasks, longer inputs or other prompts.
- **One prompt and unconstrained output.**
  - With llama.cpp's JSON-schema grammar the valid-JSON rate would be forced to 100%, but field accuracy might differ. We did not test that.
  - We also did not tune the prompt for either model.
- **One request at a time, over a LAN SSH tunnel.** Time to first token includes about one tunnel round trip. Concurrent requests queue behind each other on the single server slot, and were not measured.
- **The output summaries were capped at 64 tokens.** Request completion times depend on how much each model chose to write, so they are not a decode-speed benchmark.

## Claims we do not make

- That the PS4 Pro is a good or cost-effective LLM server in general.
- That any result transfers to other PS4 units, firmware or kernels.
- That the BotBrain classifier is ready for live use. It is not, and it remains shadow-only.
- Anything about GPU performance on this console.
- That the extraction result ranks the two models in general, or for BotBrain's private task.
- A time to first token after a cold boot of the console.
