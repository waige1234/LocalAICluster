"""Explicitly selected Android USB transports. Never bind raw RPC on a LAN."""

from __future__ import annotations

import ipaddress
import os
import re
import subprocess
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path


class UsbError(RuntimeError):
    """Sanitized errors. Never echo ADB output, arguments or hardware serials."""


def _adb(*args: str, timeout: float = 8.0) -> str:
    try:
        result = subprocess.run(
            ["adb", "-H", "127.0.0.1", "-P", "5037", *args],
            capture_output=True, stdin=subprocess.DEVNULL, timeout=timeout,
            encoding="utf-8", errors="replace",
        )
    except (OSError, subprocess.TimeoutExpired):
        raise UsbError("ADB unavailable or timed out") from None
    if result.returncode:
        raise UsbError("ADB operation rejected or device offline")
    return result.stdout.strip()


def _usb_id(value: str) -> bool:
    # tcpip, emulators and mDNS wireless debugging are separate transports.
    return bool(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,127}", value)) and not (
        value.startswith("emulator-") or value.endswith("_adb-tls-connect")
    )


def select_device(listing: str, serial: str | None) -> str:
    devices = [
        fields[0] for line in listing.splitlines()
        if len(fields := line.split()) >= 2 and fields[1] == "device"
        and _usb_id(fields[0]) and (serial is None or fields[0] == serial)
    ]
    if len(devices) != 1:
        raise UsbError("Select exactly one authorized USB device")
    return devices[0]


def _loopback_only(port: int) -> bool:
    """Check the actual listener, including an ADB server started with -a."""
    if os.name == "nt":
        try:
            table = subprocess.run(
                ["netstat.exe", "-an"], timeout=6, capture_output=True, check=True,
                encoding="ascii", errors="replace",
            ).stdout
        except (OSError, subprocess.SubprocessError):
            raise UsbError("Cannot verify USB forwarding listener") from None
        addresses = [
            row[1].rsplit(":", 1)[0].strip("[]") for line in table.splitlines()
            if len(row := line.split()) >= 4 and row[0] == "TCP"
            and row[1].endswith(f":{port}") and row[2].endswith(":0")
        ]
    else:
        addresses = []
        for path in (Path("/proc/net/tcp"), Path("/proc/net/tcp6")):
            if path.exists():
                for line in path.read_text().splitlines()[1:]:
                    row = line.split()
                    address, value = row[1].split(":")
                    if row[3] == "0A" and int(value, 16) == port:
                        raw = bytes.fromhex(address)
                        packed = b"".join(raw[i:i+4][::-1] for i in range(0, len(raw), 4))
                        addresses.append(str(ipaddress.ip_address(packed)))
    return bool(addresses) and all(ipaddress.ip_address(ip).is_loopback for ip in addresses)


@dataclass(frozen=True)
class UsbTransport:
    serial: str = field(repr=False)
    approved_port: int = 50052
    kind = "usb"

    def __post_init__(self) -> None:
        if not _usb_id(self.serial):
            raise UsbError("Invalid USB device selector")
        if type(self.approved_port) is not int or not 1024 <= self.approved_port <= 65535:
            raise UsbError("Invalid device port")

    @classmethod
    def discover(cls, serial: str | None = None, port: int = 50052) -> UsbTransport:
        return cls(select_device(_adb("devices", "-l"), serial), port)

    def _run(self, *args: str, timeout: float = 8.0) -> str:
        return _adb("-s", self.serial, *args, timeout=timeout)

    def _mappings(self) -> set[tuple[str, ...]]:
        return {tuple(line.split()) for line in self._run("forward", "--list").splitlines()}

    @contextmanager
    def forward(self, remote_port: int) -> Iterator[int]:
        if type(remote_port) is not int or remote_port != self.approved_port:
            raise UsbError("USB destination has not been approved")
        select_device(_adb("devices", "-l"), self.serial)
        if not _loopback_only(5037):
            raise UsbError("ADB server must be local-only")
        remote = f"tcp:{remote_port}"
        output = self._run("forward", "--no-rebind", "tcp:0", remote)
        if not output.isdecimal() or not 1 <= int(output) <= 65535:
            raise UsbError("ADB returned an invalid forwarding port")
        local = int(output)
        entry = (self.serial, f"tcp:{local}", remote)
        try:
            if entry not in self._mappings() or not _loopback_only(local):
                raise UsbError("USB mapping missing or listener not loopback-only")
            yield local
        finally:
            # Fail closed on a changed mapping. Never remove another user's ports.
            if entry in self._mappings():
                self._run("forward", "--remove", entry[1])
                if entry in self._mappings():
                    raise UsbError("USB forwarding cleanup failed")
