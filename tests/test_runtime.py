import tempfile
import unittest
from pathlib import Path
from benchmark.run import evidence
from engines.llama_cpp import flags
from scripts.fetch_runtime import fetch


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
