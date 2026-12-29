#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Validate testdata/inner generator and loop-bounce vectors."""

from __future__ import annotations

import ipaddress
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INNER = ROOT / "testdata" / "inner"
MANIFEST = INNER / "manifest.json"


def load_hex_bytes(hexstr: str, name: str) -> bytes:
    cleaned = "".join(hexstr.split())
    if len(cleaned) % 2:
        raise ValueError(f"{name}: odd hex length")
    return bytes.fromhex(cleaned)


def load_input(vector: dict) -> bytes:
    name = vector["name"]
    if "hex" in vector:
        data = load_hex_bytes(vector["hex"], name)
    elif "file" in vector:
        data = load_hex_bytes((INNER / vector["file"]).read_text(encoding="utf-8"), name)
    else:
        raise ValueError(f"{name}: need hex or file")
    if "file" in vector:
        file_data = load_hex_bytes(
            (INNER / vector["file"]).read_text(encoding="utf-8"), name
        )
        if data != file_data:
            raise ValueError(f"{name}: hex field does not match file {vector['file']}")
    return data


def load_bounce(name: str, bounce: dict) -> bytes:
    if "hex" in bounce:
        data = load_hex_bytes(bounce["hex"], name)
    elif "file" in bounce:
        data = load_hex_bytes((INNER / bounce["file"]).read_text(encoding="utf-8"), name)
    else:
        raise ValueError(f"{name}: bounce needs hex or file")
    if "file" in bounce:
        file_data = load_hex_bytes(
            (INNER / bounce["file"]).read_text(encoding="utf-8"), name
        )
        if data != file_data:
            raise ValueError(
                f"{name}: bounce hex does not match file {bounce['file']}"
            )
    return data


def ipv4_checksum(header: bytes) -> int:
    if len(header) % 2:
        header += b"\x00"
    total = 0
    for i in range(0, len(header), 2):
        total += (header[i] << 8) | header[i + 1]
    while total >> 16:
        total = (total & 0xFFFF) + (total >> 16)
    return (~total) & 0xFFFF


def bounce(packet: bytes) -> bytes:
    if not packet:
        raise ValueError("empty packet")
    version = packet[0] >> 4
    out = bytearray(packet)
    if version == 4:
        if len(packet) < 20:
            raise ValueError("truncated IPv4 packet")
        ihl = (packet[0] & 0x0F) * 4
        if ihl < 20 or len(packet) < ihl:
            raise ValueError("invalid IPv4 header length")
        out[12:16], out[16:20] = packet[16:20], packet[12:16]
        out[10:12] = b"\x00\x00"
        csum = ipv4_checksum(bytes(out[:ihl]))
        out[10] = csum >> 8
        out[11] = csum & 0xFF
        return bytes(out)
    if version == 6:
        if len(packet) < 40:
            raise ValueError("truncated IPv6 packet")
        out[8:24], out[24:40] = packet[24:40], packet[8:24]
        return bytes(out)
    raise ValueError(f"unsupported IP version {version}")


def decode_generator(packet: bytes) -> dict:
    version = packet[0] >> 4
    if version == 4:
        if len(packet) < 20:
            raise ValueError("truncated IPv4 packet")
        header_length = (packet[0] & 0x0F) * 4
        got = {
            "family": "ipv4",
            "packet_size": len(packet),
            "version": 4,
            "header_length": header_length,
            "protocol": packet[9],
            "ttl": packet[8],
            "source": str(ipaddress.IPv4Address(packet[12:16])),
            "destination": str(ipaddress.IPv4Address(packet[16:20])),
            "checksum": int.from_bytes(packet[10:12], "big"),
        }
    elif version == 6:
        if len(packet) < 40:
            raise ValueError("truncated IPv6 packet")
        header_length = 40
        got = {
            "family": "ipv6",
            "packet_size": len(packet),
            "version": 6,
            "header_length": header_length,
            "protocol": packet[6],
            "ttl": packet[7],
            "source": str(ipaddress.IPv6Address(packet[8:24])),
            "destination": str(ipaddress.IPv6Address(packet[24:40])),
        }
    else:
        raise ValueError(f"unsupported IP version {version}")
    payload = packet[header_length:]
    if len(payload) < 20:
        raise ValueError("generator payload shorter than 20 bytes")
    got.update(
        {
            "magic": payload[0:4].decode("ascii"),
            "sequence": int.from_bytes(payload[4:12], "big"),
            "timestamp_us": int.from_bytes(payload[12:20], "big"),
            "padding_zero": payload[20:] == b"\x00" * (len(payload) - 20),
        }
    )
    return got


