"""Explicit, bounded TCP goodput and latency probes on one trusted Android USB device."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import statistics
import struct
import subprocess
import tempfile
import time

from nodes.android import session
from transport.lan import benchmark_transport
from transport.security import PROBE_PORT
from transport.usb import UsbError, UsbTransport, _loopback_only

NDK = "27.2.12479018"


def _verify(binary: Path):
    if not 64 <= binary.stat().st_size <= 2 * 1024 * 1024:
        raise ValueError("invalid probe size")
    data = binary.read_bytes()
    if data[:6] != b"\x7fELF\x02\x01" or struct.unpack_from("<HH", data, 16) != (2, 183):
        raise ValueError("expected a static ARM64 ELF executable")
    offset = struct.unpack_from("<Q", data, 32)[0]
    stride, count = struct.unpack_from("<HH", data, 54)
    if stride != 56 or not count or offset + count * stride > len(data):
        raise ValueError("invalid ELF headers")
    kinds = {struct.unpack_from("<I", data, offset + i * stride)[0] for i in range(count)}
    if 1 not in kinds or kinds.intersection({2, 3}):
        raise ValueError("dynamic executables not allowed")
    for pos in range(offset, offset + count * stride, stride):
        if struct.unpack_from("<I", data, pos)[0] == 7 and struct.unpack_from("<Q", data, pos+48)[0] < 64:
            raise ValueError("ARM64 TLS must be aligned to 64 bytes")


def _compile(sdk: Path, binary: Path):
    tools = sdk / "ndk" / NDK / "toolchains" / "llvm" / "prebuilt"
    host = "windows-x86_64" if os.name == "nt" else "linux-x86_64"
    compiler = tools / host / "bin" / ("clang++.exe" if os.name == "nt" else "clang++")
    if not compiler.is_file():
        raise FileNotFoundError("missing pinned Android NDK toolchain")
    result = subprocess.run([
        str(compiler.resolve()), "--target=aarch64-linux-android29", "-Os", "-static", "-Wl,-z,max-page-size=16384",
        "-nostdlib++", "-fno-rtti", "-fno-exceptions", "-Wall", "-Wextra", "-Werror", "-s",
        str(Path(__file__).with_name("echo.cpp")), "-o", str(binary),
    ], capture_output=True, stdin=subprocess.DEVNULL, timeout=60)
    if result.returncode:
        raise RuntimeError("NDK failed to build the static echo probe")
    _verify(binary)


def _trial(phone):
    phone.resources()
    phone._shell("rm -f stdout")
    with ThreadPoolExecutor(max_workers=1) as pool:
        worker = pool.submit(phone._shell, "timeout -k 1 16 ./probe >stdout", timeout=20)
        for _ in range(20):
            time.sleep(0.05)
            if worker.done():
                raise UsbError("echo responder exited before readiness")
            if phone._shell("[ ! -s stdout ] || cat stdout") == "READY":
                break
        else:
            raise UsbError("no echo responder readiness signal")
        result = benchmark_transport(phone.device)
        worker.result(timeout=5)
        return result


def measure(sdk: Path, repeats: int = 3):
    if type(repeats) is not int or not 1 <= repeats <= 5:
        raise ValueError("choose between one and five trials")
    device = UsbTransport.discover(port=PROBE_PORT)
    if not _loopback_only(5037):
        raise UsbError("ADB must be loopback-only")
    api = device._run("shell", "-T", "getprop ro.build.version.sdk")
    if not api.isdecimal() or int(api) < 29:
        raise UsbError("Android API 29 or newer required for the static probe")
    before = device._mappings()
    if any(row[0] == device.serial and row[-1] == f"tcp:{PROBE_PORT}" for row in before):
        raise UsbError("the selected probe port already has an ADB mapping")
    with tempfile.TemporaryDirectory(prefix="lac-usb-") as temp:
        binary = Path(temp) / "probe"
        _compile(sdk, binary)
        with session(device) as phone:
            start = phone.resources()["thermal_status"]
            phone._stage(binary, "probe")
            phone._shell("chmod 700 probe")
            trials = [_trial(phone) for _ in range(repeats)]
            end = phone.resources()["thermal_status"]
    if device._mappings() != before:
        raise UsbError("forward table changed; inspect mappings before continuing")
    keys = ("rtt_ms", "jitter_ms", "upload_bps", "download_bps")
    return {
        "trials": trials, "median": {k: statistics.median(t[k] for t in trials) for k in keys},
        "thermal_start": start, "thermal_end": end, "mappings_restored": True,
        "scratch_removed": True,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sdk", type=Path, default=os.environ.get("ANDROID_HOME")
                        or os.environ.get("ANDROID_SDK_ROOT"))
    parser.add_argument("--repeats", type=int, default=3)
    args = parser.parse_args()
    if not args.sdk:
        parser.error("provide --sdk or set ANDROID_HOME")
    print(json.dumps(measure(args.sdk, args.repeats), indent=2))
