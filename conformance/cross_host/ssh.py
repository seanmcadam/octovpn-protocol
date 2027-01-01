# SPDX-License-Identifier: GPL-2.0-only
"""SSH transport used by the cross-host runner."""

from __future__ import annotations

import subprocess
from dataclasses import dataclass, field


@dataclass
class CommandResult:
    argv: list[str]
    returncode: int
    stdout: str
    stderr: str
    host: str = ""
    remote: str = ""


class TransportError(RuntimeError):
    pass


class Transport:
    def run(
        self,
        host: str,
        remote: str,
        *,
        stdin: str | None = None,
        timeout: float = 60.0,
        check: bool = True,
    ) -> CommandResult:
        raise NotImplementedError

    def copy_text(self, host: str, remote_path: str, text: str) -> CommandResult:
        return self.run(host, f"cat > {remote_path}", stdin=text)


class SshTransport(Transport):
    def __init__(self, targets: dict[str, str]):
        self.targets = targets

    def run(
        self,
        host: str,
        remote: str,
        *,
        stdin: str | None = None,
        timeout: float = 60.0,
        check: bool = True,
    ) -> CommandResult:
        target = self.targets[host]
        argv = [
            "ssh",
            "-o",
            "BatchMode=yes",
            "-o",
            "ConnectTimeout=10",
            target,
            remote,
        ]
        proc = subprocess.run(
            argv,
            input=stdin,
            text=True,
            capture_output=True,
            timeout=timeout,
        )
        result = CommandResult(
            argv=argv,
            returncode=proc.returncode,
            stdout=proc.stdout or "",
            stderr=proc.stderr or "",
            host=host,
            remote=remote,
        )
        if check and proc.returncode != 0:
            detail = (result.stderr or result.stdout).strip()
            raise TransportError(f"{host}: {remote}: {detail}")
        return result


@dataclass
class RecordingTransport(Transport):
    """In-memory transport for unit tests and dry-run command capture."""

    targets: dict[str, str] = field(default_factory=dict)
    commands: list[dict] = field(default_factory=list)
    handler: object | None = None
    dry_run: bool = False

    def run(
        self,
        host: str,
        remote: str,
        *,
        stdin: str | None = None,
        timeout: float = 60.0,
        check: bool = True,
    ) -> CommandResult:
        target = self.targets.get(host, host)
        argv = ["ssh", "-o", "BatchMode=yes", target, remote]
        self.commands.append(
            {"host": host, "remote": remote, "stdin": stdin, "argv": argv}
        )
        if self.handler is None and self.dry_run:
            from conformance.cross_host.fake import FakeCluster

            if not hasattr(self, "_cluster"):
                self._cluster = FakeCluster()
            reply = self._cluster.reply(host, remote, stdin)
            return CommandResult(
                argv=argv,
                returncode=0,
                stdout=reply.get("stdout", ""),
                stderr="",
                host=host,
                remote=remote,
            )
        if self.dry_run and self.handler is not None:
            reply = self.handler(host, remote, stdin)
            return CommandResult(
                argv=argv,
                returncode=int(reply.get("returncode", 0)),
                stdout=reply.get("stdout", ""),
                stderr=reply.get("stderr", ""),
                host=host,
                remote=remote,
            )
        if self.handler is None:
            stdout = ""
            returncode = 0
            stderr = ""
        else:
            reply = self.handler(host, remote, stdin)
            stdout = reply.get("stdout", "")
            returncode = int(reply.get("returncode", 0))
            stderr = reply.get("stderr", "")
        result = CommandResult(
            argv=argv,
            returncode=returncode,
            stdout=stdout,
            stderr=stderr,
            host=host,
            remote=remote,
        )
        if check and returncode != 0:
            raise TransportError(f"{host}: {remote}: {(stderr or stdout).strip()}")
        return result
