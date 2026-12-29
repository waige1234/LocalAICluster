"""Offline trust and transport checks. No authorized peer or SSH daemon needed."""
from io import BytesIO
from ipaddress import IPv4Address
from pathlib import Path
import shutil
import socket
import subprocess
from tempfile import TemporaryDirectory
from threading import Event
import unittest
from unittest.mock import Mock, patch
from uuid import uuid4

from core import Registry
from transport.lan import benchmark_loopback, LanSSH
from transport.lan.probe import _expect
from transport.security import API_PORT, PROBE_PORT, RPC_PORT, Route
from transport.wan import WanSSH


_TEST_LAN = str(IPv4Address(bytes([10, 0, 0, 2])))


class TrustTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "pairings.sqlite"
        self.store = Registry(self.path)
        self.uid = str(uuid4())
        self.token = self.store.pair(self.uid)

    def test_dedup_identity_persistence_and_timeout(self):
        self.assertFalse(self.store.nodes()[0]["online"])
        with patch("core.registry.time.time", return_value=100):
            for link in ("wifi", "usb", "usb"):
                self.store.register(self.uid.upper(), link, self.token)
            nodes = Registry(self.path).nodes()
        self.assertEqual(len(nodes), 1)
        self.assertTrue(nodes[0]["online"])
        self.assertEqual([entry["link"] for entry in nodes[0]["links"]], ["usb", "wifi"])
        self.assertFalse(self.store.nodes()[0]["online"])
        self.assertNotIn(self.token, repr(nodes))
        self.assertNotIn(self.token.encode(), self.path.read_bytes())

    def test_credential_rejection_and_revoke(self):
        with self.assertRaises(ValueError):
            self.store.pair(self.uid)
        for other, token in [(str(uuid4()), self.token), (self.uid, ""), (self.uid, "x" * 64)]:
            with self.assertRaises(PermissionError):
                self.store.register(other, "lan", token)
        self.store.register(self.uid, "usb", self.token)
        self.assertTrue(self.store.revoke(self.uid))
        self.assertEqual(self.store.nodes(), [])
        replacement = self.store.pair(self.uid)
        self.assertFalse(self.store.authenticate(self.uid, self.token))
        self.assertTrue(self.store.authenticate(self.uid, replacement))
        self.assertEqual(self.store.nodes()[0]["links"], [])

    def test_malformed_input(self):
        with self.assertRaises(ValueError):
            self.store.pair("invalid")
        with self.assertRaises(ValueError):
            self.store.register(self.uid, "other", self.token)
        for address, user, port in [
            ("localhost", "operator", PROBE_PORT),
            ("127.0.0.1", "operator", PROBE_PORT),
            (_TEST_LAN, "-oProxyCommand", PROBE_PORT),
            (_TEST_LAN, "operator", 22),
            (_TEST_LAN, "operator", float(RPC_PORT)),
        ]:
            with self.assertRaises(ValueError):
                Route(self.uid, address, user, frozenset({port}))

    def _ssh(self):
        executable = shutil.which("ssh")
        if not executable:
            self.skipTest("OpenSSH not available")
        return Path(executable).resolve()

    def test_ssh_dry_run_no_connection(self):
        route = Route(self.uid, _TEST_LAN, "operator", frozenset({RPC_PORT}))
        adapter = LanSSH(self.store, route, self.token, ssh=self._ssh())
        command = adapter._command(45052, RPC_PORT)
        self.assertNotIn(self.token, " ".join(command))
        # -G only prints the parsed effective configuration, without connecting.
        result = subprocess.run([command[0], "-G", *command[1:]], capture_output=True,
                                text=True, timeout=5, check=True).stdout.lower()
        for piece in ("stricthostkeychecking true", "exitonforwardfailure yes", "batchmode yes",
                      "sessiontype none", "localforward [127.0.0.1]:45052 [127.0.0.1]:50052"):
            self.assertTrue(piece in result, "unexpected OpenSSH configuration")
        with self.assertRaises(PermissionError):
            adapter._command(45052, API_PORT)
        self.store.revoke(self.uid)
        with self.assertRaises(PermissionError):
            adapter._command(45052, RPC_PORT)

    def test_revoke_closes_owned_process(self):
        # Process lifecycle fixture only. There is no network connection.
        route = Route(self.uid, _TEST_LAN, "operator", frozenset({PROBE_PORT}))
        adapter = LanSSH(self.store, route, self.token, ssh=self._ssh())
        stopped = Event()
        process = Mock(stderr=BytesIO(b"debug1: Entering interactive session.\n"))
        process.poll.side_effect = lambda: 0 if stopped.is_set() else None
        process.terminate.side_effect = stopped.set
        with patch("transport.security.ssh.subprocess.Popen", return_value=process):
            with adapter.forward(PROBE_PORT) as port:
                self.assertGreaterEqual(port, 1024)
                self.store.revoke(self.uid)
                self.assertTrue(stopped.wait(5))
        self.assertTrue(process.stderr.closed)

    def test_no_ready_signal_fails_closed(self):
        route = Route(self.uid, _TEST_LAN, "operator", frozenset({PROBE_PORT}))
        adapter = LanSSH(self.store, route, self.token, ssh=self._ssh())
        proc = Mock(stderr=BytesIO(b"rejected\n"))
        proc.poll.return_value = 255
        with patch("transport.security.ssh.subprocess.Popen", return_value=proc):
            with self.assertRaises(ConnectionError), adapter.forward(PROBE_PORT):
                self.fail("failed SSH cannot yield a port")
        self.assertTrue(proc.stderr.closed)

    def test_wan_is_opt_in_and_rejects_rpc(self):
        ssh = self._ssh()
        route = Route(self.uid, "192.0.2.1", "operator", frozenset({API_PORT}))
        with self.assertRaises(PermissionError):
            LanSSH(self.store, route, self.token, ssh=ssh)
        with self.assertRaises(PermissionError):
            WanSSH(self.store, route, self.token, ssh=ssh)
        rpc = Route(self.uid, route.address, route.user, frozenset({RPC_PORT}))
        with self.assertRaises(PermissionError):
            WanSSH(self.store, rpc, self.token, ssh=ssh, enabled=True)
        wan = WanSSH(self.store, route, self.token, ssh=ssh, enabled=True)
        self.assertIn("127.0.0.1:45054:127.0.0.1:50054", wan._command(45054, API_PORT))


class ProbeTests(unittest.TestCase):
    def test_short_read(self):
        a, b = socket.socketpair()
        with a, b:
            a.sendall(b"partial")
            a.shutdown(socket.SHUT_WR)
            with self.assertRaises(ConnectionError):
                _expect(b, b"partial plus more")

    def test_real_loopback(self):
        result = benchmark_loopback()
        self.assertEqual(result["link"], "loopback")
        for key in ("rtt_ms", "upload_bps", "download_bps", "rounds"):
            self.assertGreater(result[key], 0)
        self.assertIsNone(result["loss"])
