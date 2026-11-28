#!/usr/bin/env bash
# Reproduce the PS4 Pro CPU thread-scaling benchmark.
#
# Builds llama.cpp at a pinned commit (CPU backend, native Release), downloads a
# pinned GGUF model and checks its SHA-256, then runs llama-bench across thread
# counts while sampling the CPU temperature and clock. Everything goes into a new
# work directory, so an existing llama.cpp install is never touched.
#
# Usage:  bench/run-cpu-bench.sh [options]
#   --workdir DIR     where to clone, build and download   (default: ~/ps4-llm-repro)
#   --model NAME      qwen2.5-0.5b | qwen2.5-1.5b             (default: qwen2.5-0.5b)
#   --model-file F    use an existing GGUF instead of downloading (hash still checked)
#   --threads LIST    comma-separated thread counts           (default: 4,6,8)
#   --prompt N        prompt tokens (llama-bench -p)          (default: 128)
#   --gen N           generated tokens (llama-bench -n)       (default: 64)
#   --reps N          repetitions per test (llama-bench -r)   (default: 5)
#   --out DIR         results directory   (default: <workdir>/results/<UTC timestamp>)
#   --skip-build      reuse <workdir>/llama.cpp/build if it is already at the pinned commit
#   --allow-busy      run even if another process is using >5% CPU before the benchmark
#
# Requires: git, cmake >= 3.14, a C/C++ compiler, curl, sha256sum, python3.
# Tested on a PS4 Pro running Arch Linux (see docs/hardware-software.md).

set -euo pipefail

LLAMA_REPO="https://github.com/ggml-org/llama.cpp.git"
LLAMA_COMMIT="9c003a97ab34a69cc49243f9b02014038205ffae"

declare -A MODEL_URL=(
  [qwen2.5-0.5b]="https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/resolve/9217f5db79a29953eb74d5343926648285ec7e67/qwen2.5-0.5b-instruct-q4_k_m.gguf"
  [qwen2.5-1.5b]="https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF/resolve/91cad51170dc346986eccefdc2dd33a9da36ead9/qwen2.5-1.5b-instruct-q4_k_m.gguf"
)
declare -A MODEL_SHA=(
  [qwen2.5-0.5b]="74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db"
  [qwen2.5-1.5b]="6a1a2eb6d15622bf3c96857206351ba97e1af16c30d7a74ee38970e434e9407e"
)

WORKDIR="$HOME/ps4-llm-repro"
MODEL="qwen2.5-0.5b"
MODEL_FILE=""
THREADS="4,6,8"
PROMPT=128
GEN=64
REPS=5
OUT=""
SKIP_BUILD=0
ALLOW_BUSY=0

while [[ $# -gt 0 ]]; do
  case "$1" in
    --workdir) WORKDIR="$2"; shift 2 ;;
    --model) MODEL="$2"; shift 2 ;;
    --model-file) MODEL_FILE="$2"; shift 2 ;;
    --threads) THREADS="$2"; shift 2 ;;
    --prompt) PROMPT="$2"; shift 2 ;;
    --gen) GEN="$2"; shift 2 ;;
    --reps) REPS="$2"; shift 2 ;;
    --out) OUT="$2"; shift 2 ;;
    --skip-build) SKIP_BUILD=1; shift ;;
    --allow-busy) ALLOW_BUSY=1; shift ;;
    -h|--help) sed -n '2,23p' "$0"; exit 0 ;;
    *) echo "unknown option: $1" >&2; exit 2 ;;
  esac
done

[[ -n "${MODEL_URL[$MODEL]:-}" ]] || { echo "unknown model: $MODEL" >&2; exit 2; }
for tool in git cmake curl sha256sum python3; do
  command -v "$tool" >/dev/null || { echo "missing required tool: $tool" >&2; exit 2; }
done

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
OUT="${OUT:-$WORKDIR/results/$STAMP}"
mkdir -p "$WORKDIR" "$OUT"
log() { echo "$(date -u +%FT%TZ) $*" | tee -a "$OUT/run.log"; }

# ---- 1. llama.cpp at the pinned commit
SRC="$WORKDIR/llama.cpp"
if [[ ! -d "$SRC/.git" ]]; then
  log "cloning llama.cpp"
  git clone --quiet "$LLAMA_REPO" "$SRC"
fi
git -C "$SRC" fetch --quiet origin "$LLAMA_COMMIT" 2>/dev/null || git -C "$SRC" fetch --quiet origin
git -C "$SRC" -c advice.detachedHead=false checkout --quiet "$LLAMA_COMMIT"
HEAD="$(git -C "$SRC" rev-parse HEAD)"
[[ "$HEAD" == "$LLAMA_COMMIT" ]] || { log "FAIL llama.cpp HEAD $HEAD != $LLAMA_COMMIT"; exit 1; }
log "llama.cpp at $HEAD"

BENCH="$SRC/build/bin/llama-bench"
if [[ $SKIP_BUILD -eq 1 && -x "$BENCH" ]]; then
  log "skipping build (--skip-build)"
