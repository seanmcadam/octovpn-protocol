#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Validate testdata/wire manifest structure, release labels, and header offsets."""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WIRE = ROOT / "testdata" / "wire"
MANIFEST = WIRE / "manifest.json"
REGISTRY_DIR = ROOT / "registry"
REGISTRY_LABEL_FIELDS = ("introduced_in", "deprecated_in")

# SemVer 2.0.0, optional leading v. Numeric identifiers have no leading zeros.
SEMVER_RE = re.compile(
    r"^v?(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)"
    r"(?:-((?:0|[1-9]\d*|\d*[A-Za-z-][0-9A-Za-z-]*)"
    r"(?:\.(?:0|[1-9]\d*|\d*[A-Za-z-][0-9A-Za-z-]*))*))?"
    r"(?:\+[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?$"
)

TYPE_NAMES = {
    1: "Data",
    2: "Ping",
    3: "Pong",
    4: "LoopProbe",
    5: "LoopReply",
    6: "Close",
    7: "AuthHandshake",
    8: "RouteAdv",
    9: "MTUProbe",
    10: "MTUProbeAck",
    11: "Fragment",
    12: "Hello",
    13: "HelloAck",
}
# Types 7 and 8 are reserved and treated as unknown until defined.
RESERVED_UNKNOWN_TYPES = {7, 8}


def load_hex(vector: dict) -> bytes:
    if "hex" in vector:
        hexstr = "".join(vector["hex"].split())
    elif "file" in vector:
        hexstr = "".join((WIRE / vector["file"]).read_text(encoding="utf-8").split())
    else:
        raise ValueError(f"{vector['name']}: need hex or file")
    if "file" in vector:
        file_hex = "".join((WIRE / vector["file"]).read_text(encoding="utf-8").split())
        if "hex" in vector and vector["hex"].lower() != file_hex.lower():
            raise ValueError(f"{vector['name']}: hex field does not match file {vector['file']}")
        hexstr = file_hex if "hex" not in vector else hexstr
    if len(hexstr) % 2:
        raise ValueError(f"{vector['name']}: odd hex length")
    return bytes.fromhex(hexstr)


def u(data: bytes, off: int, size: int) -> int:
    return int.from_bytes(data[off : off + size], "big")


def check_fields(name: str, prefix: str, expected: dict, got: dict) -> list[str]:
    errors: list[str] = []
    for key, value in got.items():
        if key in expected and expected[key] != value:
            errors.append(
                f"{name}: {prefix}{key} expected {expected[key]!r} got {value!r}"
            )
    return errors


