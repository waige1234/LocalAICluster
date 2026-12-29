"""Read only aggregate fields from the fixed local benchmark profiles."""
import json
import math
from statistics import median
from scripts.fetch_runtime import MODEL_HASH


def summaries(directory):
    rows = []
    for host in ("cuda", "cpu"):
        for link in ("local", "usb", "laptop"):
            profiles = [("local", None)] if link == "local" else [
                ("remote", None), ("default", None), ("joint", None)]
            if host == "cuda" and link == "laptop":
                profiles.extend(("joint", n) for n in range(1, 31))
            for mode, parts in profiles:
                suffix = "" if parts is None else f"-{parts}to1"
                file = directory / f"{host}-{link}-{mode}{suffix}.json"
                try:
                    if not file.is_file() or file.stat().st_size > 65536:
                        continue
                    raw = json.loads(file.read_bytes())
                    if raw["model_sha256"] != MODEL_HASH or raw["mode"] != mode or raw["peer"] != link:
                        continue
                    if parts is not None and raw.get("requested_split") != [parts, 1]:
                        continue
                    trials = raw["trials"]
                    if len(trials) != 3 or not all(t["correct"] is True and t["tokens"] == 16 for t in trials):
                        continue
                    data = {k: median(t[k] for t in trials) for k in ("ttft_ms", "decode_tps", "seconds")}
                    if not all(type(v) in (float, int) and math.isfinite(v) and v > 0 for v in data.values()):
                        continue
                    remote = raw["layers"].get("RPC0", 0)
                    local = raw["layers"].get("CPU" if host == "cpu" else "CUDA0", 0)
                    if any(type(n) is not int or n < 0 for n in (local, remote)) or local+remote != 31:
                        continue
                    if link != "local" and (not remote or not raw["remote_graphs"]):
                        continue
                    if mode == "joint" and not local:
                        continue
                    if parts is not None:
                        data["gpu_parts"] = parts
                    rows.append(dict(host=host, link=link, mode=mode, local=local, remote=remote,
                                     measured=file.stat().st_mtime, **data))
                except (OSError, TypeError, ValueError, AttributeError, KeyError, RecursionError, OverflowError):
                    continue
    return sorted(rows, key=lambda row: row["seconds"])


def usb_sample(directory):
    file = directory / "usb-tcp.json"
    try:
        if not file.is_file() or file.stat().st_size > 65536:
            return None
        raw = json.loads(file.read_bytes())
        if len(raw["trials"]) != 3 or not all(t["link"] == "usb" for t in raw["trials"]):
            return None
        data = {k: median(t[k] for t in raw["trials"])
                for k in ("rtt_ms", "jitter_ms", "upload_bps", "download_bps")}
        if not all(type(v) in (float, int) and math.isfinite(v) and v >= 0 for v in data.values()):
            return None
        return dict(data, measured=file.stat().st_mtime)
    except (OSError, TypeError, ValueError, KeyError, RecursionError, OverflowError):
        return None
