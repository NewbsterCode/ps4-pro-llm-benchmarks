# ttft-prompts-v1

The frozen prompt set for the Phase 2 time-to-first-token runs ([protocol](../../docs/phase2-protocol.md)). There are 141 prompts in `prompts.jsonl`, one JSON object per line.

| use | lengths (rendered tokens) | count | notes |
|---|---|---:|---|
| `warmup` | 68–72 | 3 | untimed warm-ups after a server starts; not length-tuned |
| `cold` | 128, 512, 2,048 | 5 per length | one per fresh server process |
| `fresh` | 128, 512, 2,048 | 20 per length | each starts with a different word, so no content prefix is shared |
| `prime` | 128, 512, 2,048 | 1 per length | `cached-<L>-s00`, sent once to load the prefix; not summarized |
| `cached` | 128, 512, 2,048 | 20 per length | the length's fixed prefix (96 / 480 / 2,016 tokens) plus a different 32-token suffix |

**Fields in each row:**
- `rendered_tokens`: the token count of the full chat prompt as the pinned `llama-server` renders and tokenizes it. It includes the Qwen2.5 template's default system message and role markers.
- `rendered_sha256`: the hash of that rendered prompt text.
- `prefix_tokens` and `suffix_tokens` (cached and prime rows only): the split between the shared prefix and the new suffix.

**How the counts were made and checked:**
- `bench/phase2/build_fixtures.py` built the set against Qwen2.5-0.5B's server.
- `--verify` re-checked it against Qwen2.5-1.5B's server: 0 mismatches in counts or rendered hashes.
- The cached-prefix builder also asserts that the prefix tokenizes identically on its own and inside each full prompt.

**Content:** the text is original, deterministic, synthetic depot notes from `bench/phase2/textgen.py`.

**Integrity:** `MANIFEST.sha256` holds the file hash.
