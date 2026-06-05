#!/bin/bash
# Launch SWE-bench experiments on the 4090 server.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
LOG_DIR="$ROOT/logs"
DATA_DIR="$ROOT/data"
mkdir -p "$LOG_DIR" "$DATA_DIR"

source "$ROOT/.venv/bin/activate"
cd "$ROOT"

DATASET="${DATASET:-princeton-nlp/SWE-bench_Verified}"
SPLIT="${SPLIT:-test}"
PRIMARY="${PRIMARY:-qwen}"
export HF_ENDPOINT="${HF_ENDPOINT:-https://hf-mirror.com}"
export HF_HUB_DOWNLOAD_TIMEOUT="${HF_HUB_DOWNLOAD_TIMEOUT:-120}"
WORKERS="${WORKERS:-8}"
LIMIT_ARG=""
if [ "${LIMIT:-}" != "" ]; then
  LIMIT_ARG="--limit ${LIMIT}"
fi

OUT="$DATA_DIR/swebench_$(echo "$DATASET" | tr '/-' '__')_${SPLIT}.jsonl"
LOG="$LOG_DIR/swebench_$(date +%Y%m%d_%H%M%S).log"

echo "Launching MetaProbe SWE-bench run"
echo "dataset=$DATASET split=$SPLIT output=$OUT log=$LOG"
nohup python experiments/run_swebench.py \
  --dataset "$DATASET" \
  --split "$SPLIT" \
  --primary "$PRIMARY" \
  --workers "$WORKERS" \
  --output "$OUT" \
  $LIMIT_ARG \
  > "$LOG" 2>&1 &
PID=$!
echo "$PID" > "$LOG_DIR/latest_swebench.pid"
echo "PID=$PID"
echo "tail -f $LOG"
