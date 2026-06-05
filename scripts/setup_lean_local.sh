#!/bin/bash
# Install Lean toolchain under this code directory, without touching user-level elan state.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
export ELAN_HOME="$ROOT/.elan"
export PATH="$ELAN_HOME/bin:$PATH"

if ! command -v elan >/dev/null 2>&1; then
  echo "Installing elan under $ELAN_HOME"
  mkdir -p "$ELAN_HOME"
  curl -sSfL https://raw.githubusercontent.com/leanprover/elan/master/elan-init.sh | sh -s -- -y --no-modify-path --default-toolchain leanprover/lean4:v4.14.0
fi

elan default leanprover/lean4:v4.14.0
lake build
