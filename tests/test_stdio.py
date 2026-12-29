"""SDK initialize, discovery and actual stdio calls to an isolated queue."""
import os
import asyncio
from pathlib import Path
import sys
import unittest

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from api.control import TOOLS


class StdioTests(unittest.IsolatedAsyncioTestCase):
    async def probe(self, live):
        args = [str(Path("mcp/stdio.py").resolve()), "--ephemeral"]
        if live:
            args += ["--sample"]
        params = StdioServerParameters(command=sys.executable, args=args)
        async with stdio_client(params) as (r, w), ClientSession(r, w) as session:
            await session.initialize()
            discovered = await session.list_tools()
            self.assertEqual(sorted(t.name for t in discovered.tools), sorted(TOOLS))

            async def call(name, **kw):
                answer = await session.call_tool(name, kw)
                self.assertFalse(answer.isError, name)
                return answer.structuredContent

            node = (await call("list_cluster_nodes"))["nodes"][0]["node_id"]
            self.assertTrue((await call("get_node_status", node_id=node))["online"])
            self.assertTrue((await call("list_node_connections", node_id=node))["links"])
            self.assertGreater((await call("get_cluster_resources"))["ram_total"], 0)
            self.assertEqual((await call("benchmark_connection"))["scope"], "loopback")
            self.assertEqual((await call("start_distributed_inference", model="smol", link="wan"))["error"],
                             "not_enabled")
            self.assertEqual((await call("estimate_model_requirements", weights_bytes=4,
                                         kv_bytes=2, buffer_bytes=1))["minimum_bytes"], 7)
            self.assertEqual((await call("plan_model_distribution", request={}, candidates=[]))["error"],
                             "invalid_request")
            self.assertEqual((await call("cancel_task", task_id="unknown"))["error"], "not_found")
            engines = (await call("list_inference_engines"))["engines"]
            if not live:
                self.assertEqual(engines, [])
                return
            self.assertEqual(engines[0]["engine"], "llama_cpp")
            engine = {"engine": "llama_cpp", "model": "smol"}
            self.assertEqual((await call("list_models", engine="llama_cpp"))["models"][0]["id"], "smol")
            self.assertTrue((await call("benchmark_node"))["correct"])
            item = await call("submit_task", **engine, prompt="Name the capital of France in one word.")
            task = {"task_id": item["task_id"]}
            for _ in range(80):
                if (await call("get_task_status", **task))["status"] not in ("queued", "running"):
                    break
                await asyncio.sleep(0.2)
            result = await call("get_task_result", **task)
            self.assertEqual(result["status"], "succeeded", result["error"])
            self.assertIn("paris", result["result"].lower())
            self.assertEqual((await call("get_task_logs", **task))["logs"][-1]["status"], "succeeded")
            self.assertTrue((await call("unload_model", **engine))["unloaded"])

    async def test_protocol(self):
        await asyncio.wait_for(self.probe(False), timeout=45)

    @unittest.skipUnless(os.getenv("LAC_LIVE_SAMPLE") == "1", "requires authorized CUDA sample")
    async def test_live_sample(self):
        await asyncio.wait_for(self.probe(True), timeout=100)
