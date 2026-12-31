# SPDX-License-Identifier: GPL-2.0-only
"""Write harness daemon configs."""

from __future__ import annotations

import json
from pathlib import Path


def listen_addr(family: str, host_v4: str, host_v6: str, port: int = 4500) -> str:
    if family == "ipv6":
        return f"[{host_v6}]:{port}"
    return f"{host_v4}:{port}"


def daemon_config(
    *,
    site_id: int,
    peer_id: int,
    peer_name: str,
    role: str,
    family: str,
    local_v4: str,
    local_v6: str,
    remote_v4: str,
    remote_v6: str,
    state_dir: str,
    endpoint: str,
    api_listen: str | None = None,
    underlay: str = "udp",
    fallback: str = "",
) -> dict:
    path: dict = {
        "name": "wan",
        "role": role,
        "underlay": underlay,
    }
    if fallback:
        path["fallback"] = fallback
    if role == "server":
        path["listen"] = listen_addr(family, local_v4, local_v6)
    else:
        path["remote"] = listen_addr(family, remote_v4, remote_v6)
    endpoint_doc: dict = {"name": endpoint, "type": endpoint}
    if endpoint == "generator":
        endpoint_doc.update(
            {
                "name": "gen0",
                "type": "generator",
                "family": "ipv4" if family == "ipv4" else "ipv6" if family == "ipv6" else "both",
                "packet_size": 128,
                "rate_pps": 50,
                "count": 0,
            }
        )
    elif endpoint == "loop":
        endpoint_doc = {"name": "loop0", "type": "loop"}
    elif endpoint == "sink":
        endpoint_doc = {"name": "sink0", "type": "sink"}
    doc: dict = {
        "site_id": site_id,
        "state_dir": state_dir,
        "sites": [
            {
                "name": peer_name,
                "id": peer_id,
                "paths": [path],
            }
        ],
        "endpoints": [endpoint_doc],
        "log": {"level": "ERR", "format": "text"},
    }
    if api_listen:
        doc["api"] = {"listeners": [{"address": api_listen}], "allow": []}
    return doc


def write_config(path: Path, doc: dict) -> None:
    path.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
