# SPDX-License-Identifier: GPL-2.0-only
"""CLI entry point: python3 -m conformance.cross_host."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from conformance.cross_host.inventory import EXAMPLE, InventoryError, load_inventory
from conformance.cross_host.runner import run_cross_host
from conformance.cross_host.ssh import RecordingTransport, SshTransport


class FakeClock:
    def __init__(self) -> None:
        self.now = 0.0

    def time(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.now += float(seconds)


def main(
    argv: list[str] | None = None,
    *,
    transport=None,
    execute=None,
    clock=None,
    sleeper=None,
) -> int:
    parser = argparse.ArgumentParser(
        description="octovpn/octorsvpn cross-host interoperability runner"
    )
    parser.add_argument(
        "--inventory",
        type=Path,
        default=EXAMPLE,
        help="pretty JSON inventory (default: inventory.example.json)",
    )
    parser.add_argument("--report", default="cross-host-report.json")
    parser.add_argument("--swap", action="store_true", help="reverse server/client roles")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="print remote commands only; do not require filled placeholders",
    )
    args = parser.parse_args(argv)
    try:
        inventory = load_inventory(args.inventory)
    except InventoryError as exc:
        print(str(exc), file=sys.stderr)
        return 2

    if transport is None:
        targets = {
            name: host["ssh"] for name, host in inventory["hosts"].items()
        }
        if args.dry_run:
            transport = RecordingTransport(targets=targets, dry_run=True)
        else:
            transport = SshTransport(targets)

    kwargs = {
        "inventory": inventory,
        "transport": transport,
        "report_path": Path(args.report),
        "swap": args.swap,
        "dry_run": args.dry_run,
    }
    if args.dry_run or isinstance(transport, RecordingTransport):
        fake = FakeClock()
        kwargs["clock"] = clock or fake.time
        kwargs["sleeper"] = sleeper or fake.sleep
    elif clock is not None:
        kwargs["clock"] = clock
        kwargs["sleeper"] = sleeper
    if execute is not None:
        kwargs["execute"] = execute

    try:
        report = run_cross_host(**kwargs)
    except InventoryError as exc:
        print(str(exc), file=sys.stderr)
        return 2

    if args.dry_run and isinstance(transport, RecordingTransport):
        for item in transport.commands:
            print(f"{item['host']}: {item['remote']}")

    print(f"cross-host status: {report['status']}")
    for item in report["results"]:
        detail = item.get("detail", "")
        print(f"  {item['status']}: {item['name']} {detail}".rstrip())
    return 0 if report["status"] == "pass" else 1


if __name__ == "__main__":
    sys.exit(main())