else
  log "configuring (Release, GGML_NATIVE=ON, CPU backend only)"
  cmake -S "$SRC" -B "$SRC/build" -DCMAKE_BUILD_TYPE=Release -DGGML_NATIVE=ON \
    -DLLAMA_BUILD_TESTS=OFF -DLLAMA_BUILD_EXAMPLES=OFF > "$OUT/configure.log" 2>&1
  log "building llama-bench (about 9 min with 8 jobs on the PS4 Pro)"
  b0=$(date +%s)
  cmake --build "$SRC/build" --config Release --target llama-bench -j "$(nproc)" > "$OUT/build.log" 2>&1
  log "build done in $(( $(date +%s) - b0 )) s"
fi
"$BENCH" --version > "$OUT/llama-bench-version.txt" 2>&1 || true

# ---- 2. model, verified by SHA-256
if [[ -z "$MODEL_FILE" ]]; then
  mkdir -p "$WORKDIR/models"
  MODEL_FILE="$WORKDIR/models/$(basename "${MODEL_URL[$MODEL]}")"
  if [[ ! -s "$MODEL_FILE" ]]; then
    log "downloading $MODEL"
    curl --fail --location --retry 3 --output "$MODEL_FILE.part" "${MODEL_URL[$MODEL]}"
    mv "$MODEL_FILE.part" "$MODEL_FILE"
  fi
fi
SHA="$(sha256sum "$MODEL_FILE" | cut -d' ' -f1)"
if [[ "$SHA" != "${MODEL_SHA[$MODEL]}" ]]; then
  log "FAIL model sha256 $SHA != expected ${MODEL_SHA[$MODEL]}"; exit 1
fi
log "model $MODEL sha256 verified"

# ---- 3. environment snapshot (no hostnames, addresses or serial numbers)
python3 - "$OUT/environment.json" "$LLAMA_COMMIT" "$MODEL" "$SHA" "$THREADS" "$PROMPT" "$GEN" "$REPS" <<'PY'
import json, platform, re, subprocess, sys
out, commit, model, sha, threads, p, n, r = sys.argv[1:]
cpu = open("/proc/cpuinfo").read()
flags = set(re.search(r"^flags\s*:\s*(.*)$", cpu, re.M).group(1).split())
mem_kb = int(re.search(r"MemTotal:\s+(\d+)", open("/proc/meminfo").read()).group(1))
def first(cmd):
    try:
        return subprocess.run(cmd, capture_output=True, text=True).stdout.splitlines()[0]
    except Exception:
        return None
json.dump({
    "llama_cpp_commit": commit, "model": model, "model_sha256": sha,
    "threads": [int(t) for t in threads.split(",")], "prompt_tokens": int(p),
    "gen_tokens": int(n), "repetitions": int(r),
    "kernel": platform.release(), "machine": platform.machine(),
    "cpu_model": re.search(r"model name\s*:\s*(.*)", cpu).group(1),
    "logical_cpus": cpu.count("processor\t:"),
    "simd": {f: f in flags for f in ["sse4_2", "avx", "f16c", "fma", "avx2", "avx512f"]},
    "mem_total_gib": round(mem_kb / 2**20, 2),
    "compiler": first(["cc", "--version"]), "cmake": first(["cmake", "--version"]),
}, open(out, "w"), indent=2)
PY

# ---- 4. exclusivity check, then benchmark with temperature, clock and process sampling
# Other processes' CPU use is sampled with top every 2 s, before and during the run.
busy="$(top -b -d 2 -n 3 -w 512 | awk '/^ *PID /{n++; next} n>=2 && $1 ~ /^[0-9]+$/ && $9+0 > 5 && $12 != "top" {print $12" "$9"%"}' | sort -u)"
echo "${busy:-none}" > "$OUT/preflight-busy.txt"
if [[ -n "$busy" && $ALLOW_BUSY -eq 0 ]]; then
  log "FAIL other processes are using CPU (see preflight-busy.txt); wait for them or pass --allow-busy"
  exit 3
fi
HWMON=""
for h in /sys/class/hwmon/hwmon*; do
  [[ "$(cat "$h/name" 2>/dev/null)" == "k10temp" ]] && HWMON="$h" && break
done
( while :; do
    t="$( [[ -n "$HWMON" ]] && cat "$HWMON/temp1_input" || echo NA )"
    mhz="$(awk '/cpu MHz/{s+=$4;n++} END{if(n) printf "%.0f", s/n}' /proc/cpuinfo)"
    echo "$(date +%s.%N | cut -c1-14) $t $mhz"
    sleep 1
  done ) > "$OUT/temps.log" &
SAMPLER=$!
top -b -d 2 -w 512 > "$OUT/top.log" &
TOP=$!
trap 'kill $SAMPLER $TOP 2>/dev/null || true' EXIT

log "llama-bench -t $THREADS -p $PROMPT -n $GEN -r $REPS"
t0=$(date +%s)
"$BENCH" -m "$MODEL_FILE" -t "$THREADS" -p "$PROMPT" -n "$GEN" -r "$REPS" -o json   > "$OUT/llama-bench.json" 2> "$OUT/llama-bench.err"
log "benchmark done in $(( $(date +%s) - t0 )) s"
kill $SAMPLER $TOP 2>/dev/null || true

# ---- 5. machine-readable summary
python3 "$SCRIPT_DIR/summarize.py" "$OUT"
log "results in $OUT"
