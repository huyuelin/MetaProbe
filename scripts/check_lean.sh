#!/usr/bin/env bash
# Check MetaProbe Lean artifact. Does not modify files outside this code directory.
set -u
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT" || exit 1

if command -v lake >/dev/null 2>&1; then
  lake build
elif command -v lean >/dev/null 2>&1; then
  lean MetaProbe.lean
else
  echo "Lean executable not found. Install elan/Lean 4 or run on an environment with lake." >&2
  exit 127
fi
