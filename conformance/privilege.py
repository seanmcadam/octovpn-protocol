# SPDX-License-Identifier: GPL-2.0-only
"""Privilege checks. CI must fail, never skip."""

from __future__ import annotations

import os
import shutil


def missing_privileges() -> list[str]:
    missing: list[str] = []
    if os.geteuid() != 0:
        missing.append("root")
    if shutil.which("ip") is None:
        missing.append("ip")
    if shutil.which("tc") is None:
        missing.append("tc")
    return missing


def require_privileges(*, ci: bool) -> None:
    missing = missing_privileges()
    if not missing:
        return
    message = "missing " + ", ".join(missing)
    if ci:
        raise RuntimeError(message + "; CI must not skip")
    raise RuntimeError(message)
