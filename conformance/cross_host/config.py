# SPDX-License-Identifier: GPL-2.0-only
"""Pretty daemon configs for a cross-host run."""

from __future__ import annotations

import json
from pathlib import Path


def socket_addr(family: str, ipv4: str, ipv6: str, port: int) -> str:
    if family == "ipv6":
        return f"[{ipv6}]:{port}"
    return f"{ipv4}:{port}"


def path_object(
    *,
    name: str,
    role: str,
    family: str,
    local_v4: str,
    local_v6: str,
    remote_v4: str,
    remote_v6: str,
    port: int,
    underlay: str,
    fallback: str,
) -> dict:
    path: dict = {"name": name, "role": role, "underlay": underlay}
    if fallback:
        path["fallback"] = fallback
    if role == "server":
        path["listen"] = socket_addr(family, local_v4, local_v6, port)
    else:
        path["remote"] = socket_addr(family, remote_v4, remote_v6, port)
    return path


def daemon_config(
    *,
    site_id: int,
    peer_id: int,
    peer_name: str,
    role: str,
    family: str,
    local: dict,
    remote: dict,
    state_dir: str,
    endpoint: str,
    api_port: int,
    underlay: str = "udp",
    fallback: str = "",
    multipath: bool = False,
    second_local: dict | None = None,
    second_remote: dict | None = None,
    second_port: int = 4501,
) -> dict:
    paths = [
        path_object(
            name="wan",
            role=role,
            family=family,
            local_v4=local["ipv4"],
            local_v6=local["ipv6"],
            remote_v4=remote["ipv4"],
            remote_v6=remote["ipv6"],
            port=local.get("port", 4500) if role == "server" else remote.get("port", 4500),
            underlay=underlay,
            fallback=fallback,
        )
    ]
    if multipath:
        loc = second_local or local
        rem = second_remote or remote
        paths.append(
            path_object(
                name="wan2",
                role=role,
                family=family,
                local_v4=loc["ipv4"],
                local_v6=loc["ipv6"],
                remote_v4=rem["ipv4"],
                remote_v6=rem["ipv6"],
                port=second_port,
                underlay=underlay,
                fallback=fallback,
            )
        )
    if endpoint == "generator":
        endpoint_doc = {
            "name": "gen0",
            "type": "generator",
            "family": family,
            "packet_size": 128,
            "rate_pps": 50,
            "count": 0,
        }
    else:
        endpoint_doc = {"name": "loop0", "type": "loop"}
    site: dict = {"name": peer_name, "id": peer_id, "paths": paths}
    if multipath:
        site["scheduler"] = {"redundancy": "n+1", "adaptive": True}
    listen = f"127.0.0.1:{api_port}" if family == "ipv4" else f"[::1]:{api_port}"
    return {
        "site_id": site_id,
        "state_dir": state_dir,
        "sites": [site],
        "endpoints": [endpoint_doc],
        "log": {"level": "ERR", "format": "text"},
        "api": {"listeners": [{"address": listen}], "allow": []},
    }


def dumps(doc: dict) -> str:
    return json.dumps(doc, indent=2) + "\n"


def write_config(path: Path, doc: dict) -> None:
    path.write_text(dumps(doc), encoding="utf-8")
