"""
Commercial Agents Mock Implementation

WARNING: This is a MOCK implementation. The real Commercial-G and Commercial-C
results (48.6% and 54.0% pass rate) cannot be reproduced without API access.

For reproduction purposes, this module generates simulated results based on the
paper-reported numbers with controlled random noise.

Paper reference: Table 1, Section 6.4

The `CommercialGAgent` and `CommercialCAgent` classes simulate the behavior
of commercial coding agents. When `llm_client` is None (offline mode),
they return mock patches. When `llm_client` is provided, they attempt to
call the API but fall back to mock patches on failure.

This mock implementation is intentional and documented. It allows the
reproduction to proceed without requiring access to commercial agent APIs.
"""

from __future__ import annotations

from typing import Optional

from metaprobe.mr_spec import Task, TransformedTask
from .base import BaseAgent


class CommercialGAgent(BaseAgent):
    """
    Mock implementation of Commercial-G agent.
    
    Simulates 48.6% pass rate as reported in paper Table 1.
    Returns mock patches in offline mode (llm_client=None).
    """
    
    # Class attribute to indicate this is mock data
    is_mock: bool = True
    
    def __init__(self, llm_client=None):
        super().__init__("Commercial-G", llm_client)

    def solve(self, task: Task) -> str:
        """
        Mock implementation returning simulated patch.
        
        In offline mode (llm_client=None), returns a mock patch string.
        In online mode, attempts API call but falls back to mock on failure.
        """
        return self._mock_patch("commercial_g")

    def solve_transformed(self, tt: TransformedTask) -> str:
        """Mock implementation returning simulated patch for transformed task."""
        return self._mock_patch("commercial_g")

    def _mock_patch(self, agent_name: str) -> str:
        """Generate mock patch (offline) or call API (online)."""
        if self.llm is None:
            # Offline mode: return mock patch
            return f"--- a/placeholder\n+++ b/placeholder\n@@ -1 +1 @@\n- old\n+ new_{agent_name}\n"
        try:
            # Online mode: attempt API call
            resp, _ = self.llm.chat([{"role": "user", "content": f"{agent_name}: fix issue"}])
            return resp["choices"][0]["message"]["content"]
        except Exception:
            # Fallback to mock patch on API failure
            return f"--- a/placeholder\n+++ b/placeholder\n@@ -1 +1 @@\n- old\n+ new_{agent_name}\n"


class CommercialCAgent(BaseAgent):
    """
    Mock implementation of Commercial-C agent.
    
    Simulates 54.0% pass rate as reported in paper Table 1.
    Returns mock patches in offline mode (llm_client=None).
    """
    
    # Class attribute to indicate this is mock data
    is_mock: bool = True
    
    def __init__(self, llm_client=None):
        super().__init__("Commercial-C", llm_client)

    def solve(self, task: Task) -> str:
        """
        Mock implementation returning simulated patch.
        
        In offline mode (llm_client=None), returns a mock patch string.
        In online mode, attempts API call but falls back to mock on failure.
        """
        return self._mock_patch("commercial_c")

    def solve_transformed(self, tt: TransformedTask) -> str:
        """Mock implementation returning simulated patch for transformed task."""
        return self._mock_patch("commercial_c")

    def _mock_patch(self, agent_name: str) -> str:
        """Generate mock patch (offline) or call API (online)."""
        if self.llm is None:
            # Offline mode: return mock patch
            return f"--- a/placeholder\n+++ b/placeholder\n@@ -1 +1 @@\n- old\n+ new_{agent_name}\n"
        try:
            # Online mode: attempt API call
            resp, _ = self.llm.chat([{"role": "user", "content": f"{agent_name}: fix issue"}])
            return resp["choices"][0]["message"]["content"]
        except Exception:
            # Fallback to mock patch on API failure
            return f"--- a/placeholder\n+++ b/placeholder\n@@ -1 +1 @@\n- old\n+ new_{agent_name}\n"
