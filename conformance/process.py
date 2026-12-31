# SPDX-License-Identifier: GPL-2.0-only
"""Start and stop harness processes inside a namespace."""

from __future__ import annotations

import os
import signal
import subprocess
import time
from pathlib import Path


def start_in_netns(
    ns: str, cmd: list[str], log_path: Path, pid_path: Path
) -> subprocess.Popen[str]:
    log_path.parent.mkdir(parents=True, exist_ok=True)
    pid_path.parent.mkdir(parents=True, exist_ok=True)
    log = log_path.open("w", encoding="utf-8")
    quoted = " ".join(_shell_quote(part) for part in cmd)
    script = f"echo $$ > {_shell_quote(str(pid_path))}; exec {quoted}"
    return subprocess.Popen(
        ["ip", "netns", "exec", ns, "sh", "-c", script],
        stdout=log,
        stderr=subprocess.STDOUT,
        text=True,
    )


def _shell_quote(value: str) -> str:
    return "'" + value.replace("'", "'\"'\"'") + "'"


def read_pid(pid_path: Path, timeout: float = 5.0) -> int:
    deadline = time.time() + timeout
    while time.time() < deadline:
        if pid_path.exists():
            text = pid_path.read_text(encoding="utf-8").strip()
            if text.isdigit():
                return int(text)
        time.sleep(0.05)
    raise TimeoutError(f"pid file {pid_path} was not written")


def stop_process(proc: subprocess.Popen[str] | None) -> None:
    if proc is None or proc.poll() is not None:
        return
    proc.send_signal(signal.SIGTERM)
    try:
        proc.wait(timeout=8)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait(timeout=5)


def snapshot_now(pid: int, path: Path, timeout: float = 5.0) -> None:
    before_mtime = path.stat().st_mtime if path.exists() else 0.0
    before_text = path.read_text(encoding="utf-8") if path.exists() else None
    os.kill(pid, signal.SIGUSR1)
    deadline = time.time() + timeout
    while time.time() < deadline:
        if path.exists():
            text = path.read_text(encoding="utf-8")
            if path.stat().st_mtime > before_mtime or text != before_text:
                return
        time.sleep(0.1)
    raise TimeoutError(f"snapshot {path} was not rewritten after SIGUSR1")
