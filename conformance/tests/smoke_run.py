#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""CI entry point for the unprivileged harness smoke run."""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from conformance.smoke import run_smoke


def main() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        report = run_smoke(Path(tmp))
    print(f"smoke status: {report['status']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
