#!/usr/bin/env python3
"""Small OpenAI-compatible chat client used by MetaProbe experiments."""

from __future__ import annotations

import json
import random
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple


@dataclass
class RequestMetrics:
    success: bool
    latency_s: float
    attempt: int
    status_code: Optional[int]
    error: Optional[str]


class APIStatusError(RuntimeError):
    def __init__(self, message: str, status_code: Optional[int] = None) -> None:
        super().__init__(message)
        self.status_code = status_code


class OpenAICompatChatClient:
    """Minimal Chat Completions client with retry and endpoint fallback."""

    def __init__(
        self,
        api_key: str,
        base_url: str,
        model: str,
        timeout: int = 120,
        max_retries: int = 3,
        retry_base_delay: float = 1.0,
        retry_jitter: float = 0.3,
        retry_backoff_factor: float = 2.0,
        max_retry_delay: float = 30.0,
        endpoint_paths: Optional[List[str]] = None,
    ) -> None:
        assert api_key, "api_key must not be empty"
        assert base_url, "base_url must not be empty"
        assert model, "model must not be empty"
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout = timeout
        self.max_retries = max_retries
        self.retry_base_delay = retry_base_delay
        self.retry_jitter = retry_jitter
        self.retry_backoff_factor = retry_backoff_factor
        self.max_retry_delay = max_retry_delay
        self.overload_threshold = 50
        self.overload_cooldown = 10
        self.endpoint_paths = endpoint_paths or self._default_paths(self.base_url)
        self.endpoint = self._join(self.base_url, self.endpoint_paths[0])

    @staticmethod
    def _default_paths(base_url: str) -> List[str]:
        if base_url.endswith("/v1") or base_url.endswith("/compatible-mode/v1"):
            return ["/chat/completions"]
        return ["/v1/chat/completions", "/chat/completions"]

    @staticmethod
    def _join(base_url: str, path: str) -> str:
        return base_url.rstrip("/") + "/" + path.lstrip("/")

    def chat(
        self,
        messages: List[Dict[str, Any]],
        stream: bool = False,
        request_overrides: Optional[Dict[str, Any]] = None,
        debug: bool = False,
    ) -> Tuple[Dict[str, Any], RequestMetrics]:
        assert messages, "messages must not be empty"
        request_overrides = request_overrides or {}
        payload: Dict[str, Any] = {
            "model": request_overrides.pop("model", self.model),
            "messages": messages,
            "stream": stream,
        }
        payload.update(request_overrides)

        start = time.monotonic()
        last_error: Optional[Exception] = None
        attempts = 0
        for attempt in range(1, self.max_retries + 1):
            attempts = attempt
            for path in self.endpoint_paths:
                endpoint = self._join(self.base_url, path)
                self.endpoint = endpoint
                try:
                    response = self._post_json(endpoint, payload)
                    return response, RequestMetrics(True, time.monotonic() - start, attempts, 200, None)
                except Exception as exc:
                    last_error = exc
                    status_code = getattr(exc, "status_code", None)
                    if status_code not in (404, 429, 500, 502, 503, 504, None):
                        raise
            if attempt < self.max_retries:
                delay = min(self.max_retry_delay, self.retry_base_delay * (self.retry_backoff_factor ** (attempt - 1)))
                delay += random.uniform(0, self.retry_jitter)
                time.sleep(delay)

        latency = time.monotonic() - start
        status_code = getattr(last_error, "status_code", None)
        raise APIStatusError(
            f"all chat completion attempts failed after {attempts} retries in {latency:.1f}s: {last_error}",
            status_code=status_code,
        )

    def _post_json(self, endpoint: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        body = json.dumps(payload).encode("utf-8")
        request = urllib.request.Request(
            endpoint,
            data=body,
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                raw = response.read().decode("utf-8")
                return json.loads(raw)
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")[:1000]
            raise APIStatusError(f"HTTP {exc.code} from {endpoint}: {detail}", status_code=exc.code) from exc
        except urllib.error.URLError as exc:
            raise APIStatusError(f"URL error from {endpoint}: {exc.reason}", status_code=None) from exc
