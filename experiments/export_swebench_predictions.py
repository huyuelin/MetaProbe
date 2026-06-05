#!/usr/bin/env python3
"""Export MetaProbe JSONL records to SWE-bench prediction files."""

from __future__ import annotations

import argparse
import json
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--agent", default=None)
    parser.add_argument("--transform", default="issue_paraphrase")
    parser.add_argument("--model-name", default="metaprobe")
    args = parser.parse_args()

    selected = {}
    with open(args.input) as f:
        for line in f:
            if not line.strip():
                continue
            row = json.loads(line)
            if row.get("error"):
                continue
            if args.agent and row.get("agent") != args.agent:
                continue
            if args.transform and row.get("transform") != args.transform:
                continue
            patch = row.get("patch") or ""
            if not patch.strip():
                continue
            selected[row["task_id"]] = {
                "instance_id": row["task_id"],
                "model_name_or_path": args.model_name,
                "model_patch": patch,
            }

    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w") as f:
        for instance_id in sorted(selected):
            f.write(json.dumps(selected[instance_id], ensure_ascii=False) + "\n")
    print(f"wrote {len(selected)} predictions to {out}")


if __name__ == "__main__":
    main()
