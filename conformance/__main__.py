# SPDX-License-Identifier: GPL-2.0-only
"""CLI entry point: python3 -m conformance."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from conformance.build import build
from conformance.modes import IMPLEMENTATIONS, MODES, resolve_run
from conformance.runner import run_harness


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="octovpn protocol conformance harness")
    parser.add_argument("--mode", choices=MODES, required=True)
    parser.add_argument("--implementation", choices=IMPLEMENTATIONS)
    parser.add_argument("--workdir", default="conformance-work")
    parser.add_argument("--report", default="conformance-report.json")
    parser.add_argument("--ci", action="store_true")
    parser.add_argument("--go-src", type=Path)
    parser.add_argument("--rust-src", type=Path)
    parser.add_argument("--api-base")
    args = parser.parse_args(argv)

    implementation, error = resolve_run(
        mode=args.mode,
        implementation=args.implementation,
        go_src=args.go_src,
        rust_src=args.rust_src,
    )
    if error:
        print(error, file=sys.stderr)
        return 2

    workdir = Path(args.workdir)
    workdir.mkdir(parents=True, exist_ok=True)
    bins: dict = {}
    if args.go_src:
        bins["octovpn"] = build("octovpn", args.go_src, workdir / "bin-go")
    if args.rust_src:
        bins["octorsvpn"] = build("octorsvpn", args.rust_src, workdir / "bin-rust")

    report = run_harness(
        mode=args.mode,
        workdir=workdir,
        report_path=Path(args.report),
        bins=bins,
        ci=args.ci,
        api_base=args.api_base,
        implementation=implementation,
    )
    print(f"conformance status: {report['status']}")
    for item in report["results"]:
        detail = item.get("detail", "")
        print(f"  {item['status']}: {item['name']} {detail}".rstrip())
    if report["status"] == "pass":
        return 0
    if report["status"] == "expected_failure":
        print(
            "EXPECTED FAILURE: the built binaries do not yet implement the "
            "proposed CLI contract (run --config FILE, version --json with "
            "implementation/version/protocol/commit, peer --metrics). "
            "This job stays red until that contract lands.",
            file=sys.stderr,
        )
        return 1
    return 1


if __name__ == "__main__":
    sys.exit(main())
