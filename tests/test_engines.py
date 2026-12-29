"""Local protocol fixtures only. These tests never contact an installed engine."""

from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from threading import Event, Thread
import time
import unittest

from engines import Engine, EngineError
from engines.http import MAX_RESPONSE
from task_manager import TaskManager


def chat(text="accepted", calls=None):
    return {"choices": [{"finish_reason": "tool_calls" if calls else "stop",
                         "message": {"role": "assistant", "content": text, "tool_calls": calls}}]}


@contextmanager
def fixture():
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def do_GET(self):
            data = self.rfile.read(int(self.headers.get("Content-Length", 0)))
            server.calls.append((self.path, self.headers.get("Authorization"),
                                 json.loads(data) if data else None))
            status, body, blocker = server.replies.pop(0)
            if blocker:
                server.entered.set()
                blocker.wait(4)
            raw = body if isinstance(body, bytes) else json.dumps(body).encode()
            try:
                self.send_response(status)
                if status == 302:
                    self.send_header("Location", "/unexpected")
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)
            except OSError:
                pass

        do_POST = do_GET

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        server.calls = []
        server.replies = []
        server.entered = Event()
        thread = Thread(target=server.serve_forever, args=(0.02,), daemon=True)
        thread.start()
        try:
            yield server
        finally:
            server.shutdown()
            thread.join()


def wait(manager, job):
    deadline = time.monotonic() + 4
    while time.monotonic() < deadline:
        result = manager.result(job["task_id"])
        if result["status"] not in ("queued", "running"):
            return result
        time.sleep(0.01)
    raise AssertionError("worker did not finish")


TOOLS = [{"type": "function", "function": {"name": "add", "parameters": {"type": "object"}}}]
CALL = {"type": "function", "id": "call_1", "function": {"name": "add", "arguments": '{"x":2}'}}


