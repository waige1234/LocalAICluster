"""Opt-in local CPU demo. No model-produced code, paths or commands are executed."""

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time

from engines import Engine
from engines.llama_cpp import ROOT, server
from scripts.fetch_runtime import MODEL_HASH
from task_manager import TaskManager

SOURCES = {
    "add": b"def total(a, b):\n    return a + b\n",
    "subtract": b"def total(a, b):\n    return a - b\n",
    "multiply": b"def total(a, b):\n    return a * b\n",
}
CHECKS = b"""
for a, b, expected in [(3, 2, 5), (-4, 7, 3), (0, 0, 0), (10, -2, 8)]:
    if total(a, b) != expected:
        raise SystemExit(10)
"""
PROMPT = ("Repair total(a, b). It must add two numbers. Call set_operation with "
          "operation add. Report the test result.")


def schema(**fields):
    return {"type": "object", "additionalProperties": False, "required": list(fields),
            "properties": {k: {"type": "string", "enum": list(v)} for k, v in fields.items()}}


CALL = schema(tool=["set_operation"], operation=SOURCES)
REPORT = schema(status=["passed", "failed"])
TOOL = {"type": "function", "function": {"name": "set_operation",
        "description": "Set the operator in total(a,b).", "parameters": schema(operation=SOURCES)}}


class DemoEngine(Engine):
    """Fixed host-owned grammar for two separate chat turns, or an optional native probe."""

    def prepare(self, model, messages, tools, timeout):
        payload, names = super().prepare(model, messages, tools, timeout)
        if tools:
            payload.update(tool_choice="required", max_tokens=128)
        else:
            spec = CALL if len(messages) == 1 else REPORT
            payload.update(response_format={"type": "json_object", "schema": spec}, max_tokens=48)
        return payload, names


def strict_decode(text, spec):
    def unique(pairs):
        if len(dict(pairs)) != len(pairs):
            raise ValueError("duplicate_key")
        return dict(pairs)
    try:
        data = json.loads(text, object_pairs_hook=unique)
    except (TypeError, ValueError, RecursionError):
        raise ValueError("invalid_json") from None
    if (not isinstance(data, dict) or set(data) != set(spec["required"])
            or any(value not in spec["properties"][key]["enum"] for key, value in data.items())):
        raise ValueError("forbidden_argument")
    return data


def run_checks(path):
    source = path.read_bytes()
    if source not in SOURCES.values():
        raise ValueError("unexpected_source")
    compile(source, "total.py", "exec")
    outcome = subprocess.run([sys.executable, "-I", "-B", "-S", "-"], input=source + CHECKS,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             cwd=path.parent, timeout=10, check=False)
    if outcome.returncode not in (0, 10):
        raise RuntimeError("test_runner_failed")
    return outcome.returncode == 0


def apply_call(project, text):
    args = strict_decode(text, CALL)
    path = project / "total.py"
    if path.is_symlink() or path.read_bytes() != SOURCES["subtract"]:
        raise ValueError("unexpected_baseline")
    path.write_bytes(SOURCES[args["operation"]])
    return "passed" if run_checks(path) else "failed"


def ask(queue, prompt, **options):
    task = queue.submit("llama_cpp", "smol", prompt, timeout=60, **options)
    deadline = time.monotonic() + 65
    while time.monotonic() < deadline:
        result = queue.result(task["task_id"])
        if result["status"] not in ("queued", "running"):
            return result
        time.sleep(0.1)
    queue.cancel(task["task_id"])
    raise TimeoutError("queue_deadline")


def completed(job):
    if job["status"] != "succeeded":
        raise RuntimeError(job["error"] or "inference_failed")
    return job["result"]


def exercise(project, queue, probe_native=False):
    path = project / "total.py"
    with path.open("xb") as initial:
        initial.write(SOURCES["subtract"])
    if run_checks(path):
        raise RuntimeError("invalid_baseline")
    native = "not_requested"
    if probe_native:
        trial = ask(queue, PROMPT, tools=[TOOL])
        # Never use a partial or unvalidated response. This probe does not execute anything.
        native = trial["error"] or ("call_received" if trial["tool_calls"] else "no_call")
    call = completed(ask(queue, PROMPT))
    actual = apply_call(project, call)
    history = [{"role": "user", "content": PROMPT}, {"role": "assistant", "content": call}]
    answer = completed(ask(queue, "Tool result: " + actual + ". Return the exact test status.",
                           messages=history))
    report = strict_decode(answer, REPORT)["status"]
    return {"mode": "schema_constrained_chat", "native_probe": native,
            "baseline": "failed", "tool": "set_operation", "source_changed": path.read_bytes() != SOURCES["subtract"],
            "compiled": True, "tests": actual, "report_matches": report == actual}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--probe-native", action="store_true",
                     help="Also request native tool_calls once, without executing them")
    options = cli.parse_args()
    with (ROOT / "smol.gguf").open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != MODEL_HASH:
            raise ValueError("unexpected_model")
    with tempfile.TemporaryDirectory(dir=ROOT) as temp:
        work = Path(temp)
        with server("local", work / "demo.log", cpu=True, threads=2,
                    verbosity=1, context=1024) as (port, key, _, _):
            adapter = DemoEngine("llama_cpp", port, ["smol"], api_key=key)
            with TaskManager(work / "jobs.sqlite", [adapter]) as queue:
                result = exercise(work, queue, options.probe_native)
    print(json.dumps(result, sort_keys=True))
    return int(result["tests"] != "passed" or not result["report_matches"])


if __name__ == "__main__":
    sys.exit(main())
