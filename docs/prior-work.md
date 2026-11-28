# Prior work

This project builds on community work. We did not write the PS4 Linux kernel, the boot path or llama.cpp. Sources are listed below as primary repositories and posts; the dates are those shown by each source.

## Linux on the PS4

- **fail0verflow** published the first public Linux port for the PS4 in 2016:
  - [fail0verflow/ps4-linux](https://github.com/fail0verflow/ps4-linux), a Linux kernel fork with PS4 support;
  - [fail0verflow/ps4-kexec](https://github.com/fail0verflow/ps4-kexec), kexec for booting Linux from the PS4's OS.
  - Background is in their [Console Hacking 2016: Postscript](https://fail0verflow.com/blog/2016/console-hacking-2016-postscript/) post.
- **The Strawberry kernel.** The console's kernel identifies itself as `7.1.7-Strawberry-General-FullLTO+`. The Strawberry kernel is a community PS4 Linux kernel line published at [gitlab.com/rmuxnet/linux](https://gitlab.com/rmuxnet/linux). We did not build it.
- **Community setup guides** for PS4 Linux, which list Strawberry kernel releases: [PS4 Linux tutorial](https://dionkill.github.io/ps4-linux-tutorial/).

## LLMs on the PS4

Three earlier projects ran language models on PS4 hardware. Their setups differ from ours in ways that matter for comparing numbers:

| project | hardware and environment | backend | how its numbers relate to ours |
|---|---|---|---|
| [Scottcjn/ps4-ai-benchmarks](https://github.com/Scottcjn/ps4-ai-benchmarks) | PS4 Pro under Arch Linux with a Strawberry kernel, the same kind of setup as ours | llama.cpp on the **GPU** through patched Mesa Vulkan (porting work in [Scottcjn/ps4-rocm](https://github.com/Scottcjn/ps4-rocm)), with 8-core CPU baselines | The closest comparison. Its CPU baselines cover different models (Qwen3 and others) and llama.cpp builds than ours. Its GPU results show what Phase 4 has to verify on this console |
| [celaya-solutions/PS4LM](https://github.com/celaya-solutions/PS4LM) | Base PS4, firmware 11.02, inside the PS4's own OS as a homebrew payload (GoldHEN), not Linux | llama.cpp on the **CPU, 2 threads** (the cores a payload may use), serving Qwen3.5 0.8B over the network | Same engine on a different PS4 model, with a quarter of the threads, so it is not directly comparable to our 4–8-thread numbers |
| [leonardo-alegria/garlic-llm](https://github.com/leonardo-alegria/garlic-llm) | PS4, PS4 Slim and PS4 Pro, as a GoldHEN homebrew app inside the PS4's own OS | Qwen3.5-9B on the console's **GPU** | GPU inference outside Linux, with a model six times larger than our 1.5B. It shows the GPU's potential, but there is no shared configuration to compare with ours |

Each project's own repository is the source for its claims. We have not reproduced their numbers.

## How this project differs

We measured **CPU-only** inference under Linux on a PS4 Pro, and published:
- thread scaling;
- a **30-minute sustained-service run** with thermal and clock logging;
- an **application latency case study** against a real decision deadline, with an offline pipeline replay.

Every headline number is traced to request-level data and can be recomputed. We make no claim to be first.

## Software

- [llama.cpp](https://github.com/ggml-org/llama.cpp) (ggml-org), the inference engine.
- [Qwen2.5](https://huggingface.co/collections/Qwen/qwen25-66e81a666513e518adb90d9e) (Qwen team, Alibaba Cloud), the models: [Qwen2.5-0.5B-Instruct-GGUF](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF) and [Qwen2.5-1.5B-Instruct-GGUF](https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF).
