#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Validate fauxtun and fauxtap conformance vectors under vectors/faux/."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FAUX = ROOT / "vectors" / "faux"
MANIFEST = FAUX / "manifest.json"


def load_jsonl(path: Path) -> list[dict]:
    rows: list[dict] = []
    text = path.read_text(encoding="utf-8")
    if text == "":
        return rows
    for i, line in enumerate(text.splitlines(), start=1):
        if not line.strip():
            raise ValueError(f"{path.name}:{i}: empty line")
        row = json.loads(line)
        if not isinstance(row, dict) or "t_us" not in row or "hex" not in row:
            raise ValueError(f"{path.name}:{i}: need t_us and hex")
        hex_text = row["hex"]
        if not isinstance(hex_text, str) or hex_text != hex_text.lower() or any(
            ch not in "0123456789abcdef" for ch in hex_text
        ):
            raise ValueError(f"{path.name}:{i}: hex must be lowercase hexadecimal")
        rows.append(row)
    return rows


def check_order(rows: list[dict], name: str) -> str | None:
    last = None
    for i, row in enumerate(rows):
        t_us = row["t_us"]
        if not isinstance(t_us, int) or t_us < 0:
            return f"{name}: t_us must be a non-negative integer"
        if last is not None and t_us < last:
            return f"{name}: t_us decreases at index {i}"
        last = t_us
    return None


def ipv4_checksum(header: bytes) -> int:
    if len(header) % 2:
        header += b"\x00"
    total = 0
    for i in range(0, len(header), 2):
        total += (header[i] << 8) | header[i + 1]
    while total >> 16:
        total = (total & 0xFFFF) + (total >> 16)
    return (~total) & 0xFFFF


def validate_fauxtun(frame: bytes, mtu: int) -> str | None:
    if not frame:
        return "empty"
    version = frame[0] >> 4
    if version == 4:
        if len(frame) < 20:
            return "short"
        ihl = (frame[0] & 0x0F) * 4
        if ihl < 20 or len(frame) < ihl:
            return "header"
        total = int.from_bytes(frame[2:4], "big")
        if total != len(frame):
            return "length"
        header = bytearray(frame[:ihl])
        got = int.from_bytes(header[10:12], "big")
        header[10:12] = b"\x00\x00"
        if ipv4_checksum(bytes(header)) != got:
            return "ipv4_checksum"
        if mtu < 576:
            return "mtu_floor"
        if len(frame) > mtu:
            return "oversize"
        return None
    if version == 6:
        if len(frame) < 40:
            return "short"
        payload = int.from_bytes(frame[4:6], "big")
        if payload + 40 != len(frame):
            return "length"
        if mtu < 1280:
            return "mtu_floor"
        if len(frame) > mtu:
            return "oversize"
        return None
    return "version"


def validate_fauxtap(frame: bytes, mtu: int) -> str | None:
    if len(frame) < 14:
        return "runt"
    ethertype = int.from_bytes(frame[12:14], "big")
    vlan = ethertype == 0x8100
    header = 18 if vlan else 14
    if vlan:
        if len(frame) < 18:
            return "runt"
        ethertype = int.from_bytes(frame[16:18], "big")
    if ethertype <= 1500:
        if ethertype != len(frame) - header:
            return "length"
    elif ethertype < 0x0600:
        return "ethertype"
    if len(frame) > mtu + header:
        return "oversize"
    return None


def replay(kind: str, rows: list[dict], mtu: int) -> tuple[list[dict], list[dict]]:
    captured: list[dict] = []
    invalid: list[dict] = []
    for i, row in enumerate(rows):
        frame = bytes.fromhex(row["hex"])
        reason = validate_fauxtun(frame, mtu) if kind == "fauxtun" else validate_fauxtap(frame, mtu)
        if reason is not None:
            invalid.append({"index": i, "reason": reason, "hex": row["hex"]})
            continue
        captured.append({"t_us": row["t_us"], "hex": row["hex"]})
    return captured, invalid