class EngineTests(unittest.TestCase):
    def test_configuration_has_no_implicit_targets(self):
        for port in [True, 0, 65536, "http://example.org"]:
            with self.assertRaises(ValueError):
                Engine("llama_cpp", port, ["test"])
        for models in [[], "test", ["../../test"], ["name:cloud"], ["*"]]:
            with self.assertRaises(ValueError):
                Engine("ollama", 1, models)
        with self.assertRaises(ValueError):
            Engine("strata", 1, ["test"], api_key="a\r\nInjected: b")
        with TaskManager(":memory:") as q:
            self.assertEqual(q.engines(), [])
            with self.assertRaises(EngineError):
                q.submit("ollama", "test", "prompt")
            with self.assertRaises(KeyError):
                q.status("missing")

    def test_model_filtering_and_explicit_lifecycle(self):
        with fixture() as s:
            s.replies = [(200, {"data": [{"id": "test", "path": "private"}, {"id": "other"}]}, None),
                         (200, {"done": True, "done_reason": "load"}, None),
                         (200, {"done": True, "done_reason": "unload"}, None)]
            e = Engine("ollama", s.server_port, ["test"], lifecycle=True)
            with TaskManager(":memory:", [e]) as q:
                self.assertEqual(q.models("ollama"), [{"id": "test", "engine": "ollama",
                                                       "mode": "independent"}])
                self.assertEqual(q.load("ollama", "test")["action"], "load")
                self.assertEqual(q.unload("ollama", "test")["action"], "unload")
                self.assertEqual(s.calls[-1][2]["keep_alive"], 0)
            with self.assertRaises(EngineError):
                Engine("ollama", s.server_port, ["test"]).load("test")
            self.assertEqual(len(s.calls), 3)

    def test_invalid_submissions_do_not_dispatch(self):
        with fixture() as s, TaskManager(":memory:", [Engine("llama_cpp", s.server_port, ["test"])]) as q:
            for model, prompt, timeout in [("other", "x", 5), ("test", "", 5),
                                           ("test", "x", float("nan")), ("test", "x", 0),
                                           ("test", "x", True), ("test", "x" * 65536, 5)]:
                with self.assertRaises(EngineError):
                    q.submit("llama_cpp", model, prompt, timeout)
            for messages in [[{"role": "tool", "tool_call_id": "unknown", "content": "2"}],
                             [{"role": "user", "content": [{"image_url": "file:///blocked"}]}]]:
                with self.assertRaises(EngineError):
                    q.submit("llama_cpp", "test", "", messages=messages)
            self.assertEqual(s.calls, [])

    def test_queue_result_reopen_and_event_sanitization(self):
        with TemporaryDirectory() as folder, fixture() as s:
            path = Path(folder) / "tasks.sqlite"
            s.replies = [(200, chat(), None)]
            with TaskManager(path, [Engine("llama_cpp", s.server_port, ["test"], "fixture")]) as q:
                with self.assertRaisesRegex(ValueError, "already_owned"):
                    TaskManager(path)
                job = q.submit("llama_cpp", "test", "sensitive prompt")
                self.assertEqual(wait(q, job)["result"], "accepted")
                self.assertEqual(s.calls[0][:2], ("/v1/chat/completions", "Bearer fixture"))
                self.assertNotIn("sensitive", str(q.logs(job["task_id"])))
            self.assertNotIn(b"sensitive", path.read_bytes())
            with TaskManager(path) as q:
                self.assertEqual(q.result(job["task_id"])["status"], "succeeded")
                self.assertEqual([r["status"] for r in q.logs(job["task_id"])],
                                 ["queued", "running", "succeeded"])

    def test_interrupted_jobs_are_not_replayed(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "jobs.sqlite"
            TaskManager(path).close()
            db = sqlite3.connect(path)
            with db:
                for state in ("queued", "running"):
                    db.execute("INSERT INTO cluster_tasks(task_id,status) VALUES(?,?)", (state, state))
            db.close()
            with TaskManager(path) as q:
                for old in ("queued", "running"):
                    self.assertEqual(q.result(old)["error"], "interrupted")
                    self.assertEqual(q.logs(old)[0]["status"], "failed")

    def test_engine_errors_are_bounded_no_redirect_or_tool_execution(self):
        with fixture() as s, TaskManager(":memory:", [Engine("llama_cpp", s.server_port, ["test"])]) as q:
            failures = [
                (302, {}, "http_302"), (500, b"private failure", "http_500"),
                (200, b"x" * (MAX_RESPONSE + 1), "response_too_large"),
                (200, b"<html>", "invalid_response"), (200, chat(None, [CALL]), "invalid_tool_calls"),
                (200, {"choices": [{"finish_reason": "length"}]}, "incomplete_response"),
            ]
            for status, body, expected in failures:
                s.replies.append((status, body, None))
                job = q.submit("llama_cpp", "test", "prompt")
                self.assertEqual(wait(q, job)["error"], expected)
                self.assertNotIn("private", str(q.logs(job["task_id"])))
            self.assertEqual(len(s.calls), len(failures))

    def test_structured_calls_and_tool_results(self):
        for kind in ("llama_cpp", "ollama", "strata"):
            with self.subTest(kind=kind), fixture() as s:
                with TaskManager(":memory:", [Engine(kind, s.server_port, ["test"])]) as q:
                    first, second = chat(None, [CALL]), chat("2")
                    if kind == "strata":
                        first = {"status": "completed", "output": [
                            {"type": "function_call", "call_id": CALL["id"], **CALL["function"]}]}
                        second = {"status": "completed", "output": [
                            {"type": "reasoning", "text": "private"},
                            {"type": "message", "role": "assistant",
                             "content": [{"type": "output_text", "text": "2"}]}]}
                    s.replies = [(200, first, None), (200, second, None)]
                    job = q.submit(kind, "test", "sum", tools=TOOLS)
                    calls = wait(q, job)["tool_calls"]
                    self.assertEqual(calls, [CALL])
                    history = [{"role": "user", "content": "sum"},
                               {"role": "assistant", "content": "", "tool_calls": calls},
                               {"role": "tool", "tool_call_id": CALL["id"], "content": "2"}]
                    job = q.submit(kind, "test", "", messages=history, tools=TOOLS)
                    self.assertEqual(wait(q, job)["result"], "2")
                    if kind == "strata":
                        self.assertEqual(s.calls[1][0], "/v1/responses")
                        self.assertEqual(s.calls[1][2]["input"][-1]["type"], "function_call_output")
                    else:
                        self.assertEqual(s.calls[1][2]["messages"], history)

    def test_timeout_cancel_and_next_request(self):
        with fixture() as s, TaskManager(":memory:", [Engine("llama_cpp", s.server_port, ["test"])]) as q:
            blocker = Event()
            s.replies = [(200, chat(), blocker), (200, chat(), blocker), (200, chat(), None)]
            try:
                running = q.submit("llama_cpp", "test", "running")
                self.assertTrue(s.entered.wait(2))
                pending = q.submit("llama_cpp", "test", "pending")
                self.assertEqual(q.cancel(pending["task_id"])["status"], "canceled")
                self.assertEqual(q.cancel(running["task_id"])["status"], "canceled")
                timed = q.submit("llama_cpp", "test", "timeout", timeout=0.35)
                self.assertEqual(wait(q, timed)["status"], "timed_out")
                next_job = q.submit("llama_cpp", "test", "after")
                self.assertEqual(wait(q, next_job)["result"], "accepted")
                self.assertEqual(q.cancel(next_job["task_id"])["status"], "succeeded")
                self.assertEqual(len(s.calls), 3)
            finally:
                blocker.set()

    def test_parallel_is_explicit_per_engine(self):
        with fixture() as slow, fixture() as fast:
            blocker = Event()
            slow.replies = [(200, chat(), blocker)]
            fast.replies = [(200, chat(), None)]
            engines = [Engine("ollama", slow.server_port, ["one"]), Engine("llama_cpp", fast.server_port, ["two"])]
            with TaskManager(":memory:", engines, parallel=True) as q:
                try:
                    first = q.submit("ollama", "one", "pending")
                    self.assertTrue(slow.entered.wait(2))
                    second = q.submit("llama_cpp", "two", "next")
                    self.assertEqual(wait(q, second)["result"], "accepted")
                    self.assertEqual(q.status(first["task_id"])["status"], "running")
                finally:
                    blocker.set()
