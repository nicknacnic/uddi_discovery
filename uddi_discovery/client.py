"""Sync httpx client for CSP.

Loads INFOBLOX_API_KEY from the symlinked `.env`. Stays sync because the MCP
tools and CLI run one operation at a time; concurrency is not the bottleneck —
CSP rate-limiting is.
"""

from __future__ import annotations

import os
import time
from pathlib import Path
from typing import Any

import httpx
from dotenv import load_dotenv

from .paths import CSP_BASE


def _load_env() -> None:
    here = Path(__file__).resolve().parent.parent
    env = here / ".env"
    if env.exists():
        load_dotenv(env)


class CSPError(RuntimeError):
    def __init__(self, status: int, path: str, body: str) -> None:
        super().__init__(f"CSP {status} on {path}: {body[:400]}")
        self.status = status
        self.path = path
        self.body = body


class CSPClient:
    def __init__(self, api_key: str | None = None, timeout: float = 30.0) -> None:
        _load_env()
        key = api_key or os.environ.get("INFOBLOX_API_KEY")
        if not key:
            raise RuntimeError("INFOBLOX_API_KEY not set (looked in env and ../reef/.env)")
        self._client = httpx.Client(
            base_url=CSP_BASE,
            timeout=timeout,
            headers={
                "Authorization": f"Token {key}",
                "Accept": "application/json",
                "Content-Type": "application/json",
                "User-Agent": "uddi-discovery/0.1",
            },
        )
        self._min_interval = 0.2  # 5 req/s default
        self._last_call = 0.0

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> "CSPClient":
        return self

    def __exit__(self, *exc: Any) -> None:
        self.close()

    def _throttle(self) -> None:
        gap = time.monotonic() - self._last_call
        if gap < self._min_interval:
            time.sleep(self._min_interval - gap)
        self._last_call = time.monotonic()

    def _request(self, method: str, path: str, *, params: Any = None, json: Any = None) -> Any:
        for attempt in range(4):
            self._throttle()
            resp = self._client.request(method, path, params=params, json=json)
            if resp.status_code == 429:
                time.sleep(2 ** attempt)
                continue
            if resp.status_code >= 400:
                raise CSPError(resp.status_code, path, resp.text)
            if not resp.text:
                return {}
            try:
                return resp.json()
            except Exception:
                return {"raw": resp.text}
        raise CSPError(429, path, "rate limited after 4 retries")

    def get(self, path: str, **params: Any) -> Any:
        return self._request("GET", path, params=params or None)

    def post(self, path: str, body: Any) -> Any:
        return self._request("POST", path, json=body)

    def patch(self, path: str, body: Any) -> Any:
        return self._request("PATCH", path, json=body)

    def delete(self, path: str) -> Any:
        return self._request("DELETE", path)