def check_decode(name: str, data: bytes, decode: dict) -> list[str]:
    errors: list[str] = []
    if len(data) < 32:
        return [f"{name}: decode expected but frame is shorter than 32 bytes"]
    fields = {
        "version": data[0],
        "type": data[1],
        "flags": u(data, 2, 2),
        "path_id": u(data, 4, 2),
        "header_length": u(data, 6, 2),
        "packet_id": u(data, 8, 8),
        "timestamp_us": u(data, 16, 8),
        "session": u(data, 24, 4),
        "payload_length": u(data, 28, 2),
        "auth_ext": u(data, 30, 2),
    }
    errors.extend(check_fields(name, "", decode, fields))
    hdr_len = fields["header_length"]
    payload_len = fields["payload_length"]
    if hdr_len < 32:
        errors.append(f"{name}: header_length {hdr_len} < 32")
    if len(data) != hdr_len + payload_len:
        errors.append(
            f"{name}: frame length {len(data)} != header_length {hdr_len} + payload_length {payload_len}"
        )
    type_name = TYPE_NAMES.get(fields["type"])
    if "type_name" in decode and decode["type_name"] != type_name:
        errors.append(f"{name}: type_name mismatch")

    payload = data[hdr_len:]
    if fields["type"] == 12 and "hello" in decode:
        hello = decode["hello"]
        if len(payload) < 48:
            errors.append(f"{name}: Hello payload shorter than 48 bytes")
            return errors
        i_len = payload[3]
        s_len = payload[4]
        if len(payload) != 48 + i_len + s_len:
            errors.append(
                f"{name}: Hello payload length {len(payload)} != 48+I+S ({48 + i_len + s_len})"
            )
            return errors
        got = {
            "wire_version": payload[0],
            "min_wire_version": payload[1],
            "flags": payload[2],
            "implementation_id_length": i_len,
            "software_version_length": s_len,
            "reserved": payload[5],
            "protocol_major": u(payload, 6, 2),
            "protocol_minor": u(payload, 8, 2),
            "protocol_patch": u(payload, 10, 2),
            "site_id": u(payload, 12, 4),
            "features": u(payload, 16, 8),
            "node_id_hex": payload[24:40].hex(),
            "nonce": u(payload, 40, 8),
            "implementation_id": payload[48 : 48 + i_len].decode("utf-8"),
            "software_version": payload[48 + i_len : 48 + i_len + s_len].decode("utf-8"),
        }
        errors.extend(check_fields(name, "hello.", hello, got))
    if fields["type"] == 13 and "helloack" in decode:
        ack = decode["helloack"]
        if len(payload) < 64:
            errors.append(f"{name}: HelloAck payload shorter than 64 bytes")
            return errors
        i_len = payload[3]
        s_len = payload[4]
        r_len = payload[5]
        if len(payload) != 64 + i_len + s_len + r_len:
            errors.append(
                f"{name}: HelloAck payload length {len(payload)} != 64+I+S+R "
                f"({64 + i_len + s_len + r_len})"
            )
            return errors
        flags = payload[2]
        got = {
            "wire_version": payload[0],
            "min_wire_version": payload[1],
            "flags": flags,
            "verdict_present": bool(flags & 0x02),
            "reject": bool(flags & 0x01),
            "defer": bool(flags & 0x04),
            "implementation_id_length": i_len,
            "software_version_length": s_len,
            "reason_length": r_len,
            "protocol_major": u(payload, 6, 2),
            "protocol_minor": u(payload, 8, 2),
            "protocol_patch": u(payload, 10, 2),
            "agreed_major": u(payload, 12, 2),
            "agreed_minor": u(payload, 14, 2),
            "agreed_patch": u(payload, 16, 2),
            "reject_code": u(payload, 18, 2),
            "site_id": u(payload, 20, 4),
            "features": u(payload, 24, 8),
            "agreed_features": u(payload, 32, 8),
            "node_id_hex": payload[40:56].hex(),
            "nonce": u(payload, 56, 8),
            "implementation_id": payload[64 : 64 + i_len].decode("utf-8"),
            "software_version": payload[64 + i_len : 64 + i_len + s_len].decode("utf-8"),
            "reason": payload[64 + i_len + s_len :].decode("utf-8"),
        }
        errors.extend(check_fields(name, "helloack.", ack, got))
    if fields["type"] in (2, 3) and "ping" in decode:
        ping = decode["ping"]
        if len(payload) != 8:
            errors.append(f"{name}: Ping/Pong payload length {len(payload)} != 8")
        else:
            if ping.get("sequence") != u(payload, 0, 4):
                errors.append(f"{name}: ping.sequence mismatch")
            if ping.get("reserved") != u(payload, 4, 4):
                errors.append(f"{name}: ping.reserved mismatch")
    return errors


def check_reject(name: str, data: bytes, reject: dict) -> list[str]:
    errors: list[str] = []
    code = reject.get("error_code")
    if name == "truncated-frame":
        if len(data) >= 32:
            errors.append(f"{name}: expected a truncated header")
        if code != "OVPN-W3001":
            errors.append(f"{name}: expected OVPN-W3001")
    elif name == "unknown-frame-type" or code == "OVPN-W3002":
        if len(data) < 32:
            errors.append(f"{name}: unknown-type vector is truncated")
        elif data[1] in TYPE_NAMES and data[1] not in RESERVED_UNKNOWN_TYPES:
            errors.append(f"{name}: type {data[1]} is assigned")
        if code != "OVPN-W3002":
            errors.append(f"{name}: expected OVPN-W3002")
    elif name == "auth-ext-nonzero" or code == "OVPN-W3005":
        if len(data) < 32:
            errors.append(f"{name}: auth/ext vector is truncated")
        elif u(data, 30, 2) == 0:
            errors.append(f"{name}: expected a nonzero Auth / ext value")
        if code != "OVPN-W3005":
            errors.append(f"{name}: expected OVPN-W3005")
    elif code not in {
        "OVPN-E7001",
        "OVPN-E7002",
        "OVPN-E7003",
        "OVPN-E7004",
        "OVPN-E7005",
        "OVPN-E7006",
        "OVPN-E7007",
        "OVPN-E7008",
        "OVPN-W3001",
        "OVPN-W3002",
        "OVPN-W3003",
        "OVPN-E3004",
        "OVPN-W3005",
    }:
        errors.append(f"{name}: unknown error_code {code!r}")
    return errors


