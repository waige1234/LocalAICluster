import json
import tempfile
import unittest
from pathlib import Path
from benchmark.run import evidence, run
from benchmark.history import summaries
from engines.llama_cpp import flags
from scripts.fetch_runtime import MODEL_HASH, fetch


class RuntimeTest(unittest.TestCase):
    def test_bounds(self):
        for bad in (True, 0, 1023, 65536, "host"):
            with self.assertRaises(ValueError):
                flags("joint", bad)
        with self.assertRaises(ValueError):
            flags("local", 50052)

    def test_split(self):
        self.assertIn("CUDA0,RPC0", flags("joint", 50052))
        self.assertNotIn("--tensor-split", flags("default", 50052))
        self.assertIn("RPC0", flags("remote", 50052))
        self.assertNotIn("--rpc", flags("local", None))
        self.assertEqual(flags("joint", 50052, True)[-1], "15")

    def test_weighted_joint(self):
        self.assertEqual(flags("joint", 50062, gpu_parts=7)[-1], "7,1")
        for bad in [True, 0, 31, 1.5, "7,1"]:
            with self.assertRaises(ValueError):
                flags("joint", 50062, gpu_parts=bad)
        for mode, cpu in [("joint", True), ("default", False), ("remote", False)]:
            with self.assertRaises(ValueError):
                flags(mode, 50062, cpu, 3)

    def test_split_profile_scope(self):
        for peer, mode, cpu in [("usb", "joint", False), ("laptop", "remote", False),
                                ("laptop", "joint", True), ("local", "local", False)]:
            with self.assertRaises(ValueError):
                run(peer, mode, cpu, gpu_parts=3)

    def test_weighted_history(self):
        report = dict(model_sha256=MODEL_HASH, mode="joint", peer="laptop",
                      layers={"CUDA0": 28, "RPC0": 3}, remote_graphs=49, requested_split=[7, 1],
                      trials=[dict(tokens=16, correct=True, ttft_ms=30, decode_tps=25, seconds=1)]*3)
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            file = folder / "cuda-laptop-joint-7to1.json"
            file.write_text(json.dumps(report))
            row, = summaries(folder)
            self.assertEqual((row["gpu_parts"], row["local"], row["remote"]), (7, 28, 3))
            self.assertNotIn("trials", row)
            for invalid in [dict(requested_split=[3, 1]), dict(remote_graphs=0),
                            dict(layers={"RPC0": 31})]:
                file.write_text(json.dumps({**report, **invalid}))
                self.assertFalse(summaries(folder))

    def test_memory_evidence(self):
        result = evidence("RPC0[local] KV buffer size = 5.25 MiB\n"
                          "CUDA0 compute buffer size = 29.05 MiB")
        self.assertEqual(result["kv_mib"], {"RPC0": 5.25})
        self.assertEqual(result["compute_mib"], {"CUDA0": 29.05})
        self.assertEqual(result["weights_mib"], {})

    def test_proof(self):
        info = evidence("layer 1 assigned to device RPC0\nlayer 2 assigned to device CUDA0\n"
                        "RPC0[local] model buffer size = 6.78 MiB\n[work] GRAPH_COMPUTE")
        self.assertEqual(info["layers"], {"RPC0": 1, "CUDA0": 1})
        self.assertEqual(info["weights_mib"], {"RPC0": 6.78})
        self.assertEqual(info["remote_graphs"], 1)

    def test_refuse_corrupted_cache(self):
        with tempfile.TemporaryDirectory() as root:
            item = Path(root) / "sample"
            item.write_bytes(b"untrusted")
            with self.assertRaises(ValueError):
                fetch(item, "unused", "x")
