"""Opt-in physical proof, using isolated enrollment and a fixed sample."""
import os
from pathlib import Path
import secrets
import tempfile
import unittest

from fastapi.testclient import TestClient

from api.control import Control
from api.web import create_app


@unittest.skipUnless(os.environ.get("LAC_LIVE_USB") == "1", "requires one approved USB device")
class LiveUsb(unittest.TestCase):
    def test_registration_inference_and_revoke(self):
        key = secrets.token_urlsafe()
        with tempfile.TemporaryDirectory() as directory:
            control = Control(Path(directory), usb_test=True)
            try:
                app = create_app(control, key)
                with TestClient(app, base_url="http://127.0.0.1", client=("127.0.0.1", 5678),
                                headers={"Authorization": "Bearer " + key}) as http:
                    uid = http.post("/api/pair_usb", json={}).json()["node_id"]
                    node = {"node_id": uid}
                    self.assertTrue(http.post("/api/get_node_status", json=node).json()["online"])
                    self.assertEqual(http.post("/api/pair_usb", json={}).json()["node_id"], uid)
                    job = {"model": "smol", "link": "usb"}
                    ans = http.post("/api/start_distributed_inference", json=job).json()
                    self.assertGreater(ans["layers"]["RPC0"], 0)
                    self.assertGreater(ans["layers"]["CUDA0"], 0)
                    self.assertGreater(ans["remote_graphs"], 0)
                    self.assertTrue(all(t["correct"] for t in ans["trials"]))
                    self.assertTrue(http.post("/api/revoke_usb", json=node).json()["revoked"])
                    self.assertEqual(http.post("/api/start_distributed_inference", json=job).status_code, 403)
            finally:
                control.close()
