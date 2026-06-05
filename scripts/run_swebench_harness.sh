#!/bin/bash
# Run official SWE-bench harness on exported predictions when swebench and Docker are available.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

PREDICTIONS="${PREDICTIONS:-data/predictions.jsonl}"
DATASET="${DATASET:-princeton-nlp/SWE-bench_Verified}"
SPLIT="${SPLIT:-test}"
RUN_ID="${RUN_ID:-metaprobe_$(date +%Y%m%d_%H%M%S)}"
MAX_WORKERS="${MAX_WORKERS:-4}"

if ! command -v docker >/dev/null 2>&1; then
  echo "Docker not found; official SWE-bench harness cannot run on this host." >&2
  exit 127
fi

python - <<'PY'
import importlib.util, sys
if importlib.util.find_spec('swebench') is None:
    sys.stderr.write('swebench package not found. Install with: pip install swebench\n')
    sys.exit(127)
PY

python -m swebench.harness.run_evaluation \
  --dataset_name "$DATASET" \
  --split "$SPLIT" \
  --predictions_path "$PREDICTIONS" \
  --max_workers "$MAX_WORKERS" \
  --run_id "$RUN_ID"