def match_capture(got: list[dict], expect: list[dict], mode: str, name: str) -> list[str]:
    errors: list[str] = []
    if mode == "ordered":
        if len(got) != len(expect):
            errors.append(f"{name}: capture count {len(got)} != expected {len(expect)}")
        for i, (g, e) in enumerate(zip(got, expect)):
            if g["hex"] != e["hex"] or g["t_us"] != e["t_us"]:
                errors.append(
                    f"{name}: frame {i} expected {e['hex']} got {g['hex']}"
                )
        return errors
    if mode == "set":
        got_hex = sorted(item["hex"] for item in got)
        exp_hex = sorted(item["hex"] for item in expect)
        if got_hex != exp_hex:
            errors.append(f"{name}: capture set mismatch")
        return errors
    return [f"{name}: unknown match {mode!r}"]


def locally_administered_unicast(mac: str) -> bool:
    parts = mac.split(":")
    if len(parts) != 6:
        return False
    first = int(parts[0], 16)
    return (first & 0x01) == 0 and (first & 0x02) == 0x02


def main() -> int:
    errors: list[str] = []
    if not MANIFEST.is_file():
        print("vectors/faux/manifest.json is missing", file=sys.stderr)
        return 1
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    names: set[str] = set()
    required = {
        "fauxtun-ipv4-roundtrip",
        "fauxtun-ipv6-roundtrip",
        "fauxtun-bad-ipv4-checksum",
        "fauxtun-oversize",
        "empty-script",
        "t-us-out-of-order",
        "fauxtap-arp-request",
        "fauxtap-arp-reply",
        "fauxtap-broadcast",
        "fauxtap-vlan",
        "fauxtap-runt",
        "fauxtap-random-mac",
        "two-site-loopback",
        "fauxtun-loopback-inject-offset",
        "fauxtun-equal-t-us",
    }
    for vector in manifest.get("vectors", []):
        name = vector["name"]
        names.add(name)
        if name == "fauxtap-random-mac":
            mac = vector.get("example_mac", "")
            if not locally_administered_unicast(mac):
                errors.append(f"{name}: example MAC is not locally administered unicast")
            if vector.get("multicast_forbidden") is not True:
                errors.append(f"{name}: multicast must be forbidden")
            continue
        inject_path = FAUX / vector["inject"]
        try:
            rows = load_jsonl(inject_path)
        except (ValueError, json.JSONDecodeError) as exc:
            errors.append(f"{name}: {exc}")
            continue
        order_error = check_order(rows, name)
        if vector.get("expect_config_error"):
            if order_error is None:
                errors.append(f"{name}: expected a t_us order error")
            continue
        if order_error:
            errors.append(order_error)
            continue
        kind = vector["kind"]
        mtu = int(vector.get("mtu", 1500))
        captured, invalid = replay(kind, rows, mtu)
        # Loopback replay: capture t_us is the inject offset of each accepted frame.
        invalid_indexes = {item["index"] for item in invalid}
        accepted_offsets = [row["t_us"] for i, row in enumerate(rows) if i not in invalid_indexes]
        if [item["t_us"] for item in captured] != accepted_offsets:
            errors.append(f"{name}: loopback capture t_us must equal the inject offset")
        if vector.get("expect_invalid") != invalid and "expect_invalid" in vector:
            errors.append(f"{name}: invalid frames {invalid!r} != {vector['expect_invalid']!r}")
        if "expect_capture" in vector:
            expect = load_jsonl(FAUX / vector["expect_capture"])
            errors.extend(match_capture(captured, expect, vector.get("match", "ordered"), name))
        if vector.get("loopback_capture"):
            # Two-site loopback: site B captures exactly the frames site A injected and accepted.
            expect = load_jsonl(FAUX / vector["loopback_capture"])
            errors.extend(match_capture(captured, expect, "ordered", name))
    missing = required - names
    if missing:
        errors.append(f"missing faux vectors: {sorted(missing)}")
    if errors:
        print("faux vector check failed:", file=sys.stderr)
        for err in errors:
            print(f"  {err}", file=sys.stderr)
        return 1
    print(f"faux vector check passed ({len(manifest['vectors'])} vectors)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
