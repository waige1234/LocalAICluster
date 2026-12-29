"""Loopback-only tests. Never use personal SSH settings, addresses or credentials."""
import asyncio
import os
from pathlib import Path
import shutil
import socket
import struct
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

try:
    import asyncssh
except ModuleNotFoundError as exc:
    if exc.name != "asyncssh":
        raise
    raise unittest.SkipTest("install optional asyncssh for invitation checks") from None
from nodes.windows.reverse import Invitation, LOCAL, REVERSE_PORT, ROOT, SOURCE, USER, WORKER, prepare, serve


class Invitations(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        workspace = TemporaryDirectory(prefix="测试 worker ")
        self.addCleanup(workspace.cleanup)
        self.root = Path(workspace.name)
        self.private = self.root / ".private"
        self.worker = self.private / "cpu" / "bin" / WORKER
        self.worker.parent.mkdir(parents=True)
        self.client = self.root / "授权 目录"
        self.source = self.private / SOURCE
        self.notice = Path("ggml/src/ggml-cpu/llamafile/sgemm.cpp")
        (self.source / self.notice).parent.mkdir(parents=True)
        with socket.socket() as sock:
            sock.bind((LOCAL, 0))
            self.inv = Invitation(LOCAL, LOCAL, sock.getsockname()[1])

    def _build(self, real=False):
        if real:
            for target in [self.worker, self.root / "LICENSE", self.source / "LICENSE",
                           self.source / self.notice]:
                shutil.copyfile(ROOT / target.relative_to(self.root), target)
        else:
            self.worker.write_bytes(b"test fixture only")
            for file in [self.root / "LICENSE", self.source / "LICENSE"]:
                file.write_text("fixture")
            (self.source / self.notice).write_text("// Copyright fixture\n" + "//\n" * 19 + "// SOFTWARE.")
        archive = prepare(self.inv, self.root)
        with ZipFile(archive) as package:
            self.assertNotIn("host.key", package.namelist())
            package.extractall(self.client)
        with self.assertRaises(FileExistsError):
            prepare(self.inv, self.root)

    async def _start(self, ttl=15):
        event = asyncio.Event()
        self.server = asyncio.create_task(serve(self.inv, ttl, self.root, ready=event))
        self.addAsyncCleanup(self._stop)
        started = asyncio.create_task(event.wait())
        done, _ = await asyncio.wait([self.server, started], timeout=5, return_when=asyncio.FIRST_COMPLETED)
        if self.server in done:
            await self.server
        self.assertTrue(event.is_set())

    async def _stop(self):
        if not self.server.done():
            self.server.cancel()
            await asyncio.gather(self.server, return_exceptions=True)

    def test_restricted_endpoints(self):
        for invalid in ["0.0.0.0", "::", "local", "192.0.2.1", "127.0.0.1 -o"]:
            with self.assertRaises(ValueError):
                Invitation(invalid, invalid)
        with self.assertRaises(ValueError):
            Invitation(LOCAL, LOCAL, 50052)

    async def test_restrictions(self):
        self._build()
        await self._start()
        opts = dict(host=LOCAL, port=self.inv.port, config=None, username=USER,
                    agent_path=None, known_hosts=str(self.client / "known_hosts"))
        with self.assertRaises(asyncssh.PermissionDenied):
            await asyncssh.connect(**opts, client_keys=[asyncssh.generate_private_key("ssh-ed25519")])
        opts["client_keys"] = [self.client / "client.key"]
        async with asyncssh.connect(**opts) as conn:
            with self.assertRaises(asyncssh.ChannelOpenError):
                await conn.create_session(asyncssh.SSHClientSession, "true")
            with self.assertRaises(asyncssh.ChannelOpenError):
                await conn.open_connection(LOCAL, self.inv.port)
            with self.assertRaises(asyncssh.ChannelListenError):
                await conn.forward_remote_port(LOCAL, 0, LOCAL, 50052)
            with self.assertRaises((asyncssh.Error, OSError)):
                await asyncssh.connect(**opts)
        await asyncio.wait_for(self.server, 3)
        with self.assertRaises(FileNotFoundError):
            await serve(self.inv, 1, self.root)

    async def test_expiry(self):
        self._build()
        await self._start(ttl=1)
        await asyncio.wait_for(self.server, 4)
        self.assertFalse(list((self.private / "session").glob("*/host.key")))

    @unittest.skipUnless(os.name == "nt" and os.getenv("LAC_WINDOWS_LOOPBACK") == "1",
                         "opt-in Windows RPC worker test")
    async def test_real_windows_worker(self):
        # Require the pinned private CPU build. Abort before touching occupied ports.
        for port in [50052, REVERSE_PORT]:
            with socket.socket() as check:
                check.bind((LOCAL, port))
        self._build(real=True)
        await self._start(ttl=30)
        proc = await asyncio.create_subprocess_exec(
            os.environ["ComSpec"], "/d", "/c", "start.cmd", cwd=self.client,
            stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT, creationflags=0x08000000,
        )
        try:
            for _ in range(80):
                if proc.returncode is not None:
                    self.fail("launcher failed before RPC handshake")
                if self.server.done():
                    self.fail("SSH session ended early")
                try:
                    reader, writer = await asyncio.open_connection(LOCAL, REVERSE_PORT)
                except OSError:
                    await asyncio.sleep(0.2)
                    continue
                try:
                    # Pinned ggml-rpc.cpp HELLO and DEVICE_COUNT, no weights or inference.
                    writer.write(struct.pack("<BQ24x", 14, 24))
                    await writer.drain()
                    greeting = await asyncio.wait_for(reader.readexactly(36), 3)
                    self.assertEqual(struct.unpack("<Q", greeting[:8])[0], 28)
                    writer.write(struct.pack("<BQ", 15, 0))
                    await writer.drain()
                    answer = await asyncio.wait_for(reader.readexactly(12), 3)
                    self.assertEqual(struct.unpack("<QI", answer), (4, 1))
                finally:
                    writer.close()
                    await writer.wait_closed()
                break
            else:
                self.fail("forward never ready")
        finally:
            await self._stop()
            await asyncio.wait_for(proc.communicate(), 15)
            self.assertFalse(list(self.client.glob("identity-*.key")))
        for port in [50052, REVERSE_PORT]:
            with socket.socket() as check:
                check.settimeout(0.2)
                self.assertNotEqual(check.connect_ex((LOCAL, port)), 0)
