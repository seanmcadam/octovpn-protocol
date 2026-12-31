#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Tiny draft.22 CLI stubs for the harness smoke run."""

from __future__ import annotations

import json
import os
import signal
import sys
import time
from pathlib import Path


def version_json(implementation: str, protocol: str) -> None:
    json.dump(
        {
            "implementation": implementation,
            "version": "v0.0.0-smoke",
            "protocol": protocol,
            "commit": "unknown",
        },
        sys.stdout,
    )
    sys.stdout.write("\n")


def write_snapshot(path: Path) -> None:
    payload = {
        "generated_at": "2026-12-31T00:00:00Z",
        "version": "v0.0.0-smoke",
        "series": [
            {
                "name": "path_state",
                "type": "gauge",
                "labels": {"path": "wan"},
                "value": 3,
            },
            {
                "name": "octovpn_start_time_seconds",
                "type": "gauge",
                "labels": {},
                "value": 1,
            },
        ],
    }
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def daemon_main(implementation: str, protocol: str) -> int:
    args = sys.argv[1:]
    if not args or args[0] in {"help", "--help", "-h"}:
        print(f"{implementation} run [--config FILE] [--metrics FILE]")
        print("run --config FILE")
        return 0
    if args[0] == "version":
        if "--json" not in args:
            print("v0.0.0-smoke")
            return 0
        version_json(implementation, protocol)
        return 0
    if args[0] != "run":
        print("unknown command", file=sys.stderr)
        return 2
    config = None
    metrics = None
    i = 1
    while i < len(args):
        if args[i] == "--config" and i + 1 < len(args):
            config = args[i + 1]
            i += 2
            continue
        if args[i] == "--metrics" and i + 1 < len(args):
            metrics = args[i + 1]
            i += 2
            continue
        print(f"unknown flag {args[i]}", file=sys.stderr)
        return 2
    if not config or not Path(config).is_file():
        print("missing config", file=sys.stderr)
        return 1
    metrics_path = Path(metrics) if metrics else None
    if metrics_path:
        write_snapshot(metrics_path)

    def on_usr1(signum, frame):
        if metrics_path:
            write_snapshot(metrics_path)

    signal.signal(signal.SIGUSR1, on_usr1)
    signal.signal(signal.SIGTERM, lambda signum, frame: sys.exit(0))
    while True:
        time.sleep(0.2)


def peer_main(implementation: str, protocol: str) -> int:
    args = sys.argv[1:]
    if not args or args[0] in {"help", "--help", "-h"}:
        print(
            f"{implementation}-peer --mode loop --site-id N --peer-site-id N "
            "--metrics FILE --listen ADDR"
        )
        return 0
    if args[0] == "version":
        version_json(implementation, protocol)
        return 0
    metrics = None
    if "--metrics" in args:
        metrics = args[args.index("--metrics") + 1]
    if metrics:
        write_snapshot(Path(metrics))
    signal.signal(signal.SIGTERM, lambda signum, frame: sys.exit(0))
    while True:
        time.sleep(0.2)


def main() -> int:
    role = os.environ.get("FAKE_ROLE", "daemon")
    implementation = os.environ.get("FAKE_IMPL", "octovpn")
    protocol = os.environ.get("FAKE_PROTOCOL", "v1.0.0-draft.21")
    if role == "peer":
        return peer_main(implementation, protocol)
    return daemon_main(implementation, protocol)


if __name__ == "__main__":
    sys.exit(main())
