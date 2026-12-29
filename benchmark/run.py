"""Run matched local and single-peer inference with redacted result reports."""
import argparse
from collections import Counter
from contextlib import contextmanager
import hashlib
import http.client
import json
from pathlib import Path
import re
import subprocess
import time

import psutil

from engines.llama_cpp import LOCAL, ROOT, child, free_port, server
from scripts.fetch_runtime import MODEL_HASH

REPORTS = ROOT / "reports"
PROMPT = "The capital of France is"


def completion(port, key, tokens=16):
    if type(tokens) is not int or tokens not in (4, 16):
        raise ValueError("Expected 4 or 16 benchmark tokens")
    payload = dict(prompt=PROMPT, temperature=0, seed=42, n_predict=tokens,
                   cache_prompt=False, stream=True, ignore_eos=True)
    conn = http.client.HTTPConnection(LOCAL, port, timeout=25)
    first = last = None
    output = ""
    start = time.perf_counter()
    try:
        conn.request("POST", "/completion", json.dumps(payload),
                     {"Authorization": "Bearer " + key, "Content-Type": "application/json"})
        response = conn.getresponse()
        if response.status != 200:
            raise RuntimeError(f"Completion HTTP {response.status}")
        for line in response:
            if not line.startswith(b"data: ") or line.strip().endswith(b"[DONE]"):
                continue
            event = json.loads(line[6:])
            if event.get("content"):
                first = first or time.perf_counter()
                output += event["content"]
            if event.get("stop"):
                last = event
                break
    finally:
        conn.close()
    if not first or not last or "paris" not in output.lower():
        raise RuntimeError("Expected a completed Paris response")
    timing = last["timings"]
    if timing["predicted_n"] != tokens:
        raise RuntimeError("Incomplete decode")
    return {"ttft_ms": (first - start) * 1000, "seconds": time.perf_counter() - start,
            "prefill_tps": timing["prompt_per_second"], "decode_tps": timing["predicted_per_second"],
            "tokens": timing["predicted_n"], "correct": True,
            "output_digest": hashlib.sha256(output.encode()).hexdigest()}


def evidence(log):
    assignments = re.findall(r"layer\s+\d+ assigned to device (\w+)", log)
    def allocated(kind):
        matches = re.findall(rf"(\S+) {kind} buffer size\s*=\s*([\d.]+) MiB", log)
        return {name.split("[")[0]: float(size) for name, size in matches}

    return dict(layers=dict(Counter(assignments)),
                weights_mib=allocated("model"), kv_mib=allocated("KV"), compute_mib=allocated("compute"),
                remote_graphs=len(re.findall(r"GRAPH_COMPUTE|GRAPH_RECOMPUTE", log)))


@contextmanager
def worker(peer, usb_device=None):
    if peer == "local":
        yield None, None
    elif peer == "usb":
        from nodes.android import UsbTransport, session
        with session(usb_device or UsbTransport.discover()) as phone, phone.rpc() as port:
            yield port, phone
    elif peer == "laptop":
        yield 50062, None
    else:
        port = free_port()
        with child([ROOT / "cpu/bin/ggml-rpc-server.exe", "-H", LOCAL, "-p", str(port),
                    "-t", "3"], REPORTS / "loopback-worker.log") as process:
            time.sleep(0.5)
            if process.poll() is not None:
                raise RuntimeError("Cannot start loopback worker")
            yield port, None


def gpu_sample():
    try:
        value = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
            timeout=3, text=True, stderr=subprocess.DEVNULL)
        return int(value.splitlines()[0])
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def run(peer, mode, cpu, quiet=False, usb_device=None, gpu_parts=None):
    if gpu_parts is not None:
        if peer != "laptop" or mode != "joint" or cpu:
            raise ValueError("Custom GPU split requires laptop joint mode")
        if type(gpu_parts) is not int or not 1 <= gpu_parts <= 30:
            raise ValueError("Expected 1..30 GPU parts")
    name = f"{'cpu' if cpu else 'cuda'}-{peer}-{mode}"
    if gpu_parts is not None:
        name += f"-{gpu_parts}to1"
    log = REPORTS / (name + ".log")
    result = dict(mode=mode, peer=peer, cpu=cpu, model_sha256=MODEL_HASH,
                  gpu_system_mib_before=gpu_sample())
    if mode == "joint" and not cpu:
        result["requested_split"] = [gpu_parts or 1, 1]
    with worker(peer, usb_device) as (port, phone):
        with server(mode, log, port=port, cpu=cpu, verbosity=5,
                    gpu_parts=gpu_parts) as (api, key, load, pid):
            result["startup_s"] = load
            result["trials"] = [completion(api, key) for _ in range(3)]
            result["host_rss_bytes"] = psutil.Process(pid).memory_info().rss
            result["gpu_system_mib_loaded"] = gpu_sample()
            if phone:
                result["phone"] = phone.worker_usage()
    result.update(evidence(log.read_text(errors="replace")))
    (REPORTS / (name + ".json")).write_text(json.dumps(result, indent=2))
    if not quiet:
        print(name, result["layers"], result["weights_mib"], result["remote_graphs"],
          [round(t["decode_tps"], 1) for t in result["trials"]], flush=True)
    if peer != "local" and (not result["remote_graphs"] or not result["layers"].get("RPC0")):
        raise RuntimeError("No remote layer and compute proof")
    if mode == "joint" and not result["layers"].get("CPU" if cpu else "CUDA0"):
        raise RuntimeError("No local layer assignment")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("peer", choices=["local", "loopback", "usb", "laptop"])
    parser.add_argument("--cpu", action="store_true")
    parser.add_argument("--mode", choices=["default", "remote", "joint"])
    parser.add_argument("--gpu-parts", type=int, choices=range(1, 31), metavar="N",
                        help="Laptop joint mode only. Request N CUDA parts per RPC part (1..30).")
    args = parser.parse_args()
    if args.gpu_parts is not None and (args.peer != "laptop" or args.mode != "joint" or args.cpu):
        parser.error("--gpu-parts requires laptop --mode joint with CUDA")
    with (ROOT / "smol.gguf").open("rb") as model:
        if hashlib.file_digest(model, "sha256").hexdigest() != MODEL_HASH:
            raise ValueError("Check the sample model digest")
    for scenario in (["local"] if args.peer == "local" else
                     [args.mode] if args.mode else ["remote", "default", "joint"]):
        run(args.peer, scenario, args.cpu, gpu_parts=args.gpu_parts)
