# Phase 3 research checkpoint (local branch only; not for publication)

These are verbatim copies of the Run A and Run B protocol and operator-step files, checkpointed with the tooling that produced the data. They are working documents, so they still contain private host details: the console address, user name and home paths. **Scrub them before any push or publication**, as the Phase 2 convention requires.

- **Captures and raw data:** private captures, raw data, summaries and console configs stay under `private/`, which Git ignores.
- **Digests:** the hashes of the raw data and of these documents are in `private/phase3-run-a/RUN-A-DATA.sha256` and `private/phase3-run-b/RUN-B-DATA.sha256`.

| file | what it is |
|---|---|
| `bench/phase3/legacy/boot_recorder-1.0.py` | recorder 1.0, used for Run A. Byte-identical to the frozen copy (SHA-256 `a5f8abc82fb403ac0089fcbe39e1e7c9d80273a648511056e3c6c6756c9864c5`). It is a reference copy and is not meant to run from this path |
| `bench/phase3/legacy/summarize_run-runA.py` | the summarizer as used for the Run A data (SHA-256 `059fc1e15965f4e1673f5de79e88fa7ac1f0ac2e11b92be9a736f2fb5348966e`, which matches `RUN-A-DATA.sha256`) |
| `bench/phase3/boot_recorder.py` | recorder 1.0.1, used for Run B |
| `bench/phase3/test_identity.py` | the root-disk and boot-mode tests. The fixture has its serials and UUIDs redacted; the original is kept outside Git |
| `bench/phase3/summarize_run.py`, `bench/phase3/compare_runs.py` | the summary and the A/B comparison, as used for Run B |
