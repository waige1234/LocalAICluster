"""Short-lived, mutually pinned links to explicitly selected nodes."""
import asyncio
from contextlib import asynccontextmanager, ExitStack
from dataclasses import dataclass, field
import ipaddress
import json
import os
from pathlib import Path
import secrets
import socket
import uuid
import statistics
import struct
import subprocess
import time

import psutil

from transport import paired
from transport.usb import UsbTransport, UsbError

TAIL = ipaddress.ip_network("100.64.0.0/10")
LAN = tuple(ipaddress.ip_network(block) for block in ((0x0A000000, 8), (0xAC100000, 12), (0xC0A80000, 16)))
LOCAL = "127.0.0.1"


def validate(address, wan):
    ip = ipaddress.IPv4Address(address)
    if not (ip in TAIL if wan else any(ip in block for block in LAN)):
        raise ValueError
    return ip


def tailscale(address):
    """Require membership in the active tailnet, even for a valid CGNAT address."""
    validate(address, True)
    tool = Path(os.environ["ProgramFiles"]) / "Tailscale/tailscale.exe"
    try:
        result = subprocess.run([tool, "status", "--json"], timeout=5, check=True,
                                stdin=subprocess.DEVNULL, capture_output=True)
        state = json.loads(result.stdout)
        if state["BackendState"] == "Running":
            source = next(ip for ip in state["TailscaleIPs"] if ":" not in ip)
            validate(source, True)
            for peer in state["Peer"].values():
                if address in peer["TailscaleIPs"] and peer.get("Online"):
                    kind = "direct" if peer.get("CurAddr") else (
                        "relay" if peer.get("PeerRelay") or peer.get("Relay") else "unknown")
                    return source, kind
    except (OSError, KeyError, TypeError, ValueError, StopIteration, subprocess.SubprocessError):
        pass
    raise ConnectionError("Private overlay unavailable")


def local_source(address):
    ip = validate(address, False)
    for name, entries in psutil.net_if_addrs().items():
        if "tailscale" in name.lower():
            continue
        for entry in entries:
            if entry.family != socket.AF_INET or not entry.netmask:
                continue
            net = ipaddress.ip_network(f"{entry.address}/{entry.netmask}", strict=False)
            if ip in net and entry.address != address and ip not in (net.broadcast_address, net.network_address):
                validate(entry.address, False)
                return entry.address
    raise ConnectionError("No on-link IPv4 route")


@dataclass
class Route:
    peer: str
    kind: str
    address: str = field(repr=False)
    expected: str = field(repr=False)
    port: int = 50168
    path: str = ""
    threads: int = 0
    memory: int = 0
    rtt: float = 0
    joint: bool = False
    legacy: bool = False
    up: float = 0
    down: float = 0
    jitter: float = 0
    hints: tuple = field(default=("", ""), repr=False)
    interrupted: bool = False

    @property
    def node_id(self):
        return uuid.uuid5(uuid.NAMESPACE_OID, "lac:" + self.expected)

    def summary(self):
        return dict(peer=self.peer, via=self.kind, path=self.path, threads=self.threads, legacy=self.legacy,
                    memory=self.memory, rtt_ms=round(self.rtt, 2), joint=self.joint,
                    jitter_ms=round(self.jitter, 2), up_mbps=round(self.up, 2), down_mbps=round(self.down, 2))

    @asynccontextmanager
    async def channel(self, ctx, command):
        source = LOCAL
        if self.kind == "wan":
            source, self.path = await asyncio.to_thread(tailscale, self.address)
            if command == 2 and not self.joint:
                raise ConnectionError("Joint overlay policy")
        elif self.kind == "lan":
            source = local_source(self.address)
        elif self.kind != "usb" or self.address != LOCAL:
            raise PermissionError
        pair = asyncio.open_connection(self.address, self.port, local_addr=(source, 0), ssl=ctx,
                                       server_hostname="LocalAICluster", ssl_handshake_timeout=5)
        reader, writer = await asyncio.wait_for(pair, 7)
        try:
            paired.verify(writer.get_extra_info("ssl_object").getpeercert(True), self.expected)
            writer.write(b"\1")
            if await asyncio.wait_for(reader.readexactly(1), 5) != b"\1":
                raise ConnectionError
            writer.write(bytes([command]))
            yield reader, writer
        finally:
            writer.close()
            try:
                await asyncio.wait_for(writer.wait_closed(), 1)
            except (OSError, TimeoutError):
                writer.transport.abort()

    async def measure(self, ctx, allow_joint):
        async with asyncio.timeout(16), self.channel(ctx, 3) as (reader, writer):
            try:
                header = await reader.readexactly(5)
            except asyncio.IncompleteReadError as exc:
                if exc.partial or self.peer != "laptop" or self.kind != "lan":
                    raise
                header = None
            if header is None:
                # A pre-network Windows provider closes after an unknown command.
                # Require a second full pinned handshake and explicit legacy hello.
                async with self.channel(ctx, 1) as (old, _):
                    start = time.perf_counter()
                    if await old.readexactly(1) != b"\1":
                        raise ConnectionError
                    self.rtt = (time.perf_counter() - start) * 1000
                    self.legacy = self.joint = True
                    return self
            self.threads, self.memory, flag = struct.unpack(">HHB", header)
            if not 1 <= self.threads <= 512 or self.memory < 256:
                raise ConnectionError
            times = []
            extended = False
            for value in (b"r", b"b", b"c"):
                start = time.perf_counter()
                writer.write(value)
                response = await reader.readexactly(1)
                if value == b"r" and response == b"R":
                    extended = True
                elif response != value:
                    raise ConnectionError
                times.append(1000 * (time.perf_counter() - start))
            self.rtt = statistics.median(times)
            self.jitter = max(times) - min(times)
            if flag in (2, 3):
                block = secrets.token_bytes(131072)
                start = time.perf_counter()
                writer.write(block)
                await writer.drain()
                if await reader.readexactly(1) != b"\1":
                    raise ConnectionError
                middle = time.perf_counter()
                if await reader.readexactly(len(block)) != block:
                    raise ConnectionError
                end = time.perf_counter()
                self.up = len(block) * 8e-6 / max(1e-6, middle - start)
                self.down = len(block) * 8e-6 / max(1e-6, end - middle + self.rtt / 1000)
                if extended:
                    raw = await reader.readexactly(8)
                    self.hints = decode_hints(raw)
            if self.kind == "wan":
                _, self.path = await asyncio.to_thread(tailscale, self.address)
            self.joint = flag in (1, 3) and (self.kind != "wan" or allow_joint)
        return self


