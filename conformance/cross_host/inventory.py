# SPDX-License-Identifier: GPL-2.0-only
"""Load and validate the cross-host inventory."""

from __future__ import annotations

import json
from pathlib import Path

HOST_A = "desktop2"
HOST_B = "core1"
IMPLEMENTATIONS = ("octovpn", "octorsvpn")
PLACEHOLDER = "CHANGE_ME"
SECOND_KINDS = ("port", "nic", "vlan")
EXAMPLE = Path(__file__).resolve().parent / "inventory.example.json"


class InventoryError(ValueError):
    pass


def load_inventory(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise InventoryError(f"{path}: {exc}") from exc
    return validate_inventory(data)


def validate_inventory(data: object) -> dict:
    if not isinstance(data, dict):
        raise InventoryError("inventory root must be an object")
    hosts = data.get("hosts")
    if not isinstance(hosts, dict):
        raise InventoryError("inventory missing hosts")
    for name in (HOST_A, HOST_B):
        if name not in hosts:
            raise InventoryError(f"inventory missing host {name}")
        _validate_host(name, hosts[name])
    impls = {hosts[HOST_A]["implementation"], hosts[HOST_B]["implementation"]}
    if impls != set(IMPLEMENTATIONS):
        raise InventoryError("hosts must run octovpn on one machine and octorsvpn on the other")
    ports = data.get("ports") or {}
    if not isinstance(ports, dict):
        raise InventoryError("ports must be an object")
    udp = int(ports.get("udp", 4500))
    api = int(ports.get("api", 9100))
    if not (1 <= udp <= 65535 and 1 <= api <= 65535):
        raise InventoryError("ports.udp and ports.api must be 1-65535")
    if "workdir" in data and (not isinstance(data["workdir"], str) or not data["workdir"]):
        raise InventoryError("workdir must be a non-empty string")
    workdir = data.get("workdir") or "/tmp/octovpn-cross-host"
    return {
        **data,
        "ports": {"udp": udp, "api": api},
        "workdir": workdir,
        "sudo": bool(data.get("sudo", True)),
        "allow_link_mtu_change": bool(data.get("allow_link_mtu_change", False)),
    }


def _validate_host(name: str, host: object) -> None:
    if not isinstance(host, dict):
        raise InventoryError(f"{name}: host must be an object")
    for key in ("ssh", "implementation", "src", "ref", "ipv4", "ipv6", "nic"):
        value = host.get(key)
        if not isinstance(value, str) or not value:
            raise InventoryError(f"{name}: missing {key}")
    if host["implementation"] not in IMPLEMENTATIONS:
        raise InventoryError(f"{name}: unknown implementation {host['implementation']!r}")
    second = host.get("second_path")
    if second is None:
        return
    if not isinstance(second, dict):
        raise InventoryError(f"{name}: second_path must be an object")
    kind = second.get("kind", "port")
    if kind not in SECOND_KINDS:
        raise InventoryError(f"{name}: second_path.kind must be port, nic, or vlan")
    if kind == "port":
        port = int(second.get("udp_port", 4501))
        if not 1 <= port <= 65535:
            raise InventoryError(f"{name}: second_path.udp_port must be 1-65535")
    else:
        for key in ("nic", "ipv4", "ipv6"):
            value = second.get(key)
            if not isinstance(value, str) or not value:
                raise InventoryError(f"{name}: second_path missing {key}")


def placeholders(inventory: dict) -> list[str]:
    found: list[str] = []

    def walk(prefix: str, value: object) -> None:
        if isinstance(value, dict):
            for key, item in value.items():
                walk(f"{prefix}.{key}" if prefix else str(key), item)
            return
        if isinstance(value, list):
            for i, item in enumerate(value):
                walk(f"{prefix}[{i}]", item)
            return
        if prefix == "notes":
            return
        if isinstance(value, str) and PLACEHOLDER in value:
            found.append(prefix)

    walk("", inventory)
    return found


def require_ready(inventory: dict) -> None:
    missing = placeholders(inventory)
    if missing:
        raise InventoryError(
            "inventory still has CHANGE_ME placeholders: " + ", ".join(missing)
        )


def assign_roles(inventory: dict, *, swap: bool) -> dict:
    """Return server/client host records. Default: desktop2 server, core1 client."""
    server_name, client_name = (HOST_B, HOST_A) if swap else (HOST_A, HOST_B)
    hosts = inventory["hosts"]
    return {
        "swap": swap,
        "server_name": server_name,
        "client_name": client_name,
        "server": hosts[server_name],
        "client": hosts[client_name],
        "server_impl": hosts[server_name]["implementation"],
        "client_impl": hosts[client_name]["implementation"],
    }


def second_path_ready(host: dict) -> bool:
    second = host.get("second_path") or {"kind": "port", "udp_port": 4501}
    kind = second.get("kind", "port")
    if kind == "port":
        return True
    return all(
        isinstance(second.get(key), str) and PLACEHOLDER not in second.get(key, "")
        for key in ("nic", "ipv4", "ipv6")
    )
