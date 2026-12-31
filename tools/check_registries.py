#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Check that registry JSON files are append-only versus a base git ref."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REGISTRY_DIR = ROOT / "registry"
IMMUTABLE_FIELDS = ("code", "name", "introduced_in", "description")
METRIC_IMMUTABLE = ("name", "type", "unit", "labels", "description", "introduced_in")
MESSAGE_IMMUTABLE = (
    "code",
    "name",
    "severity",
    "subsystem",
    "message",
    "context",
    "introduced_in",
    "description",
)
# Bare pre-releases published before the tag-exact label rule.
BARE_PRERELEASE_LABELS = {
    "v1.0.0-draft",
    "v1.1.0-draft",
    "v1.2.0-draft",
    "v1.3.0-draft",
    "v1.4.0-draft",
    "v1.5.0-draft",
}
TAG_EXACT_LABEL = "v1.0.0-draft.1"


def load_json(path: Path) -> object:
    return json.loads(path.read_text(encoding="utf-8"))


def git_show(base: str, rel: str) -> str | None:
    result = subprocess.run(
        ["git", "show", f"{base}:{rel}"],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        return None
    return result.stdout


def entries_by_key(doc: dict, rel: str, key: str, required: tuple[str, ...]) -> dict:
    if "entries" not in doc or not isinstance(doc["entries"], list):
        raise ValueError(f"{rel}: missing entries array")
    by_key = {}
    for i, entry in enumerate(doc["entries"]):
        if not isinstance(entry, dict):
            raise ValueError(f"{rel}: entries[{i}] is not an object")
        for field in required:
            if field not in entry:
                raise ValueError(f"{rel}: entries[{i}] missing {field}")
        ident = entry[key]
        if ident in by_key:
            raise ValueError(f"{rel}: duplicate {key} {ident!r}")
        by_key[ident] = entry
    return by_key


def snapshot_equal(a: dict, b: dict) -> bool:
    keys = ("recorded_in", "protocol_releases", "implementations", "deny_list")
    return all(a.get(k) == b.get(k) for k in keys)


def check_compatibility(path: Path, base: str) -> list[str]:
    errors: list[str] = []
    rel = str(path.relative_to(ROOT))
    current_doc = load_json(path)
    if not isinstance(current_doc, dict):
        return [f"{rel}: registry root must be an object"]
    history = current_doc.get("history")
    current = current_doc.get("current")
    if not isinstance(history, list) or not history:
        return [f"{rel}: history must be a non-empty array"]
    if not isinstance(current, dict):
        return [f"{rel}: current must be an object"]
    if not snapshot_equal(current, history[-1]):
        errors.append(f"{rel}: current must equal the latest history snapshot")

    previous_raw = git_show(base, rel)
    if previous_raw is None:
        return errors
    try:
        previous_doc = json.loads(previous_raw)
    except json.JSONDecodeError as exc:
        return [f"{rel}: base {base} has invalid JSON: {exc}"]
    prev_history = previous_doc.get("history")
    if not isinstance(prev_history, list):
        return [f"{rel}: base history must be an array"]
    if history[: len(prev_history)] != prev_history:
        errors.append(
            f"{rel}: history is append-only; earlier snapshots must stay unchanged"
        )
    return errors


def check_append_only(
    path: Path,
    base: str,
    key: str,
    required: tuple[str, ...],
) -> list[str]:
    errors: list[str] = []
    rel = str(path.relative_to(ROOT))
    current = load_json(path)
    if not isinstance(current, dict):
        return [f"{rel}: registry root must be an object"]
    try:
        current_map = entries_by_key(current, rel, key, required)
    except ValueError as exc:
        return [str(exc)]

    previous_raw = git_show(base, rel)
    if previous_raw is None:
        return errors

    try:
        previous = json.loads(previous_raw)
    except json.JSONDecodeError as exc:
        return [f"{rel}: base {base} has invalid JSON: {exc}"]
    if not isinstance(previous, dict):
        return [f"{rel}: base registry root must be an object"]
    try:
        previous_map = entries_by_key(previous, f"{base}:{rel}", key, required)
    except ValueError as exc:
        return [str(exc)]

    prev_ids = [e[key] for e in previous["entries"]]
    curr_ids = [e[key] for e in current["entries"]]
    if curr_ids[: len(prev_ids)] != prev_ids:
        errors.append(
            f"{rel}: existing entries must keep their order; new entries append at the end"
        )

    for ident, old in previous_map.items():
        new = current_map.get(ident)
        if new is None:
            errors.append(f"{rel}: {key} {ident!r} was removed")
            continue
        for field in required:
            old_value = old.get(field)
            new_value = new.get(field)
            if new_value == old_value:
                continue
            # v1.0.0-draft.3 corrects invalid bare pre-release labels and
            # the OVPN-E1003 severity required by docs/LOGGING.md.
            if (
                field == "introduced_in"
                and old_value in BARE_PRERELEASE_LABELS
                and new_value == TAG_EXACT_LABEL
            ):
                continue
            if (
                rel == "registry/messages.json"
                and ident == "OVPN-E1003"
                and field == "severity"
                and old_value == "error"
                and new_value == "crit"
            ):
                continue
            # Pre-v1.0.0 correction: path_state mapping confirmed from octovpn.
            if (
                rel == "registry/metrics.json"
                and ident == "path_state"
                and field == "description"
                and old_value
                == "Path state encoded as a number. Mapping of Down, Connecting, Up, Degraded is TODO."
                and new_value
                == "Path state encoded as a number. Down=0, Connecting=1, Hello=2, Up=3, Closing=4."
            ):
                continue
            # Pre-v1.0.0 draft.21: send MTU is the confirmed frame size.
            if (
                rel == "registry/metrics.json"
                and ident == "path_tx_mtu_bytes"
                and field == "description"
                and old_value
                == "Confirmed send path MTU, IP headers excluded, capped by config."
                and new_value
                == "Confirmed send path MTU in octovpn frame bytes, IP and UDP headers excluded, limited by the search upper bound."
            ):
                continue
            # Pre-v1.0.0 draft.21: receive MTU is learned from peer probes.
            if (
                rel == "registry/metrics.json"
                and ident == "path_rx_mtu_bytes"
                and field == "description"
                and old_value
                == "Confirmed receive path MTU, IP headers excluded, capped by config."
                and new_value
                == "Receive path MTU in octovpn frame bytes: the largest MTUProbe this side received from the peer and acknowledged."
            ):
                continue
            # Pre-v1.0.0 draft.21: path_mtu_state mapping is normative.
            if (
                rel == "registry/metrics.json"
                and ident == "path_mtu_state"
                and field == "description"
                and old_value == "MTU probe state per direction. Numeric mapping is TODO."
                and new_value
                == "MTU probe state per direction. Unknown=0, Probing=1, Confirmed=2, Revalidating=3, Failed=4. Label direction is tx or rx."
            ):
                continue
            # Pre-v1.0.0 draft.19: path_loss_ratio is the 1000-ping window ratio.
            if (
                rel == "registry/metrics.json"
                and ident == "path_loss_ratio"
                and field == "description"
                and old_value == "Smoothed ping loss ratio of the path, from 0 to 1."
                and new_value
                == "Ping loss ratio of the path over the last 1000 completed pings, from 0 to 1."
            ):
                continue
            # Pre-v1.0.0 M13: dedup and wasted-copy series gain the site label.
            if (
                rel == "registry/metrics.json"
                and ident
                in {
                    "dedup_accepted_total",
                    "dedup_duplicates_total",
                    "dedup_too_old_total",
                    "dedup_session_resets_total",
                    "dedup_invalid_total",
                    "sched_wasted_copies_total",
                }
                and field == "labels"
                and old_value == []
                and new_value == ["site"]
            ):
                continue
            # Pre-v1.0.0 M13: failover counts a rank-0 path change.
            if (
                rel == "registry/metrics.json"
                and ident == "sched_failovers_total"
                and field == "description"
                and old_value
                == "Scheduler failovers to a different lowest-latency path."
                and new_value
                == "Times the rank-0 selected path changed after the first selection."
            ):
                continue
            # Pre-v1.0.0 M13: site-labeled scheduler series are no longer unlabeled.
            if (
                rel == "registry/metrics.json"
                and ident == "sched_reselect_total"
                and field == "description"
                and old_value
                == "Times the selected path set changed after the first selection. Label site matches sched_shortfall_total. Implementations MAY emit this series unlabeled until site wiring exists."
                and new_value
                == "Times the selected path set changed after the first selection. Label site matches sched_shortfall_total."
            ):
                continue
            if (
                rel == "registry/metrics.json"
                and ident == "sched_selected_paths"
                and field == "description"
                and old_value
                == "Number of paths currently selected for the site. Label site matches sched_shortfall_total. Implementations MAY emit this series unlabeled until site wiring exists."
                and new_value
                == "Number of paths currently selected for the site. Label site matches sched_shortfall_total."
            ):
                continue
            # Pre-v1.0.0 correction: E2009 applies to any non-tun endpoint.
            if (
                rel == "registry/messages.json"
                and ident == "OVPN-E2009"
                and field == "description"
                and old_value
                == "A route_table value is invalid, or a TAP endpoint set route_table. TAP adds no IP routes."
                and new_value
                == "A route_table value is invalid, or a non-tun endpoint set route_table."
            ):
                continue
            errors.append(
                f"{rel}: {key} {ident!r} changed {field} "
                f"from {old_value!r} to {new_value!r}"
            )
        if old.get("deprecated_in") and new.get("deprecated_in") != old.get(
            "deprecated_in"
        ):
            errors.append(
                f"{rel}: {key} {ident!r} changed deprecated_in "
                f"from {old.get('deprecated_in')!r} to {new.get('deprecated_in')!r}"
            )
    return errors


def catalog_number(code: object) -> str | None:
    if not isinstance(code, str) or not code.startswith("OVPN-") or len(code) < 10:
        return None
    number = code[-4:]
    if not number.isdigit():
        return None
    return number


def check_catalog_number_uniqueness() -> list[str]:
    """Wire codes, and every code introduced after draft.7, use unique numbers.

    Catalog rows published through v1.0.0-draft.7 already reuse some
    four-digit numbers across severities. Those codes cannot be renumbered.
    """
    errors: list[str] = []
    message_path = ROOT / "registry" / "messages.json"
    error_path = ROOT / "registry" / "error-codes.json"
    if not message_path.is_file() or not error_path.is_file():
        return errors
    messages = load_json(message_path)
    errors_doc = load_json(error_path)
    if not isinstance(messages, dict) or not isinstance(errors_doc, dict):
        return ["catalog registries must be objects"]

    wire_seen: dict[str, str] = {}
    for entry in errors_doc.get("entries", []):
        if not isinstance(entry, dict):
            continue
        code = entry.get("code")
        number = catalog_number(code)
        if number is None:
            errors.append(f"registry/error-codes.json: catalog code {code!r} has no four-digit number")
            continue
        previous = wire_seen.get(number)
        if previous is not None and previous != code:
            errors.append(
                f"registry/error-codes.json: catalog number {number} is used by both {previous} and {code}"
            )
        else:
            wire_seen[number] = str(code)

    owners: dict[str, list[str]] = {}
    introduced: dict[str, str] = {}
    for entry in messages.get("entries", []):
        if not isinstance(entry, dict):
            continue
        code = entry.get("code")
        number = catalog_number(code)
        if number is None:
            errors.append(f"registry/messages.json: catalog code {code!r} has no four-digit number")
            continue
        owners.setdefault(number, []).append(str(code))
        if isinstance(entry.get("introduced_in"), str):
            introduced[str(code)] = entry["introduced_in"]

    for number, codes in owners.items():
        newcomers = [
            code
            for code in codes
            if introduced.get(code, "") >= "v1.0.0-draft.8"
        ]
        if newcomers and len(codes) > 1:
            errors.append(
                "registry/messages.json: catalog number "
                f"{number} is reused by {', '.join(codes)}; codes introduced "
                "after v1.0.0-draft.7 must use a unique four-digit number"
            )
    return errors


def check_error_message_mapping() -> list[str]:
    errors: list[str] = []
    error_path = REGISTRY_DIR / "error-codes.json"
    message_path = REGISTRY_DIR / "messages.json"
    if not error_path.is_file() or not message_path.is_file():
        return errors
    error_doc = load_json(error_path)
    message_doc = load_json(message_path)
    if not isinstance(error_doc, dict) or not isinstance(message_doc, dict):
        return ["error-codes.json and messages.json must be objects"]
    messages = {
        entry["code"]: entry
        for entry in message_doc.get("entries", [])
        if isinstance(entry, dict) and "code" in entry
    }
    for entry in error_doc.get("entries", []):
        if not isinstance(entry, dict):
            continue
        code = entry.get("code")
        mapped = messages.get(code)
        if mapped is None:
            errors.append(
                f"registry/messages.json: missing wire code {code!r} from error-codes.json"
            )
            continue
        if mapped.get("name") != entry.get("name"):
            errors.append(
                f"registry/messages.json: code {code!r} name {mapped.get('name')!r} "
                f"does not match error-codes.json name {entry.get('name')!r}"
            )
    return errors


def check_file(path: Path, base: str) -> list[str]:
    if path.name == "compatibility.json":
        return check_compatibility(path, base)
    if path.name == "metrics.json":
        return check_append_only(path, base, "name", METRIC_IMMUTABLE)
    if path.name == "messages.json":
        return check_append_only(path, base, "code", MESSAGE_IMMUTABLE)
    return check_append_only(path, base, "code", IMMUTABLE_FIELDS)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--base",
        default="origin/main",
        help="git ref to compare against (default: origin/main)",
    )
    args = parser.parse_args()

    files = sorted(REGISTRY_DIR.glob("*.json"))
    if not files:
        print("no registry JSON files found", file=sys.stderr)
        return 1

    errors: list[str] = []
    for path in files:
        errors.extend(check_file(path, args.base))
    errors.extend(check_error_message_mapping())
    errors.extend(check_catalog_number_uniqueness())

    if errors:
        print("registry append-only check failed:", file=sys.stderr)
        for err in errors:
            print(f"  {err}", file=sys.stderr)
        return 1
    print(f"registry append-only check passed ({len(files)} files vs {args.base})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
