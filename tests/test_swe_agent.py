"""Tests for agents/swe_agent.py."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from agents.swe_agent import SWEAgent, SWEAgentWithRetrieval
from metaprobe.mr_spec import Task, TransformedTask, TransformFamily


def _make_task() -> Task:
    return Task(
        repo="/tmp/repo",
        issue="Fix the failing add function",
        failing_tests=["test_add"],
        regression_tests=["test_sub"],
        repo_path="/tmp/repo",
        witness_patch="patch",
    )


class _MockLLM:
    def __init__(self, content):
        self.content = content
        self.calls = []

    def chat(self, messages, temperature=0.7):
        self.calls.append((messages, temperature))
        return {"choices": [{"message": {"content": self.content}}]}, None


def test_swe_agent_mock_solve_returns_patch():
    agent = SWEAgent()
    patch = agent.solve(_make_task())
    assert "--- a/placeholder" in patch


def test_swe_agent_build_prompt_contains_issue_and_tests():
    agent = SWEAgent()
    task = _make_task()
    prompt = agent._build_prompt(
        issue=task.issue,
        repo_path=task.repo_path,
        failing_tests=task.failing_tests,
        regression_tests=task.regression_tests,
    )
    assert task.issue in prompt
    assert "test_add" in prompt
    assert "test_sub" in prompt


def test_swe_agent_extracts_diff_from_markdown():
    llm = _MockLLM("```diff\n--- a/x\n+++ b/x\n@@ -1 +1 @@\n-a\n+b\n```")
    agent = SWEAgent(llm)
    patch = agent.solve(_make_task())
    assert patch.startswith("--- a/x")
    assert "+b" in patch


def test_swe_agent_parse_patch():
    patch = "--- a/x.py\n+++ b/x.py\n@@ -1 +1 @@\n-a\n+b\n"
    parsed = SWEAgent.parse_patch(patch)
    assert parsed["valid"] is True
    assert parsed["hunks"] == 1
    assert "a/x.py" in parsed["files"]


def test_swe_agent_clear_history():
    agent = SWEAgent()
    agent._conversation_history.append({"role": "user", "content": "x"})
    agent.clear_history()
    assert agent._conversation_history == []


def test_swe_agent_temperature_clamped():
    agent = SWEAgent()
    agent.set_temperature(9.0)
    assert agent._temperature == 2.0
    agent.set_temperature(-1.0)
    assert agent._temperature == 0.0


def test_swe_agent_with_retrieval_uses_context():
    def retriever(issue, repo):
        return ["def add(a, b): return a - b"]

    llm = _MockLLM("--- a/x\n+++ b/x\n")
    agent = SWEAgentWithRetrieval(llm, retriever=retriever)
    patch = agent.solve(_make_task())
    assert patch.startswith("--- a/x")
    assert llm.calls
    messages, _ = llm.calls[0]
    assert "Relevant code context" in messages[1]["content"]
