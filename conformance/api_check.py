# SPDX-License-Identifier: GPL-2.0-only
"""Live HTTP API checks. N/A until the implementation serves the API."""

from __future__ import annotations

import json
import urllib.error
import urllib.request


def api_available(base: str, timeout: float = 1.0) -> bool:
    try:
        with urllib.request.urlopen(base.rstrip("/") + "/api/v1/metrics", timeout=timeout) as resp:
            return resp.status == 200
    except (urllib.error.URLError, TimeoutError, ValueError):
        return False


def fetch_json(url: str, timeout: float = 2.0) -> object:
    with urllib.request.urlopen(url, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def live_api_status(base: str | None) -> str:
    if not base:
        return "n/a"
    if not api_available(base):
        return "n/a"
    return "required"
