#!/usr/bin/env python3
"""SWE-bench dataset loading helpers for MetaProbe."""

from __future__ import annotations

import ast
import json
from dataclasses import asdict
from typing import Any, Dict, Iterable, List, Optional

from metaprobe.mr_spec import Task


def parse_test_list(value: Any) -> List[str]:
    if value is None:
        return []
    if isinstance(value, list):
        return [str(x) for x in value]
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return []
        try:
            parsed = ast.literal_eval(text)
            if isinstance(parsed, list):
                return [str(x) for x in parsed]
        except Exception:
            pass
        return [line.strip() for line in text.splitlines() if line.strip()]
    return []


def load_swebench_dataset(dataset_name: str, split: str, limit: Optional[int] = None, streaming: bool = True, local_path: Optional[str] = None) -> List[Dict[str, Any]]:
    """Load SWE-bench dataset from HuggingFace or local JSONL file.

    Args:
        dataset_name: HuggingFace dataset name (e.g., 'princeton-nlp/SWE-bench_Verified')
        split: Dataset split (e.g., 'test')
        limit: Maximum number of rows to load
        streaming: Whether to use streaming mode (ignored for local files)
        local_path: Path to local JSONL file. If provided, load from local file instead of HuggingFace.

    Returns:
        List of dataset rows (dicts).
    """
    if local_path is not None:
        # Load from local JSONL file
        import os
        if not os.path.exists(local_path):
            raise FileNotFoundError(f"Local dataset file not found: {local_path}")
        rows = []
        with open(local_path, 'r') as f:
            for idx, line in enumerate(f):
                if limit is not None and idx >= limit:
                    break
                if not line.strip():
                    continue
                rows.append(json.loads(line))
        assert rows, f"No rows loaded from local file={local_path!r}"
        return rows

    # Load from HuggingFace
    try:
        from datasets import load_dataset
    except ImportError as exc:
        raise RuntimeError("datasets is required. Install with: pip install -r requirements.txt") from exc

    ds = load_dataset(dataset_name, split=split, streaming=streaming)
    rows = []
    for idx, row in enumerate(ds):
        if limit is not None and idx >= limit:
            break
        rows.append(dict(row))
    assert rows, f"No rows loaded from dataset={dataset_name!r}, split={split!r}"
    return rows


def row_to_task(row: Dict[str, Any]) -> Task:
    instance_id = str(row.get("instance_id") or row.get("id") or row.get("task_id"))
    repo = str(row.get("repo") or "")
    issue = str(row.get("problem_statement") or row.get("issue") or "")
    failing_tests = parse_test_list(row.get("FAIL_TO_PASS") or row.get("fail_to_pass"))
    regression_tests = parse_test_list(row.get("PASS_TO_PASS") or row.get("pass_to_pass"))
    witness_patch = str(row.get("patch") or row.get("gold_patch") or "")
    return Task(
        repo=repo,
        issue=issue,
        failing_tests=failing_tests,
        regression_tests=regression_tests,
        repo_path=None,
        commit=str(row.get("base_commit") or ""),
        task_id=instance_id,
        witness_patch=witness_patch,
    )


def load_tasks(dataset_name: str, split: str, limit: Optional[int] = None, streaming: bool = True, local_path: Optional[str] = None) -> List[Task]:
    """Load tasks from HuggingFace or local JSONL file.

    Args:
        dataset_name: HuggingFace dataset name or ignored if local_path provided.
        split: Dataset split (ignored if local_path provided).
        limit: Max number of tasks to load.
        streaming: Whether to use streaming (ignored for local files).
        local_path: Path to local JSONL file. If provided, load from local file.

    Returns:
        List of Task objects.
    """
    rows = load_swebench_dataset(dataset_name, split, limit, streaming=streaming, local_path=local_path)
    return [row_to_task(row) for row in rows]
