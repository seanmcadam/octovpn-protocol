# SPDX-License-Identifier: GPL-2.0-only
"""nftables and tc/netem command builders for real NICs."""

from __future__ import annotations

from conformance.netns import udp_drop_ruleset

TABLE = "ovpn_xh"
PRIO_HANDLE = "1:"
NETEM_HANDLE = "30:"


def drop_udp_commands(*, sudo: bool) -> list[list[str]]:
    prefix = ["sudo", "-n"] if sudo else []
    return [prefix + ["nft", "-f", "-"]]


def allow_udp_commands(*, sudo: bool) -> list[list[str]]:
    prefix = ["sudo", "-n"] if sudo else []
    return [prefix + ["nft", "delete", "table", "inet", TABLE]]


def udp_drop_ruleset_cross_host() -> str:
    """Same match as the netns helper, with a distinct table name."""
    return udp_drop_ruleset().replace("table inet ovpn {", f"table inet {TABLE} {{")


def netem_commands(
    nic: str,
    loss_percent: float,
    ports: list[int],
    *,
    sudo: bool,
    family: str,
) -> list[list[str]]:
    """Apply netem loss to underlay ports on a real NIC.

    A prio qdisc keeps SSH and other TCP control traffic out of the
    impaired band. Loss is still injected with tc netem on the real NIC.
    """
    prefix = ["sudo", "-n"] if sudo else []
    cmds = [
        prefix + ["tc", "qdisc", "replace", "dev", nic, "root", "handle", PRIO_HANDLE, "prio"],
        prefix
        + [
            "tc",
            "qdisc",
            "replace",
            "dev",
            nic,
            "parent",
            "1:3",
            "handle",
            NETEM_HANDLE,
            "netem",
            "loss",
            f"{loss_percent}%",
        ],
    ]
    proto = "ip" if family == "ipv4" else "ipv6"
    match = "ip" if family == "ipv4" else "ip6"
    for port in ports:
        for field in ("dport", "sport"):
            cmds.append(
                prefix
                + [
                    "tc",
                    "filter",
                    "add",
                    "dev",
                    nic,
                    "protocol",
                    proto,
                    "parent",
                    "1:0",
                    "prio",
                    "3",
                    "u32",
                    "match",
                    match,
                    field,
                    str(port),
                    "0xffff",
                    "flowid",
                    "1:3",
                ]
            )
    return cmds


def clear_netem_commands(nic: str, *, sudo: bool) -> list[list[str]]:
    prefix = ["sudo", "-n"] if sudo else []
    return [prefix + ["tc", "qdisc", "del", "dev", nic, "root"]]


def restore_commands(nic: str, *, sudo: bool) -> list[list[str]]:
    return allow_udp_commands(sudo=sudo) + clear_netem_commands(nic, sudo=sudo)
