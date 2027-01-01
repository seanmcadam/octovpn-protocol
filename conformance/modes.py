# SPDX-License-Identifier: GPL-2.0-only
"""Harness run modes and the go-only compatibility alias."""

from __future__ import annotations

from pathlib import Path

IMPLEMENTATIONS = ("octovpn", "octorsvpn")
MODES = ("go-only", "self", "interop")
SELF_MODES = frozenset({"go-only", "self"})
SOURCE_FLAG = {"octovpn": "--go-src", "octorsvpn": "--rust-src"}


def is_self_mode(mode: str) -> bool:
    return mode in SELF_MODES


def resolve_run(
    *,
    mode: str,
    implementation: str | None,
    go_src: Path | None,
    rust_src: Path | None,
) -> tuple[str | None, str | None]:
    """Return (implementation, error). Interop has no single implementation."""
    if mode not in MODES:
        return None, f"unknown mode {mode!r}"
    if implementation is not None and implementation not in IMPLEMENTATIONS:
        return None, f"unknown implementation {implementation!r}"

    if mode == "go-only":
        if implementation not in (None, "octovpn"):
            return None, "go-only is an alias of self with implementation=octovpn"
        if go_src is None:
            return None, "go-only mode requires --go-src"
        return "octovpn", None

    if mode == "self":
        chosen = implementation
        if chosen is None:
            if go_src is not None and rust_src is None:
                chosen = "octovpn"
            elif rust_src is not None and go_src is None:
                chosen = "octorsvpn"
            else:
                return None, "self mode requires --implementation octovpn or octorsvpn"
        source = go_src if chosen == "octovpn" else rust_src
        other = rust_src if chosen == "octovpn" else go_src
        if source is None:
            return None, f"self mode with implementation={chosen} requires {SOURCE_FLAG[chosen]}"
        if other is not None:
            other_name = "octorsvpn" if chosen == "octovpn" else "octovpn"
            return None, f"self mode with implementation={chosen} does not take {SOURCE_FLAG[other_name]}"
        return chosen, None

    if go_src is None or rust_src is None:
        return None, "interop mode requires --go-src and --rust-src"
    return None, None
