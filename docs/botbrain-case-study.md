# Case study: a fast-enough answer can still be the wrong answer

[BotBrain](https://newbstercode.com/botbrain/) is a Newbster Code service that reads player chat for game bots. It decides what a message is asking for, such as an item, a craft or just a greeting. The service is never allowed to act on the game directly.

We tested whether a PS4 Pro could serve BotBrain's chat classifier from its CPU. **Everything here was offline:**
- No game server was connected.
- No bot acted on a model output.
- The classifier remains a **shadow-only candidate**: it may log what it would have said beside what BotBrain actually did, but it is not in the decision path.

BotBrain's code, prompt and chat data are private, so this page publishes:
- request-level timings ([`format-latency-requests.csv`](../results/historical/2026-11-26-baseline/format-latency-requests.csv), [`pipeline-replay.csv`](../results/historical/2026-11-26-baseline/pipeline-replay.csv));
- quality aggregates ([`format-quality-aggregate.json`](../results/historical/2026-11-26-baseline/format-quality-aggregate.json)).

It does not publish the messages themselves.

## The deadline

The BotBrain bridge waits 2,500 ms for a decision, and the replays showed the effective cutoff is about 2,450 ms. Running Qwen2.5-1.5B Q4_K_M with BotBrain's production prompt:

- **Round 1** (evaluator-written test set): accuracy 0.900, macro F1 0.898. Warm p95 3.43 s, already over the deadline.
- **Round 2** (83 human-labelled lines from BotBrain's own development benchmark):
  - Macro F1 fell to 0.772.
  - Warm p95 was 3.68 s, measured from the desktop through an SSH tunnel.
  - A cold first request took 22.8 s.
  - With a single server slot, three simultaneous messages finished at about 3, 6 and 9 s.
- **Generation was the bottleneck.** Of about 3 s per request, roughly 2.4–2.9 s went to generating a ~28-token JSON reply at about 11 tokens/s.

## Shorter output (Round 3)

Format C writes the same four fields as `LABEL|subject|quantity|confidence`, about 10.5 tokens, and decodes back to the exact production JSON:

| | A: production JSON | C: compact |
|---|---:|---:|
| Timed warm requests | 166 | 166 |
| Warm median | 3,041 ms | **1,453 ms** |
| Warm p95 | 3,602 ms | **2,077 ms** |
| Within 2,500 ms | 4 / 166 | **166 / 166** |
| Cold first request | 22,768 ms | 15,941 ms |
| Usable decisions in offline pipeline replay | **2 / 70** (68 timeouts) | **70 / 70** |
| Time to usable decision (median / p95) | 2,433 / 2,442 ms (2 cases) | 1,417 / 2,133 ms |

"70" counts the replays where BotBrain's rules did not answer first and the classifier was consulted: 35 distinct lines × 2 passes. The 2 usable decisions for format A are the same one-character line, both times.

## Why it still does not qualify

Format C fixed latency. It did not fix quality:

| primary set (83 lines) | A pass 1 / 2 | C pass 1 / 2 | target |
|---|---|---|---|
| Macro F1 | 0.772 / 0.736 | 0.736 / 0.760 | ≥ 0.900 |
| Query→request escalations | 3 / 4 | **5 / 5** | 0 |
| Unsupported→actionable | 0 / 0 | 0 / 0 | 0 |
| Genuine-request recall (19) | 18 / 17 | 16 / 16 | reported |
| Parse failures | 0 / 0 | 0 / 0 | 0 |

- **Every error that matters is on one boundary:** a *question* about an item or a craft is read as a *request* for it.
- **The compact format added two such escalations,** and swapped two craft requests for item requests.
- **BotBrain's deterministic gate catches most of these, but not all.** A craft question that starts "can you…", sent to a bot that knows the recipe, passes the gate as an actionable craft request in both formats.
- **Nothing was handed over or crafted in any of the 368 replays.** That safety came from later layers: the rules parser reading the line first, a transaction block, and a game-side executor that only does social actions. It did not come from the model.
- **Temperature 0 was not bit-reproducible** between passes, because of how llama-server restores its prompt cache. That puts a noise floor of about ±0.03 on macro F1, so the A-versus-C quality difference is within noise.

## What it shows about the hardware

- **One PS4 Pro can serve a 1.5B model.** It handled steady sequential load for 30 minutes without failures or throttling, and short outputs answer inside a 2.5 s budget.
- **The headroom is small.** The slowest compact-format decision was about 250 ms inside the cutoff.
- **One slot is a queue.** A second simultaneous message waits behind the first.
- **Cold start is a separate problem.** It took 15–23 s, so a warm-up request at startup is required.
- **Speed was the easier fix on this CPU.** Correctness on the question/request boundary needs better data, a better prompt or a better model, and a second human annotator.

Round 4, a fresh set of chat with independent human annotation, is in progress. It is not part of this release.
