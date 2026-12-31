# SPDX-License-Identifier: GPL-2.0-only
"""Protocol draft ordering for scenario gating."""

from __future__ import annotations

import re

DRAFT = re.compile(r"^v?1\.0\.0-draft\.(\d+)$")


def draft_number(tag: str) -> int:
    match = DRAFT.match(tag.strip())
    if not match:
        raise ValueError(f"unsupported protocol tag {tag!r}")
    return int(match.group(1))


def supports(pinned: str, minimum: str) -> bool:
    return draft_number(pinned) >= draft_number(minimum)


def both_support(left: str, right: str, minimum: str) -> bool:
    return supports(left, minimum) and supports(right, minimum)
