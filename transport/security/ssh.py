"""OpenSSH loopback forwarding for pre-paired devices with verified host keys."""
from contextlib import contextmanager
from dataclasses import dataclass, field
from ipaddress import IPv4Address, IPv4Network
from pathlib import Path
import re
import socket
import subprocess
from threading import Event, Thread
from time import monotonic

from core import Registry, canonical_id

RPC_PORT = 50052
PROBE_PORT = 50053
API_PORT = 50054
_SERVICES = frozenset({RPC_PORT, PROBE_PORT, API_PORT})
# RFC 1918 network prefixes, never endpoints.
_PRIVATE = (
    IPv4Network((bytes([10, 0, 0, 0]), 8)),
    IPv4Network((bytes([172, 16, 0, 0]), 12)),
    IPv4Network((bytes([192, 168, 0, 0]), 16)),
)


@dataclass(frozen=True)
class Route:
    """Immutable local operator input. Do not construct routes from API parameters."""
    node_id: str
    address: str = field(repr=False)
    user: str = field(repr=False)
    services: frozenset[int]

    def __post_init__(self):
        canonical_id(self.node_id)
        if not isinstance(self.address, str):
            raise ValueError("literal address required")
        addr = IPv4Address(self.address)
        if addr.is_multicast or addr.is_reserved or addr.is_loopback or addr.is_link_local or addr.is_unspecified:
            raise ValueError("invalid destination")
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.-]{0,62}", self.user):
            raise ValueError("invalid SSH account")
        if not isinstance(self.services, frozenset) or not self.services or not self.services <= _SERVICES:
            raise ValueError("unapproved service")
        if any(type(port) is not int for port in self.services):
            raise ValueError("invalid port")


def _shutdown(proc):
    if proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(timeout=2)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=3)


class LanSSH:
    kind = "lan"

    def __init__(self, registry: Registry, route: Route, token: str, *, ssh: Path):
        self.registry = registry
        self.route = route
        self._token = token
        self.ssh = Path(ssh)
        if not self.ssh.is_absolute() or self.ssh.name.lower() not in ("ssh", "ssh.exe") or not self.ssh.is_file():
            raise ValueError("trusted absolute OpenSSH executable required")
        self._validate_route()

    def _validate_route(self):
        if not any(IPv4Address(self.route.address) in block for block in _PRIVATE):
            raise PermissionError("LAN requires an approved private IPv4 address")

    def _authorized(self):
        return self.registry.authenticate(self.route.node_id, self._token)

    def _command(self, local_port, remote_port):
        self._validate_route()
        if type(remote_port) is not int or remote_port not in self.route.services:
            raise PermissionError("service not approved")
        if type(local_port) is not int or not 1024 <= local_port <= 65535:
            raise ValueError("invalid local port")
        if not self._authorized():
            raise PermissionError("node not paired")
        return [
            str(self.ssh), "-F", "none", "-NTax", "-v",
            "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes",
            "-o", "UpdateHostKeys=no", "-o", "ExitOnForwardFailure=yes",
            "-o", "ConnectTimeout=8", "-o", "ServerAliveInterval=10",
            "-o", "ServerAliveCountMax=2", "-o", "PreferredAuthentications=publickey",
            "-L", f"127.0.0.1:{local_port}:127.0.0.1:{remote_port}",
            "-l", self.route.user, self.route.address,
        ]

    @contextmanager
    def forward(self, remote_port: int):
        """One bounded startup. No retries or remote commands; reconnect explicitly."""
        with socket.socket() as reservation:
            reservation.bind(("127.0.0.1", 0))
            port = reservation.getsockname()[1]
            command = self._command(port, remote_port)
        proc = subprocess.Popen(
            command, shell=False, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        ready, closed = Event(), Event()

        def drain():
            # Wait until SSH has passed ExitOnForwardFailure. A probe connection
            # would consume a one-shot service. Never persist SSH debug output.
            for line in proc.stderr:
                if line.strip() == b"debug1: Entering interactive session.":
                    ready.set()

        def monitor():
            while not closed.wait(1) and proc.poll() is None:
                try:
                    if self._authorized():
                        continue
                except Exception:
                    pass  # Fail closed if the local trust store is unavailable.
                proc.terminate()
                return

        reader = Thread(target=drain, daemon=True)
        watcher = Thread(target=monitor, daemon=True)
        reader.start()
        watcher.start()
        try:
            deadline = monotonic() + 12
            while not ready.wait(0.05):
                if proc.poll() is not None or monotonic() >= deadline:
                    raise ConnectionError("SSH forwarding unavailable")
            if proc.poll() is not None or not self._authorized():
                raise ConnectionError("SSH forwarding unavailable")
            yield port
        finally:
            closed.set()
            _shutdown(proc)
            watcher.join(timeout=4)
            reader.join(timeout=2)
            proc.stderr.close()
