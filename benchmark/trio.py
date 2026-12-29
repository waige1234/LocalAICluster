"""Matched CPU-node comparisons with a paired desktop and user-started Android app."""
import argparse
from contextlib import ExitStack
import hashlib
import json
import re
import statistics
import time

import psutil

from benchmark.rpc_meter import observe, probe
from benchmark.run import REPORTS, completion, evidence, gpu_sample
from engines.llama_cpp import ROOT, server
from nodes.android import _CHECK, _resources
from scripts.fetch_runtime import MODEL_HASH
from transport.usb import UsbTransport

PACKAGE = "org.localaicluster.worker.standby"
LAPTOP = 50062


def check_laptop():
    for conn in psutil.net_connections(kind="tcp4"):
        if conn.laddr == ("127.0.0.1", LAPTOP) and conn.status == "LISTEN" and conn.pid:
            if psutil.Process(conn.pid).name().lower() == "localaicluster-node.exe":
                return
    raise RuntimeError("Connect the paired Windows node before testing")


def foreground(phone):
    state = phone._run("shell", "dumpsys", "activity", "services", PACKAGE)
    return "isForeground=true" in state and "NodeService" in state and PACKAGE in state


def allocation(log, ports):
    result = evidence(log)
    names = {f"RPC{i}": link for i, link in enumerate(ports)}
    names["CUDA0"] = "gpu"
    for i, port in enumerate(ports.values()):
        if f"using device RPC{i} (127.0.0.1:{port})" not in log:
            raise RuntimeError("Unexpected remote device ordering")
    layers = result["layers"]
    if set(layers) != set(names) or sum(layers.values()) != 31:
        raise RuntimeError("Missing placement on a requested device")
    result["layers"] = {names[k]: v for k, v in layers.items()}
    # Buffer names use per-server ordinal zero on both single-CPU peers.
    for tag, field in (("model", "weights_mib"), ("KV", "kv_mib"), ("compute", "compute_mib")):
        values = {"gpu": result[field].get("CUDA0", 0)}
        for link, port in ports.items():
            match = re.search(rf"RPC\d+\[127\.0\.0\.1:{port}\] {tag} buffer size\s*=\s*([\d.]+) MiB", log)
            values[link] = float(match[1]) if match else 0
        if tag == "model" and not all(values.values()):
            raise RuntimeError("Missing per-device weights")
        result[field] = values
    return result


def run(profile, phone=None, parts=None, tokens=16, repeats=3):
    if tokens not in (4, 16) or repeats not in (1, 3):
        raise ValueError("Unsupported sample size")
    if profile not in ("local", "laptop", "phone", "trio"):
        raise ValueError("Unsupported profile")
    laptop = profile in ("laptop", "trio")
    usb = profile in ("phone", "trio")
    if usb != (phone is not None) or (parts is not None and
            (profile != "trio" or type(parts) is not int or not 1 <= parts <= 28)):
        raise ValueError("Unexpected node or ratio")
    if laptop:
        check_laptop()
    with (ROOT / "smol.gguf").open("rb") as model:
        if hashlib.file_digest(model, "sha256").hexdigest() != MODEL_HASH:
            raise ValueError("Check sample weights")
    if usb and not foreground(phone):
        raise RuntimeError("No user-started standby APK service")
    REPORTS.mkdir(exist_ok=True, parents=True)
    name = f"compare-{profile}-{parts or 'default'}-{time.time_ns()}"
    log = REPORTS / (name + ".log")
    record = dict(app="standby" if usb else None, tokens=tokens, repeats=repeats, profile=profile, gpu_parts=parts, model_sha256=MODEL_HASH,
                  gpu_system_mib_before=gpu_sample())
    with ExitStack() as stack:
        targets = {}
        if laptop:
            targets["laptop"] = LAPTOP
        if usb:
            record["phone_before"] = _resources(phone._run("shell", "-T", _CHECK))
            targets["phone"] = stack.enter_context(phone.forward(50052))
        for label, target in targets.items():
            try:
                probe(target)
            except (OSError, ValueError) as exc:
                raise RuntimeError(f"{label} failed the live RPC check. Check standby status.") from exc
        links = {k: stack.enter_context(observe(v)) for k, v in targets.items()}
        ports = {k: p for k, (p, _) in links.items()}
        mode = "trio" if len(ports) == 2 else ("default" if ports else "local")
        port = tuple(ports.values()) if mode == "trio" else next(iter(ports.values()), None)
        print("Starting", profile, parts or "default", flush=True)
        with server(mode, log, port=port, verbosity=5, gpu_parts=parts) as (api, key, load, pid):
            record["startup_s"] = load
            trials = []
            for _ in range(repeats):
                before = {k: m.graphs for k, (_, m) in links.items()}
                trial = completion(api, key, tokens)
                trial["graphs"] = {k: m.graphs - before[k] for k, (_, m) in links.items()}
                if any(v <= 0 for v in trial["graphs"].values()):
                    raise RuntimeError("Missing per-peer compute during generation")
                trials.append(trial)
                print("Completed", len(trials), trial["graphs"], round(trial["decode_tps"], 2), flush=True)
                partial = dict(record, trials=trials, complete=False)
                (REPORTS / (name + ".partial")).write_text(json.dumps(partial))
            record["trials"] = trials
            record["host_rss_bytes"] = psutil.Process(pid).memory_info().rss
            record["gpu_system_mib_loaded"] = gpu_sample()
            if usb:
                record["phone_loaded"] = _resources(phone._run("shell", "-T", _CHECK))
                mem = phone._run("shell", "dumpsys", "meminfo", PACKAGE + ":lac_worker")
                pss = re.search(r"TOTAL PSS:\s*(\d+)", mem)
                if pss:
                    record["phone_pss_kib"] = int(pss[1])
    record.update(allocation(log.read_text(errors="replace"), ports))
    record["links"] = {k: m.summary() for k, (_, m) in links.items()}
    if sum(x["graphs"] for x in record["links"].values()) != record["remote_graphs"]:
        raise RuntimeError("Graph log and meter counts differ")
    record["complete"] = True
    (REPORTS / (name + ".json")).write_text(json.dumps(record, indent=2))
    (REPORTS / (name + ".partial")).unlink(missing_ok=True)
    print(record["layers"], record["links"], round(load, 2),
          [round(t["decode_tps"], 2) for t in trials],
          "TTFT ms", round(statistics.median(t["ttft_ms"] for t in trials), 1), flush=True)
    return record


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("profiles", nargs="+", choices=("local", "laptop", "phone", "trio", "weighted"))
    parser.add_argument("--wait", action="store_true", help="Wait for a user-started phone service")
    parser.add_argument("--gpu-parts", type=int, default=8, choices=range(1, 29), metavar="N")
    parser.add_argument("--tokens", type=int, choices=(4, 16), default=16)
    parser.add_argument("--repeats", type=int, choices=(1, 3), default=3)
    args = parser.parse_args()
    phone = None
    for profile in args.profiles:
        usb = profile in ("phone", "trio", "weighted")
        if usb and phone is None:
            phone = UsbTransport.discover()
            if args.wait:
                deadline = time.monotonic() + 150
                while not foreground(phone):
                    if time.monotonic() > deadline:
                        raise TimeoutError("Phone service did not start")
                    time.sleep(1)
                time.sleep(1)
        if profile == "weighted":
            run("trio", phone, args.gpu_parts, args.tokens, args.repeats)
        else:
            run(profile, phone if usb else None, tokens=args.tokens, repeats=args.repeats)
