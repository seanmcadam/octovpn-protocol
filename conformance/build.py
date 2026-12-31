# SPDX-License-Identifier: GPL-2.0-only
"""Build implementation binaries from a source checkout."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path


def build(implementation: str, source: Path, out_dir: Path) -> dict[str, Path]:
    source = source.resolve()
    out_dir = out_dir.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    if implementation == "octovpn":
        env = os.environ.copy()
        for name, pkg in (
            ("octovpn", "./cmd/octovpn"),
            ("octovpn-peer", "./cmd/octovpn-peer"),
            ("octovpncfg", "./cmd/octovpncfg"),
        ):
            subprocess.run(
                ["go", "build", "-o", str(out_dir / name), pkg],
                cwd=source,
                check=True,
                env=env,
            )
        return {
            "daemon": out_dir / "octovpn",
            "peer": out_dir / "octovpn-peer",
            "config_tool": out_dir / "octovpncfg",
        }
    if implementation == "octorsvpn":
        subprocess.run(
            ["cargo", "build", "--release", "--bins"],
            cwd=source,
            check=True,
        )
        release = source / "target" / "release"
        return {
            "daemon": release / "octorsvpn",
            "peer": release / "octorsvpn-peer",
            "config_tool": release / "octorsvpncfg",
        }
    raise ValueError(f"unknown implementation {implementation!r}")
