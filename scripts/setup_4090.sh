#!/bin/bash
# Setup script for 4090 GPU server.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
VENV="$ROOT/.venv"

echo "=== MetaProbe Setup on 4090 Server ==="

echo "[1/4] Preparing Python environment inside code directory"
if [ -d "$VENV" ] && [ ! -f "$VENV/bin/activate" ]; then
  echo "Removing incomplete venv at $VENV"
  rm -rf "$VENV"
fi
if [ ! -d "$VENV" ]; then
  if [ -x "$HOME/miniconda3/bin/python" ]; then
    "$HOME/miniconda3/bin/python" -m venv "$VENV"
  else
    python3 -m venv "$VENV"
  fi
fi
source "$VENV/bin/activate"
python --version

echo "[2/4] Installing Python dependencies"
python -m pip install --upgrade pip
python -m pip install -r "$ROOT/requirements.txt"

echo "[3/4] Checking GPU"
nvidia-smi || true

export HF_ENDPOINT="${HF_ENDPOINT:-https://hf-mirror.com}"
export HF_HUB_DOWNLOAD_TIMEOUT="${HF_HUB_DOWNLOAD_TIMEOUT:-120}"

echo "[4/4] Smoke testing LLM API"
python "$ROOT/scripts/smoke_llm_api.py" --primary qwen --max-provider-switches 1

echo "Setup complete"
echo "Run full SWE-bench Verified:"
echo "  source $VENV/bin/activate"
echo "  cd $ROOT"
echo "  python experiments/run_swebench.py --dataset princeton-nlp/SWE-bench_Verified --split test --primary qwen --output data/swebench_verified_results.jsonl"
