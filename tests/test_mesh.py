"""No device access, personal credentials, active network or model needed."""
import asyncio
from contextlib import asynccontextmanager
import io
import json
import os
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

from api.control import Control, TOOLS
from api.web import create_app
from engines.llama_cpp import _placement
from scheduler import dispatch as jobs
from transport import mesh, paired


def link(kind, up=40, name="phone"):
    return mesh.Route(name, kind, "fixture", "a" * 64, threads=2, memory=512, rtt=1, joint=True, up=up)


class Policy(unittest.TestCase):
    def test_addresses(self):
        for bad in ["localhost", "::1", "127.0.0.1", "0.0.0.0", "203.0.113.8", "100.63.1.1", "100.128.1.2"]:
            for overlay in [True, False]:
                with self.assertRaises(ValueError):
                    mesh.validate(bad, overlay)
        mesh.validate("100.64.0.1", True)
        with self.assertRaises(ValueError):
            mesh.validate("100.64.0.1", False)

    def test_overlay_membership(self):
        state = {"BackendState": "Running", "TailscaleIPs": ["100.64.0.1"],
                 "Peer": {"a": {"TailscaleIPs": ["100.64.0.2"], "Online": True, "Relay": "test"}}}
        with patch.dict(os.environ, ProgramFiles="unused"), patch.object(mesh.subprocess, "run") as run:
            for kind in ("relay", "direct"):
                run.return_value.stdout = json.dumps(state)
                self.assertEqual(mesh.tailscale("100.64.0.2")[1], kind)
                state["Peer"]["a"]["CurAddr"] = "direct"
            with self.assertRaises(ConnectionError):
                mesh.tailscale("100.64.0.3")
            state["BackendState"] = "NeedsLogin"
            run.return_value.stdout = json.dumps(state)
            with self.assertRaises(ConnectionError):
                mesh.tailscale("100.64.0.2")

    def test_identity_and_logs(self):
        self.assertEqual(link("usb").node_id, link("lan").node_id)
        with self.assertRaises(PermissionError):
            paired.verify(b"untrusted", "a"*64)
        self.assertNotIn("fixture", repr(link("lan")))
        lines = []
        _placement(io.BytesIO(b"input secret\nlayer 1 assigned to device CUDA0, secret\n"), lines)
        self.assertEqual(lines, ["layer 1 assigned to device CUDA0"])

    def test_authenticated_hints_only(self):
        data = bytes([10, 1, 2, 3, 100, 90, 1, 2])
        self.assertEqual(mesh.decode_hints(data), (".".join(["10", "1", "2", "3"]), "100.90.1.2"))
        self.assertEqual(mesh.decode_hints(bytes(8)), ("", ""))
        for bad in [data[:7], bytes([127, 0, 0, 1]) + data[4:], data[:4] + bytes([8, 8, 8, 8])]:
            with self.assertRaises(ConnectionError):
                mesh.decode_hints(bad)
        with patch.object(paired, "read", return_value=b"old|fixture|fixture"):
            self.assertEqual(paired.addresses("phone", "other"), ("", ""))

    def test_explicit_authorization(self):
        self.assertNotIn("network_task", TOOLS)
        with tempfile.TemporaryDirectory() as tmp:
            control = Control(Path(tmp), mesh=True)
            try:
                with TestClient(create_app(control, "s"*40), base_url="http://127.0.0.1",
                                client=("127.0.0.1", 1234)) as http:
                    call = lambda **kw: http.post("/api/network_task", json=dict(mode="probe", **kw),
                                                  headers={"Authorization": "Bearer "+"s"*40}).status_code
                    self.assertEqual(call(phone=True, usb=True), 403)
                    self.assertEqual(call(approved=True, wan=False, phone=True, phone_wan="100.64.1.1"), 403)
                    self.assertEqual(call(approved=True, wan=False, wide=True), 403)
                    self.assertEqual(call(approved=True, laptop=True, laptop_lan="203.0.113.8"), 400)
                    self.assertEqual(call(approved=True, phone=True, usb=1), 400)
                    self.assertEqual(call(approved=True, tokens=999), 400)
                    with patch.object(jobs, "dispatch", return_value={"links": []}) as run:
                        self.assertEqual(call(approved=True, laptop=True), 200)
                        self.assertEqual(run.await_args.args[1]["laptop"], ("", "", False, True, True))
                        self.assertTrue(run.await_args.args[-1])
                        self.assertEqual(call(approved=True, laptop=True, wan=False), 200)
                        self.assertFalse(run.await_args.args[-1])
            finally:
                control.close()