def check_fields(name: str, expected: dict, got: dict) -> list[str]:
    errors: list[str] = []
    for key, value in got.items():
        if key in expected and expected[key] != value:
            errors.append(
                f"{name}: {key} expected {expected[key]!r} got {value!r}"
            )
    return errors


def main() -> int:
    sys.path.insert(0, str(ROOT / "tools"))
    from check_vectors import (  # type: ignore
        check_protocol_label,
        existing_tags,
        has_bare_prerelease,
        parse_semver,
    )

    errors: list[str] = []
    if not MANIFEST.is_file():
        print("testdata/inner/manifest.json is missing", file=sys.stderr)
        return 1
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    manifest_protocol = manifest.get("protocol")
    manifest_parsed = parse_semver(manifest_protocol)
    if manifest_parsed is None:
        errors.append(f"inner manifest protocol {manifest_protocol!r} is not valid SemVer")
    elif has_bare_prerelease(manifest_parsed):
        errors.append(
            f"inner manifest protocol {manifest_protocol!r} uses a bare pre-release"
        )
    try:
        tags = existing_tags()
    except RuntimeError as exc:
        errors.append(str(exc))
        tags = set()

    names: set[str] = set()
    required = {
        "generator-ipv4",
        "generator-ipv6",
        "loop-bounce-ipv4",
        "loop-bounce-ipv6",
    }
    for vector in manifest.get("vectors", []):
        name = vector.get("name", "<unnamed>")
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
        expect = vector.get("expect", {})
        has_decode = "decode" in expect
        has_bounce = "bounce" in expect
        if has_decode == has_bounce:
            errors.append(f"{name}: expect must have exactly one of decode or bounce")
            continue
        try:
            packet = load_input(vector)
        except (ValueError, OSError, UnicodeDecodeError) as exc:
            errors.append(str(exc))
            continue
        if has_decode:
            try:
                got = decode_generator(packet)
            except ValueError as exc:
                errors.append(f"{name}: {exc}")
                continue
            errors.extend(check_fields(name, expect["decode"], got))
            if got.get("magic") != "OVG1":
                errors.append(f"{name}: generator magic is not OVG1")
        else:
            try:
                expected_out = load_bounce(name, expect["bounce"])
                actual_out = bounce(packet)
            except (ValueError, OSError, UnicodeDecodeError) as exc:
                errors.append(f"{name}: {exc}")
                continue
            if actual_out != expected_out:
                errors.append(f"{name}: loop bounce output does not match expected packet")
            if packet[0] >> 4 == 4 and actual_out[20:] != packet[20:]:
                errors.append(f"{name}: IPv4 loop bounce changed payload bytes")
            if packet[0] >> 4 == 6 and actual_out[40:] != packet[40:]:
                errors.append(f"{name}: IPv6 loop bounce changed payload bytes")

    missing = required - names
    if missing:
        errors.append(f"missing required inner vectors: {sorted(missing)}")

    if errors:
        print("inner vector check failed:", file=sys.stderr)
        for err in errors:
            print(f"  {err}", file=sys.stderr)
        return 1
    print(f"inner vector check passed ({len(manifest['vectors'])} vectors)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