def decode_hints(data):
    if len(data) != 8:
        raise ConnectionError
    def address(raw, overlay):
        if not any(raw):
            return ""
        try:
            return str(validate(raw, overlay))
        except ValueError as exc:
            raise ConnectionError from exc
    return address(data[:4], False), address(data[4:], True)


def candidates(stack: ExitStack, peer, lan, wan, usb, automatic=False, allow_wan=False):
    expected = paired.pin(peer)
    if automatic:
        saved_lan, saved_wan = paired.addresses(peer, expected)
        lan = lan or saved_lan
        if allow_wan:
            wan = wan or saved_wan
    if usb and peer == "phone":
        try:
            device = UsbTransport.discover(port=50055)
            port = stack.enter_context(device.forward(50055))
            yield Route(peer, "usb", LOCAL, expected, port)
        except UsbError:
            pass
    if lan:
        yield Route(peer, "lan", lan, expected)
    if wan:
        yield Route(peer, "wan", wan, expected)


async def choose(ctx, routes, joint, wide):
    # One worker slot per physical device. Avoid simultaneous probes to aliases.
    usable = []
    for link in sorted(routes, key=lambda r: r.kind == "wan"):
        if usable and link.kind == "wan":
            continue
        try:
            await link.measure(ctx, wide)
            if not joint or link.joint:
                usable.append(link)
        except PermissionError:
            raise
        except (OSError, TimeoutError, EOFError):
            continue
    return min(usable, key=cost, default=None)


def cost(route):
    # Compare sampled round trips and an approximate 4 MiB upload.
    return route.rtt + route.jitter + 32_000 / max(route.up, 0.5)


async def pipe(reader, writer):
    while data := await asyncio.wait_for(reader.read(131072), 65):
        writer.write(data)
        await asyncio.wait_for(writer.drain(), 30)


@asynccontextmanager
async def bridge(route, ctx):
    active = set()
    lock = asyncio.Lock()

    async def connect(reader, writer):
        current = asyncio.current_task()
        active.add(current)
        try:
            async with lock, route.channel(ctx, 2) as (rx, tx):
                if await asyncio.wait_for(rx.readexactly(1), 8) != b"\2":
                    raise ConnectionError
                upload = asyncio.create_task(pipe(reader, tx))
                download = asyncio.create_task(pipe(rx, writer))
                tasks = [upload, download]
                try:
                    done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
                    # Local RPC probes close normally. A peer closing first or
                    # a failed upload identifies the link to avoid on retry.
                    if (download in done and upload not in done) or (
                            upload in done and not upload.cancelled() and upload.exception()):
                        route.interrupted = True
                finally:
                    for task in tasks:
                        task.cancel()
                    await asyncio.gather(*tasks, return_exceptions=True)
        except (OSError, EOFError):
            route.interrupted = True  # Never splice a replacement into a live RPC.
        finally:
            writer.close()
            active.discard(current)

    async with await asyncio.start_server(connect, LOCAL, 0) as listener:
        try:
            yield listener.sockets[0].getsockname()[1]
        finally:
            listener.close()
            for task in list(active):
                task.cancel()
            await asyncio.gather(*active, return_exceptions=True)
