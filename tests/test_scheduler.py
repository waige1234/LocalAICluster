"""Synthetic planner inputs only. These numbers are not device benchmarks."""
from dataclasses import replace
from unittest import TestCase
from uuid import uuid4

from scheduler import Candidate, Request, available_pool, plan


class PlacementTests(TestCase):
    def setUp(self):
        self.local = Candidate(str(uuid4()), "llama_cpp", "local", 800, 40, 0, 0, rpc=True)
        self.peer = Candidate(str(uuid4()), "llama_cpp", "wifi", 600, 10, 1e7, 12, rpc=True)
        self.req = Request("llama_cpp", 900, kv_bytes=100, buffer_bytes=50, transfer_bytes_per_token=1024)

    def test_pool_never_double_counts(self):
        self.assertEqual(available_pool(700, 900, shared=True, reserve=50), 650)
        self.assertEqual(available_pool(700, 900, shared=False, reserve=50), 850)

    def test_dedup_by_uuid(self):
        usb = replace(self.peer, node_id=self.peer.node_id.upper(), link="usb")
        with self.assertRaises(ValueError):
            plan(self.req, [self.peer, usb])

    def test_joint_caps_and_replan_on_loss(self):
        result = plan(self.req, [self.local, self.peer])
        self.assertEqual(result["mode"], "joint")
        sizes = {a["node_id"]: a["required_bytes"] for a in result["allocations"]}
        self.assertEqual(sizes, {self.local.node_id: 800, self.peer.node_id: 300})
        self.assertIn("link", result["reason"])
        with self.assertRaises(ValueError):
            plan(self.req, [self.local, replace(self.peer, online=False)])
        backup = replace(self.peer, node_id=str(uuid4()), available_bytes=1500)
        new = plan(self.req, [self.local, replace(self.peer, online=False), backup])
        self.assertEqual(new["mode"], "independent")
        self.assertEqual(new["allocations"][0]["node_id"], backup.node_id)

    def test_single_first_and_manual(self):
        small = replace(self.req, weights_bytes=300)
        choices = [self.local, self.peer]
        self.assertEqual(plan(small, choices)["mode"], "independent")
        ratios = {self.local.node_id: 1, self.peer.node_id: 3}
        result = plan(replace(small, manual=ratios), choices)
        self.assertEqual(sorted(a["fraction"] for a in result["allocations"]), [0.25, 0.75])
        with self.assertRaises(ValueError):
            plan(replace(self.req, manual=ratios), choices)
        with self.assertRaises(ValueError):
            plan(replace(small, mode="independent", manual=ratios), choices)

    def test_link_selection_is_measured(self):
        small = replace(self.req, weights_bytes=300)
        usb = replace(self.peer, link="usb", bandwidth_bps=1e5, rtt_ms=1)
        result = plan(small, [self.peer, usb])
        self.assertEqual(result["allocations"][0]["link"], "wifi")
        result = plan(small, [self.peer, replace(usb, bandwidth_bps=1e8)])
        self.assertEqual(result["allocations"][0]["link"], "usb")

    def test_unsupported_splits_and_constraints(self):
        for changes in [dict(engine="ollama"), dict(engine="strata"), dict(compatible=False),
                        dict(rpc=False), dict(thermal_ok=False), dict(loss=1), dict(link="wan")]:
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                plan(replace(self.req, allow_wan=True), [self.local, replace(self.peer, **changes)])
        for engine in ("strata", "ollama"):
            with self.assertRaises(ValueError):
                plan(replace(self.req, engine=engine),
                     [replace(c, engine=engine) for c in [self.local, self.peer]])

    def test_wan_independent_requires_opt_in(self):
        node = replace(self.peer, link="wan", available_bytes=1500)
        with self.assertRaises(ValueError):
            plan(self.req, [node])
        self.assertEqual(plan(replace(self.req, allow_wan=True), [node])["mode"], "independent")

    def test_measured_power_and_stability(self):
        small = replace(self.req, policy="power", weights_bytes=100)
        with self.assertRaisesRegex(ValueError, "watts"):
            plan(small, [self.local, self.peer])
        result = plan(small, [replace(self.local, watts=200), replace(self.peer, watts=8)])
        self.assertEqual(result["allocations"][0]["node_id"], self.peer.node_id)
        stable = replace(self.peer, link="ethernet", jitter_ms=0.1, loss=0.0)
        unstable = replace(self.peer, jitter_ms=4.0, loss=0.1)
        result = plan(replace(small, policy="stability"), [stable, unstable])
        self.assertEqual(result["allocations"][0]["link"], "ethernet")
        result = plan(replace(small, policy="capacity"), [self.local, self.peer])
        self.assertEqual(result["allocations"][0]["node_id"], self.local.node_id)

    def test_reject_invalid(self):
        for changes in [dict(bandwidth_bps=0), dict(tokens_s=float("nan")), dict(loss=-1),
                        dict(tokens_s=float("inf")), dict(online="false"), dict(node_id="host")]:
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                replace(self.peer, **changes)
        for changes in [dict(allow_wan="false"), dict(weights_bytes=-5), dict(kv_bytes=-5),
                        dict(manual={self.peer.node_id: 0}), dict(mode="other")]:
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                replace(self.req, **changes)
