#!/usr/bin/env python3
"""Smoke test for MetaProbe LLM providers."""

from __future__ import annotations

import argparse
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from resilient_llm_client import ResilientLLMClient


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--primary", choices=["qwen", "hunyuan"], default="qwen")
    parser.add_argument("--timeout", type=int, default=30)
    parser.add_argument("--max-provider-switches", type=int, default=2)
    args = parser.parse_args()

    client = ResilientLLMClient(
        primary=args.primary,
        timeout=args.timeout,
        max_provider_switches=args.max_provider_switches,
        max_retries_per_provider=1,
    )
    resp, metrics = client.chat(
        messages=[{"role": "user", "content": "Reply with exactly: OK"}],
        request_overrides={"temperature": 0, "max_tokens": 8},
    )
    content = resp["choices"][0]["message"]["content"].strip()
    assert content, "empty LLM response"
    print(f"provider={metrics.provider}")
    print(f"status={metrics.status_code}")
    print(f"content={content[:80]}")
    print(client.get_stats_summary())


if __name__ == "__main__":
    main()