def parse_semver(value: object) -> tuple[int, int, int, tuple[str, ...]] | None:
    if not isinstance(value, str):
        return None
    match = SEMVER_RE.fullmatch(value)
    if match is None:
        return None
    major, minor, patch, prerelease = match.group(1, 2, 3, 4)
    ids = tuple(prerelease.split(".")) if prerelease else ()
    return int(major), int(minor), int(patch), ids


def has_bare_prerelease(parsed: tuple[int, int, int, tuple[str, ...]]) -> bool:
    ids = parsed[3]
    return bool(ids) and not any(ident.isdigit() for ident in ids)


def semver_precedence(
    parsed: tuple[int, int, int, tuple[str, ...]],
) -> tuple:
    major, minor, patch, ids = parsed
    if not ids:
        return (major, minor, patch, 1, ())
    converted = tuple(
        (0, int(ident), "") if ident.isdigit() else (1, 0, ident) for ident in ids
    )
    return (major, minor, patch, 0, converted)


def existing_tags() -> set[str]:
    result = subprocess.run(
        ["git", "tag", "-l"],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or "git tag -l failed")
    return {line.strip() for line in result.stdout.splitlines() if line.strip()}


def check_protocol_label(
    name: str,
    label: object,
    manifest_protocol: str,
    manifest_parsed: tuple[int, int, int, tuple[str, ...]],
    tags: set[str],
) -> list[str]:
    errors: list[str] = []
    parsed = parse_semver(label)
    if parsed is None:
        errors.append(f"{name}: protocol {label!r} is not valid SemVer")
        return errors
    if has_bare_prerelease(parsed):
        errors.append(
            f"{name}: protocol {label!r} uses a bare pre-release without a numeric part"
        )
    if semver_precedence(parsed) > semver_precedence(manifest_parsed):
        errors.append(
            f"{name}: protocol {label!r} is greater than manifest protocol "
            f"{manifest_protocol!r}"
        )
    if label != manifest_protocol and label not in tags:
        errors.append(
            f"{name}: protocol {label!r} is neither an existing tag nor the "
            f"manifest protocol {manifest_protocol!r}"
        )
    return errors


def check_planned_for(
    name: str,
    planned_for: object,
    introduced_in: object,
) -> list[str]:
    errors: list[str] = []
    parsed = parse_semver(planned_for)
    if parsed is None:
        errors.append(f"{name}: planned_for {planned_for!r} is not valid SemVer")
        return errors
    if parsed[3]:
        errors.append(
            f"{name}: planned_for {planned_for!r} must be a plain SemVer release "
            "with no pre-release"
        )
    introduced = parse_semver(introduced_in)
    if introduced is None:
        errors.append(
            f"{name}: introduced_in {introduced_in!r} is not valid SemVer"
        )
        return errors
    if parsed[:3] < introduced[:3]:
        errors.append(
            f"{name}: planned_for {planned_for!r} is less than the "
            f"major.minor.patch of introduced_in {introduced_in!r}"
        )
    return errors


def check_planned_for_negative_cases() -> list[str]:
    errors: list[str] = []
    cases = (
        ("not-a-version", "v1.0.0-draft.1", "not valid SemVer"),
        ("v1.1.0-draft.1", "v1.0.0-draft.1", "no pre-release"),
        ("v1.1.0-draft", "v1.0.0-draft.1", "no pre-release"),
        ("v0.9.0", "v1.0.0-draft.1", "less than the major.minor.patch"),
    )
    for planned_for, introduced_in, needle in cases:
        found = check_planned_for("negative", planned_for, introduced_in)
        if not found:
            errors.append(
                f"planned_for negative check {planned_for!r} unexpectedly passed"
            )
        elif not any(needle in err for err in found):
            errors.append(
                f"planned_for negative check {planned_for!r} failed without "
                f"{needle!r}: {found}"
            )
    future = check_planned_for("negative", "v1.1.0", "v1.0.0-draft.1")
    if future:
        errors.append(
            "planned_for v1.1.0 must be allowed above the current protocol: "
            + "; ".join(future)
        )
    same_core = check_planned_for("negative", "v1.0.0", "v1.0.0-draft.1")
    if same_core:
        errors.append(
            "planned_for v1.0.0 must be allowed for a v1.0.0-draft.1 row: "
            + "; ".join(same_core)
        )
    return errors


