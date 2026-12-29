import tempfile
from pathlib import Path
import unittest

from fastapi.testclient import TestClient

from api.control import Control
from api.web import create_app


class ControlTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.control = Control(Path(tmp.name))
        self.addCleanup(self.control.close)
        self.key = "a" * 40
        self.http = TestClient(create_app(self.control, self.key), base_url="http://127.0.0.1",
                               client=("127.0.0.1", 1234))
        self.addCleanup(self.http.close)
        self.auth = {"Authorization": "Bearer " + self.key}

    def call(self, tool, **params):
        return self.http.post("/api/" + tool, headers=self.auth, json=params)

    def test_auth_and_origin(self):
        self.assertEqual(self.http.post("/api/list_cluster_nodes", json={}).status_code, 401)
        for header in [{"Origin": "https://example.invalid"}, {"host": "rebind.invalid"}]:
            resp = self.http.post("/api/list_cluster_nodes", headers={**self.auth, **header}, json={})
            self.assertIn(resp.status_code, (400, 403))
        self.assertEqual(self.call("close").status_code, 404)
        self.assertEqual(self.http.get("/ui/package.json").status_code, 404)

    def test_bounded_and_redacted(self):
        self.assertEqual(self.call("submit_task", prompt="x"*66000).status_code, 413)
        resp = self.call("submit_task", engine="bad", model="bad", prompt="private input")
        self.assertEqual(resp.status_code, 400)
        self.assertNotIn("private input", resp.text)
        self.assertEqual(self.call("get_task_status", task_id="missing").status_code, 404)
        self.assertEqual(self.call("get_node_status", node_id=1).status_code, 400)

    def test_denial(self):
        self.assertEqual(self.call("load_sample", threads=2).status_code, 403)
        self.assertEqual(self.call("benchmark_node").status_code, 403)
        self.assertEqual(self.call("start_distributed_inference", model="smol", link="usb").status_code, 403)
        self.assertEqual(self.call("unload_model", engine="llama_cpp", model="smol").status_code, 403)
        self.assertFalse(self.call("list_inference_engines").json()["engines"])

    def test_local(self):
        row = self.call("list_cluster_nodes").json()["nodes"][0]
        self.assertEqual(row["links"][0]["link"], "local")
        self.assertTrue(self.call("get_node_status", node_id=row["node_id"]).json()["online"])
        self.assertEqual(self.call("benchmark_connection").json()["scope"], "loopback")
        data = self.call("estimate_model_requirements", weights_bytes=123, kv_bytes=4, buffer_bytes=5)
        self.assertEqual(data.json()["minimum_bytes"], 132)
        self.assertEqual(self.call("plan_model_distribution", request={}, candidates=[]).status_code, 400)
