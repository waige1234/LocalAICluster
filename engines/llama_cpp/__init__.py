"""Bounded local runtime with up to two already secured RPC peers."""
from contextlib import contextmanager
from http.client import HTTPConnection
import os
import re
from threading import Thread
from pathlib import Path
import secrets
import socket
import subprocess
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2] / ".private"
LOCAL = "127.0.0.1"


def free_port():
    with socket.socket() as sock:
        sock.bind((LOCAL, 0))
        return sock.getsockname()[1]


def flags(mode, port, cpu=False, gpu_parts=None):
    if mode == "trio":
        if (cpu or type(port) is not tuple or len(port) != 2 or
                any(type(p) is not int or not 1024 <= p <= 65535 for p in port)
                or port[0] == port[1]):
            raise ValueError("Three-device runs require two distinct local forwards and CUDA")
        options = ["--rpc", ",".join(f"{LOCAL}:{p}" for p in port),
                   "--split-mode", "layer", "-ngl", "99", "--device", "CUDA0,RPC0,RPC1"]
        if gpu_parts is not None:
            if type(gpu_parts) is not int or not 1 <= gpu_parts <= 28:
                raise ValueError("Expected 1..28 GPU parts")
            options += ["--tensor-split", f"{gpu_parts},1,1"]
        return options
    if gpu_parts is not None and (
        mode != "joint" or cpu or type(gpu_parts) is not int or not 1 <= gpu_parts <= 30
    ):
        raise ValueError("Expected 1..30 CUDA parts per RPC part in joint mode")
    if mode == "local" and port is None:
        return ["-ngl", "0" if cpu else "99"]
    if type(port) is not int or not 1024 <= port <= 65535:
        raise ValueError("Missing or invalid local forward")
    rpc = ["--rpc", f"{LOCAL}:{port}", "--split-mode", "layer"]
    if mode == "remote":
        return rpc + ["--device", "RPC0", "-ngl", "99"]
    if mode in ("default", "joint"):
        if cpu:
            if mode == "default":
                return rpc + ["-ngl", "99"]
            # Sample GGUF has 30 transformer layers. Keep half on local CPU.
            return rpc + ["-ngl", "15"]
        return rpc + ["-ngl", "99", "--device", "CUDA0,RPC0"] + (
            ["--tensor-split", f"{gpu_parts or 1},1"] if mode == "joint" else [])
    raise ValueError("Invalid mode")


def _placement(stream, lines):
    # Drain without persisting request logs. Keep only typed placement fields.
    fields = re.compile(rb"using device RPC\d+ \(127\.0\.0\.1:\d+\)|"
                        rb"layer\s+\d+ assigned to device (?:CUDA|RPC)\d+|"
                        rb"(?:CUDA\d+|RPC\d+\[127\.0\.0\.1:\d+\]) "
                        rb"(?:model|KV|compute) buffer size\s*=\s*[\d.]+ MiB")
    with stream:
        while row := stream.readline(65536):
            item = fields.search(row)
            if item and len(lines) < 256:
                lines.append(item[0].decode("ascii"))


@contextmanager
def child(command, log):
    env = {k: v for k, v in os.environ.items()
           if not k.startswith(("LLAMA_", "GGML_", "MTMD_"))}
    env["GGML_RPC_DEBUG"] = "2"
    env["GGML_RPC_NO_COMM"] = "1"
    placement = isinstance(log, list)
    if not placement:
        log.parent.mkdir(exist_ok=True, parents=True)
    from contextlib import nullcontext
    with (nullcontext(subprocess.PIPE) if placement else log.open("wb")) as sink:
        process = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=sink,
                                   stderr=subprocess.STDOUT, env=env)
        if placement:
            pump = Thread(target=_placement, args=(process.stdout, log), daemon=True)
            pump.start()
        try:
            yield process
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=4)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=4)
            if placement:
                pump.join(5)


@contextmanager
def server(mode, logfile, *, port=None, cpu=False, threads=4, verbosity=2, context=512,
           gpu_parts=None):
    options = flags(mode, port, cpu, gpu_parts)
    binary = ROOT / ("cpu" if cpu else "windows") / "bin/llama-server.exe"
    api_port = free_port()
    auth = secrets.token_urlsafe(36)
    with tempfile.TemporaryDirectory(dir=ROOT) as work:
        key = Path(work) / "key"
        key.write_text(auth, encoding="ascii")
        command = [binary, "-m", ROOT / "smol.gguf", "--alias", "smol", "--host", LOCAL,
                   "--port", str(api_port), "--api-key-file", key, "-c", str(context), "-np", "1",
                   "-t", str(threads), "--fit", "off", "--no-ui", "--no-cache-prompt",
                   "--no-warmup", "--perf", "-lv", str(verbosity), *options]
        start = time.monotonic()
        with child(command, logfile) as process:
            while time.monotonic() - start < 60:
                if process.poll() is not None:
                    raise RuntimeError("Model server exited. Check the private log.")
                conn = HTTPConnection(LOCAL, api_port, timeout=1)
                try:
                    conn.request("GET", "/health")
                    if conn.getresponse().status == 200:
                        break
                except OSError:
                    pass
                finally:
                    conn.close()
                time.sleep(0.08)
            else:
                raise TimeoutError("Model server startup timed out")
            if process.poll() is not None:
                raise RuntimeError("Lost local model server")
            key.unlink()
            yield api_port, auth, time.monotonic() - start, process.pid
