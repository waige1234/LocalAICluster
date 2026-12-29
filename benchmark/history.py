"""Read only aggregate fields from the fixed local benchmark profiles."""
import json
import math
from statistics import median
from scripts.fetch_runtime import MODEL_HASH


def _trios(directory):
    latest = {}
    for file in directory.glob("compare-trio-*.json"):
        try:
            if not file.is_file() or file.stat().st_size > 65536:
                continue
            raw = json.loads(file.read_bytes())
            parts = raw["gpu_parts"]
            if parts is not None and (type(parts) is not int or not 1 <= parts <= 28):
                continue
            if (raw["model_sha256"] != MODEL_HASH or raw["profile"] != "trio"
                    or raw["complete"] is not True or raw.get("app") != "standby"):
                continue
            trials = raw["trials"]
            peers = ("laptop", "phone")
            if len(trials) != 3 or not all(t["correct"] is True and t["tokens"] == 16
                    and all(type(t["graphs"][p]) is int and t["graphs"][p] > 0 for p in peers)
                    for t in trials):
                continue
            layers = raw["layers"]
            if (set(layers) != {"gpu", *peers} or any(type(n) is not int or n <= 0 for n in layers.values())
                    or sum(layers.values()) != 31):
                continue
            totals = [raw["links"][p]["graphs"] for p in peers]
            if (not all(type(n) is int and n >= sum(t["graphs"][p] for t in trials)
                        for p, n in zip(peers, totals)) or sum(totals) != raw["remote_graphs"]):
                continue
            data = {k: median(t[k] for t in trials) for k in ("ttft_ms", "decode_tps", "seconds")}
            if not all(type(v) in (float, int) and math.isfinite(v) and v > 0 for v in data.values()):
                continue
            when = file.stat().st_mtime
            if parts not in latest or when > latest[parts]["measured"]:
                latest[parts] = dict(host="cuda", link="trio", mode="joint" if parts else "default",
                                     gpu_parts=parts, local=layers["gpu"], remote=31-layers["gpu"],
                                     laptop=layers["laptop"], phone=layers["phone"], measured=when, **data)
        except (OSError, TypeError, ValueError, AttributeError, KeyError, RecursionError, OverflowError):
            continue
    return latest.values()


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
    rows.extend(_trios(directory))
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
