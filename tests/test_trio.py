"""Protocol, placement and fail-closed checks without devices or inference."""
import json
from pathlib import Path
import socket
import tempfile
import struct
import unittest
from unittest.mock import patch

from benchmark.history import summaries
from scripts.fetch_runtime import MODEL_HASH
from benchmark.rpc_meter import Frames, observe, probe
from benchmark.trio import allocation
from engines.llama_cpp import flags


class TrioTests(unittest.TestCase):
    def test_bounds(self):
        ports = (50062, 50122)
        self.assertIn("CUDA0,RPC0,RPC1", flags("trio", ports))
        self.assertNotIn("--tensor-split", flags("trio", ports))
        self.assertEqual(flags("trio", ports, gpu_parts=18)[-1], "18,1,1")
        for bad in [("host", 1234), (1234, 1234), (True, 1234), (1234, 65536), (1234,)]:
            with self.assertRaises(ValueError):
                flags("trio", bad)
        for n in [0, 29, True, "default"]:
            with self.assertRaises(ValueError):
                flags("trio", ports, gpu_parts=n)
        with self.assertRaises(ValueError):
            flags("trio", ports, cpu=True)
        with self.assertRaises(ValueError):
            with observe(80):
                pass

    def test_frames(self):
        header = struct.Struct("<BQ").pack
        payload = header(10, 0) * 300
        stream = header(6, len(payload)) + payload + header(15, 0) + header(10, 1) + b"x" + header(16, 12)
        for chunk in (1, 7, 9, 161, len(stream)):
            meter = Frames()
            for i in range(0, len(stream), chunk):
                meter.feed(stream[i:i+chunk])
            self.assertEqual(meter.graphs, 1)
            meter.feed(bytes(12))
            self.assertEqual(meter.graphs, 2)

    def test_unresponsive_worker(self):
        with patch("benchmark.rpc_meter.socket.create_connection") as tcp:
            stream = tcp.return_value.__enter__.return_value.makefile.return_value.__enter__.return_value
            stream.read.side_effect = socket.timeout()
            with self.assertRaises(TimeoutError):
                probe(51000)
            stream.read.side_effect = [bytes(36)]
            with self.assertRaises(ValueError):
                probe(51000)

    def test_history_requires_both_peers(self):
        trial = dict(correct=True, tokens=16, ttft_ms=100, decode_tps=15, seconds=1,
                     graphs=dict(laptop=16, phone=16))
        data = dict(model_sha256=MODEL_HASH, app="standby", profile="trio", gpu_parts=None,
                    complete=True, layers=dict(gpu=10, laptop=15, phone=6), trials=[trial]*3,
                    links=dict(phone=dict(graphs=49), laptop=dict(graphs=49)), remote_graphs=98)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "compare-trio-default-1.json"
            path.write_text(json.dumps(data))
            row, = summaries(path.parent)
            self.assertEqual((row["local"], row["laptop"], row["phone"]), (10, 15, 6))
            self.assertNotIn("trials", row)
            for patch_ in [dict(complete=False), dict(remote_graphs=99),
                           dict(trials=[{**trial, "graphs": dict(phone=0, laptop=16)}]*3)]:
                path.write_text(json.dumps({**data, **patch_}))
                self.assertEqual(summaries(path.parent), [])

    def test_two_local_ordinals(self):
        log = ("using device RPC0 (127.0.0.1:50010)\nusing device RPC1 (127.0.0.1:50011)\n"
               "RPC0[127.0.0.1:50010] model buffer size = 10 MiB\n"
               "RPC0[127.0.0.1:50011] model buffer size = 20 MiB\n"
               "CUDA0 model buffer size = 70 MiB\n")
        log += "".join(f"layer {i} assigned to device {d}\n" for i, d in enumerate(
            ["CUDA0"] * 28 + ["RPC0"] * 2 + ["RPC1"]))
        ports = dict(laptop=50010, phone=50011)
        result = allocation(log, ports)
        self.assertEqual(result["layers"], dict(gpu=28, laptop=2, phone=1))
        self.assertEqual(result["weights_mib"], dict(gpu=70, laptop=10, phone=20))
        with self.assertRaises(RuntimeError):
            allocation(log.replace("device RPC1", "device RPC0"), ports)
        with self.assertRaises(RuntimeError):
            allocation(log, dict(laptop=50011, phone=50010))