class Selection(unittest.IsolatedAsyncioTestCase):
    async def test_selection_and_pin_failure(self):
        usb, lan, vpn = link("usb", 20), link("lan", 80), link("wan", 500)
        with patch.object(mesh.Route, "measure", new_callable=AsyncMock) as measure:
            self.assertIs(await mesh.choose(None, [usb, lan, vpn], False, False), lan)
            self.assertEqual(measure.await_count, 2)
            measure.side_effect = [ConnectionError, ConnectionError, None]
            self.assertIs(await mesh.choose(None, [usb, lan, vpn], False, False), vpn)
            measure.side_effect = PermissionError
            with self.assertRaises(PermissionError):
                await mesh.choose(None, [usb, vpn], False, False)

    async def test_joint_defaults_allow_overlay_with_peer_support(self):
        class Echo:
            def __init__(self, flag):
                self.buf = struct.pack(">HHB", 3, 512, flag)

            def write(self, data):
                self.buf += (b"\1" if len(data) > 1 else b"") + data

            async def drain(self):
                pass

            async def readexactly(self, n):
                data, self.buf = self.buf[:n], self.buf[n:]
                return data

        for flag, path, allow, ok in [(3, "relay", True, True), (3, "direct", False, False),
                                      (2, "direct", True, False), (3, "direct", True, True)]:
            @asynccontextmanager
            async def channel(*args):
                stream = Echo(flag)
                yield stream, stream
            with patch.object(mesh.Route, "channel", channel), patch.object(mesh, "tailscale", return_value=("", path)):
                route = await link("wan").measure(None, allow)
                self.assertEqual(route.joint, ok)

    async def test_local_priority_then_wan_then_local(self):
        lan, vpn = link("lan"), link("wan")
        with patch.object(mesh.Route, "measure", new_callable=AsyncMock) as measure:
            measure.side_effect = [None, ConnectionError, None, None]
            for expected in (lan, vpn, lan):
                self.assertIs(await mesh.choose(None, [vpn, lan], True, True), expected)
            self.assertEqual(measure.await_count, 4)

    async def test_reconnect_joint_after_lan_failure(self):
        lan, vpn = link("lan"), link("wan")
        with (patch.object(paired, "client"), patch.object(mesh, "candidates", return_value=[lan, vpn]),
              patch.object(mesh.Route, "measure", new_callable=AsyncMock),
              patch.object(jobs, "joint", side_effect=[ConnectionError, {"text": "ok"}]) as job,
              patch.object(asyncio, "sleep", new_callable=AsyncMock)):
            result = await jobs.dispatch("joint", {"phone": ()}, "input", 8, True)
            self.assertEqual(result["attempts"], 2)
            self.assertEqual([a.args[0][0].kind for a in job.await_args_list], ["lan", "wan"])

    async def test_joint_retry_keeps_unaffected_peer_local(self):
        def choices(stack, name):
            for kind in ("lan", "wan"):
                route = link(kind, name=name)
                if name == "laptop":
                    route.expected = "b" * 64
                yield route

        seen = []
        async def run(routes, *args):
            seen.append([r.kind for r in routes])
            if len(seen) == 1:
                routes[0].interrupted = True
                raise ConnectionError
            return {"text": "ok"}

        with (patch.object(paired, "client"), patch.object(mesh, "candidates", choices),
              patch.object(mesh.Route, "measure", new_callable=AsyncMock),
              patch.object(jobs, "joint", run), patch.object(asyncio, "sleep", new_callable=AsyncMock)):
            result = await jobs.dispatch("joint", {"phone": (), "laptop": ()}, "input", 8, True)
            self.assertEqual(result["attempts"], 2)
            self.assertEqual(seen, [["lan", "lan"], ["wan", "lan"]])

    async def test_legacy_windows_lan_only(self):
        class Reader:
            async def readexactly(self, n):
                if n == 5:
                    raise asyncio.IncompleteReadError(b"", n)
                return b"\1"
        @asynccontextmanager
        async def channel(*args):
            yield Reader(), None
        with patch.object(mesh.Route, "channel", channel):
            route = await link("lan", name="laptop").measure(None, False)
            self.assertTrue(route.legacy and route.joint)
            with self.assertRaises(asyncio.IncompleteReadError):
                await link("wan", name="laptop").measure(None, True)

    async def test_replan_after_failure(self):
        routes = [link("usb", 50), link("lan", 10)]
        with (patch.object(paired, "client"), patch.object(mesh, "candidates", return_value=routes),
              patch.object(mesh.Route, "measure", new_callable=AsyncMock),
              patch.object(jobs, "independent", side_effect=[EOFError, {"text": "answer"}]) as job,
              patch.object(asyncio, "sleep", new_callable=AsyncMock)):
            result = await jobs.dispatch("independent", {"phone": ()}, "input", 8, False)
            self.assertEqual(result["attempts"], 2)
            self.assertEqual([a.args[0].kind for a in job.await_args_list], ["usb", "lan"])
            self.assertEqual(result["failures"], ["EOFError"])

    async def test_no_silent_downgrade(self):
        with (patch.object(paired, "client"), patch.object(mesh, "candidates", return_value=[]),
              patch.object(jobs, "joint") as joint, patch.object(asyncio, "sleep", new_callable=AsyncMock)):
            result = await jobs.dispatch("joint", {"phone": (), "laptop": ()}, "input", 8, False)
            self.assertEqual(result["attempts"], 3)
            self.assertIn("error", result)
            joint.assert_not_called()