def check_registry_labels(
    manifest_protocol: str,
    manifest_parsed: tuple[int, int, int, tuple[str, ...]],
    tags: set[str],
) -> list[str]:
    errors: list[str] = []
    files = sorted(REGISTRY_DIR.glob("*.json"))
    if not files:
        return ["no registry JSON files found"]
    for path in files:
        rel = str(path.relative_to(ROOT))
        try:
            doc = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            errors.append(f"{rel}: invalid JSON: {exc}")
            continue
        if not isinstance(doc, dict):
            errors.append(f"{rel}: registry root must be an object")
            continue
        if "protocol" in doc:
            errors.extend(
                check_protocol_label(
                    f"{rel} protocol",
                    doc.get("protocol"),
                    manifest_protocol,
                    manifest_parsed,
                    tags,
                )
            )
        current = doc.get("current")
        if isinstance(current, dict) and "recorded_in" in current:
            errors.extend(
                check_protocol_label(
                    f"{rel} current.recorded_in",
                    current.get("recorded_in"),
                    manifest_protocol,
                    manifest_parsed,
                    tags,
                )
            )
        entries = doc.get("entries")
        if not isinstance(entries, list):
            continue
        for i, entry in enumerate(entries):
            if not isinstance(entry, dict):
                errors.append(f"{rel}: entries[{i}] is not an object")
                continue
            ident = entry.get("code", entry.get("name", i))
            if path.name == "feature-bits.json":
                if "planned_for" not in entry:
                    errors.append(f"{rel} {ident}: missing planned_for")
                else:
                    errors.extend(
                        check_planned_for(
                            f"{rel} {ident}",
                            entry.get("planned_for"),
                            entry.get("introduced_in"),
                        )
                    )
            for field in REGISTRY_LABEL_FIELDS:
                if field not in entry:
                    continue
                value = entry.get(field)
                if field == "deprecated_in" and value in ("", None):
                    continue
                errors.extend(
                    check_protocol_label(
                        f"{rel} {ident} {field}",
                        value,
                        manifest_protocol,
                        manifest_parsed,
                        tags,
                    )
                )
    return errors


def main() -> int:
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    errors: list[str] = []
    names: set[str] = set()
    manifest_protocol = manifest.get("protocol")
    manifest_parsed = parse_semver(manifest_protocol)
    if manifest_parsed is None:
        errors.append(f"manifest protocol {manifest_protocol!r} is not valid SemVer")
    elif has_bare_prerelease(manifest_parsed):
        errors.append(
            f"manifest protocol {manifest_protocol!r} uses a bare pre-release "
            "without a numeric part"
        )
    try:
        tags = existing_tags()
    except RuntimeError as exc:
        errors.append(str(exc))
        tags = set()
    required = {
        "hello-valid",
        "helloack-accept",
        "helloack-reject",
        "ping-valid",
        "header-reserved-flag-bit",
        "truncated-frame",
        "unknown-frame-type",
    }
    for vector in manifest["vectors"]:
        name = vector["name"]
        if name in names:
            errors.append(f"duplicate vector name {name}")
        names.add(name)
        if manifest_parsed is not None and isinstance(manifest_protocol, str):
            errors.extend(
                check_protocol_label(
                    name,
                    vector.get("protocol"),
                    manifest_protocol,
                    manifest_parsed,
                    tags,
                )
            )
        if "hex" not in vector and "file" not in vector:
            errors.append(f"{name}: need hex or file")
            continue
        expect = vector.get("expect", {})
        has_decode = "decode" in expect
        has_reject = "reject" in expect
        if has_decode == has_reject:
            errors.append(f"{name}: expect must have exactly one of decode or reject")
            continue
        try:
            data = load_hex(vector)
        except (ValueError, OSError, UnicodeDecodeError) as exc:
            errors.append(str(exc))
            continue
        if has_decode:
            errors.extend(check_decode(name, data, expect["decode"]))
        else:
            errors.extend(check_reject(name, data, expect["reject"]))

    missing = required - names
    if missing:
        errors.append(f"missing required vectors: {sorted(missing)}")

    if manifest_parsed is not None and isinstance(manifest_protocol, str):
        errors.extend(check_registry_labels(manifest_protocol, manifest_parsed, tags))
    errors.extend(check_planned_for_negative_cases())

    if errors:
        print("vector and release-label check failed:", file=sys.stderr)
        for err in errors:
            print(f"  {err}", file=sys.stderr)
        return 1
    print(
        f"vector and release-label check passed "
        f"({len(manifest['vectors'])} vectors)"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
