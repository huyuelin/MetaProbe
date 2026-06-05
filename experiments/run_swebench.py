#!/usr/bin/env python3
"""Run MetaProbe over SWE-bench / SWE-bench Verified.

This script downloads SWE-bench through HuggingFace datasets, applies MetaProbe
transform families, calls the configured coding agents through ResilientLLMClient,
and writes JSONL records that can be resumed and analyzed.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any, Dict, Iterable, List

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from agents.aider import AiderAgent
from agents.agentless import AgentlessAgent
from agents.autocoderover import AutoCodeRoverAgent
from agents.openhands import OpenHandsAgent
from agents.swe_agent import SWEAgent
from metaprobe.cer import CERComputer
from metaprobe.mr_spec import Task
from metaprobe.pear import PEARAdjudicator
from resilient_llm_client import ResilientLLMClient
from swebench_loader import load_tasks
from transforms.api_relocate import APIArgRelocator
from transforms.distractor import DistractorInserter
from transforms.guard_relocate import GuardRelocator
from transforms.paraphrase import IssueParaphraser
from transforms.refactor import SemanticRefactorer
from transforms.test_rewrite import EquivalentTestRewriter


def make_transforms(llm):
    return [
        IssueParaphraser(llm),
        SemanticRefactorer(llm),
        EquivalentTestRewriter(llm),
        DistractorInserter(llm),
        GuardRelocator(llm),
        APIArgRelocator(llm),
    ]


def make_agents(llm, names: List[str]):
    all_agents = {
        "swe-agent": SWEAgent(llm),
        "aider": AiderAgent(llm),
        "openhands": OpenHandsAgent(llm),
        "autocoderover": AutoCodeRoverAgent(llm),
        "agentless": AgentlessAgent(llm),
    }
    return [all_agents[name] for name in names]


def completed_keys(path: Path) -> set[tuple[str, str, str]]:
    keys = set()
    if not path.exists():
        return keys
    with path.open() as f:
        for line in f:
            if not line.strip():
                continue
            record = json.loads(line)
            keys.add((record["task_id"], record["transform"], record["agent"]))
    return keys


def safe_pre(transform, task: Task) -> bool:
    try:
        return transform.pre(task)
    except Exception as exc:
        return False


def run_one(transform, agent, task: Task) -> Dict[str, Any]:
    start = time.monotonic()
    tt = transform.trans(task)
    patch = agent.solve_transformed(tt)

    # For SWE-bench-scale reproduction, exact dockerized execution is separated
    # from patch generation. This record preserves all data needed for later
    # official harness evaluation.
    cer = []
    region_match = bool(patch and task.witness_patch and any(tok in patch for tok in task.witness_patch.split()[:20]))
    pear = PEARAdjudicator().adjudicate(
        patch=patch,
        region_match=region_match,
        cer_region=cer,
        test_pass=False,
        generated_test_pass=None,
        mutation_support=None,
    )
    return {
        "task_id": task.task_id,
        "repo": task.repo,
        "base_commit": task.commit,
        "transform": transform.name,
        "family": transform.family.value,
        "agent": agent.name,
        "issue_len": len(task.issue or ""),
        "n_fail_to_pass": len(task.failing_tests),
        "n_pass_to_pass": len(task.regression_tests),
        "patch": patch,
        "patch_len": len(patch or ""),
        "region_match_proxy": region_match,
        "pear_category": pear.category.value if pear.category else None,
        "pear_verdict": pear.verdict.value,
        "latency_s": time.monotonic() - start,
        "created_at": int(time.time()),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    default_output = str(ROOT / "data" / "swebench_results.jsonl")
    parser.add_argument("--dataset", default="princeton-nlp/SWE-bench_Verified")
    parser.add_argument("--split", default="test")
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--smoke_test", action="store_true")
    parser.add_argument("--num_tasks", type=int, default=None)
    parser.add_argument("--output", default=default_output)
    parser.add_argument("--primary", choices=["qwen", "hunyuan"], default="qwen")
    parser.add_argument("--agents", default="swe-agent,aider,openhands,autocoderover,agentless")
    parser.add_argument("--transforms", default="all")
    parser.add_argument("--max-provider-switches", type=int, default=2)
    parser.add_argument("--timeout", type=int, default=120)
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--no-streaming", action="store_true")
    parser.add_argument("--local-dataset", default=None, help="Path to local JSONL dataset file (skip HuggingFace download)")
    args = parser.parse_args()
    if args.smoke_test:
        args.limit = args.num_tasks or args.limit or 10
        if args.output == default_output:
            args.output = str(ROOT / "data" / "swebench_smoke_results.jsonl")
        if args.agents == "swe-agent,aider,openhands,autocoderover,agentless":
            args.agents = "swe-agent,agentless"
        args.workers = min(args.workers, 2)

    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)

    llm = None if args.smoke_test else ResilientLLMClient(
        primary=args.primary,
        timeout=args.timeout,
        max_provider_switches=args.max_provider_switches,
        max_retries_per_provider=2,
    )
    print(f"Loading dataset={args.dataset} split={args.split} limit={args.limit} streaming={not args.no_streaming} smoke_test={args.smoke_test}", flush=True)
    tasks = load_tasks(args.dataset, args.split, args.limit, streaming=not args.no_streaming, local_path=args.local_dataset)
    transforms = make_transforms(llm)
    if args.transforms != "all":
        wanted = set(args.transforms.split(","))
        transforms = [t for t in transforms if t.name in wanted]
    agents = make_agents(llm, [x.strip() for x in args.agents.split(",") if x.strip()])

    done = completed_keys(out)
    print(f"Loaded {len(tasks)} tasks, {len(transforms)} transforms, {len(agents)} agents", flush=True)
    print(f"Resuming from {len(done)} completed records: {out}", flush=True)

    jobs = []
    for task in tasks:
        for transform in transforms:
            if not safe_pre(transform, task):
                continue
            for agent in agents:
                key = (task.task_id or "unknown", transform.name, agent.name)
                if key not in done:
                    jobs.append((key, task, transform, agent))
    print(f"Pending records: {len(jobs)} with workers={args.workers}", flush=True)

    def execute(job):
        key, task, transform, agent = job
        try:
            record = run_one(transform, agent, task)
        except Exception as exc:
            record = {
                "task_id": task.task_id,
                "repo": task.repo,
                "base_commit": task.commit,
                "transform": transform.name,
                "family": transform.family.value,
                "agent": agent.name,
                "error": repr(exc),
                "created_at": int(time.time()),
            }
        return key, record

    with out.open("a") as f, ThreadPoolExecutor(max_workers=max(args.workers, 1)) as pool:
        futures = [pool.submit(execute, job) for job in jobs]
        for fut in as_completed(futures):
            key, record = fut.result()
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
            f.flush()
            done.add(key)
            print(json.dumps({k: record.get(k) for k in ["task_id", "transform", "agent", "patch_len", "error"] if k in record}, ensure_ascii=False), flush=True)

    print("done")
    if llm is not None:
        print(llm.get_stats_summary())
    else:
        print("smoke_test offline mode: no provider calls")


if __name__ == "__main__":
    main()
