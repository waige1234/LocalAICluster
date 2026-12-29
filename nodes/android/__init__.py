"""One-shot, non-root phone checks using a private, short-lived shell directory."""
from __future__ import annotations

import hashlib
import os
import re
import socket
import tempfile
import time
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path

from transport.usb import UsbError, UsbTransport

ROOT = Path(__file__).resolve().parents[2]
PRIVATE = ROOT / ".private"
BIN = PRIVATE / "android-build" / "bin"
_WORKDIR = re.compile(r"/data/local/tmp/lac\.[a-zA-Z0-9]{12}")
_FILES = ("llama-simple", "ggml-rpc-server", "probe", "model.gguf",
          "pid", "usage", "stdout", "stderr", "stop")
_CHECK = r"""
grep '^MemAvailable:' /proc/meminfo
dumpsys thermalservice | grep 'Thermal Status:'
dumpsys battery | grep -E '^ +temperature:'
"""
# The monitor runs *on the phone* so losing the USB connection cannot disable
# the timeout. Only signal the process whose executable matches the staged file.
_WATCH = r"""
check() {
  [ "$(readlink /proc/$pid/exe)" = "$PWD/$binary" ]
}
while kill -0 "$pid" 2>/dev/null; do
  if check; then
    grep -E '^(VmHWM|VmRSS|Threads):' /proc/$pid/status >>usage
    thermal=$(dumpsys thermalservice | awk '/Thermal Status:/{print $NF;exit}')
    echo "Thermal: $thermal" >>usage
    if [ -f stop ] || [ -z "$thermal" ] || [ "$thermal" -ge 2 ]; then
      if check; then kill -TERM "$pid"; fi
      break
    fi
  fi
  sleep 0.22
done
wait "$job"
"""


def _number(text: str, label: str) -> int:
    match = re.search(rf"(?m)^\s*{re.escape(label)}:\s*(\d+)", text)
    if not match:
        raise UsbError("Android resource measurement unavailable")
    return int(match[1])


def _resources(text: str) -> dict:
    result = {"available_kib": _number(text, "MemAvailable"),
              "thermal_status": _number(text, "Thermal Status"),
              "battery_celsius": _number(text, "temperature") / 10}
    if result["thermal_status"] >= 2 or result["available_kib"] < 1024 * 1024:
        raise UsbError("Android thermal or memory guard blocked the workload")
    return result


def _usage(text: str) -> dict:
    def maximum(name: str):
        values = re.findall(rf"(?m)^{name}:\s*(\d+)", text)
        return max(map(int, values), default=None)
    return {"sampled_peak_kib": maximum("VmHWM"), "threads": maximum("Threads"),
            "max_thermal_status": maximum("Thermal")}


@contextmanager
def session(device: UsbTransport) -> Iterator[Phone]:
    if device._run("shell", "-T", "getprop ro.product.cpu.abi") != "arm64-v8a":
        raise UsbError("This prototype requires Android arm64-v8a")
    work = device._run("shell", "-T", "umask 077; mktemp -d /data/local/tmp/lac.XXXXXXXXXXXX")
    if not _WORKDIR.fullmatch(work):
        raise UsbError("Invalid device scratch directory")
    phone = Phone(device, work)
    try:
        yield phone
    finally:
        # Only known files within the directory created by this session.
        phone._shell("rm -f " + " ".join(_FILES))
        device._run("shell", "-T", f"rmdir {work} && [ ! -e {work} ]")


class Phone:
    def __init__(self, device: UsbTransport, work: str):
        if not _WORKDIR.fullmatch(work):
            raise UsbError("Invalid device scratch directory")
        self.device = device
        self._work = work

    def _shell(self, script: str, timeout: float = 8) -> str:
        return self.device._run("shell", "-T", f"cd {self._work} || exit 1; {script}", timeout=timeout)

    def _push(self, local: Path, name: str) -> None:
        if name not in _FILES or not local.is_file():
            raise UsbError("Missing or invalid local artifact")
        self.device._run("push", "-Z", str(local.resolve()), f"{self._work}/{name}", timeout=60)

    def _stage(self, local: Path, name: str) -> None:
        self._push(local, name)
        with local.open("rb") as source:
            digest = hashlib.file_digest(source, "sha256").hexdigest()
        if self._shell(f"sha256sum {name}", timeout=30).split()[0] != digest:
            raise UsbError("Device artifact digest mismatch")
        if name in ("llama-simple", "ggml-rpc-server"):
            self._shell("chmod 700 " + name)

    def resources(self) -> dict:
        return _resources(self._shell(_CHECK))

    def transfer(self) -> dict:
        data = os.urandom(8 * 1024 * 1024)
        with tempfile.TemporaryDirectory(dir=PRIVATE) as temp:
            src, dst = Path(temp) / "src", Path(temp) / "dst"
            src.write_bytes(data)
            start = time.perf_counter()
            self._push(src, "probe")
            mid = time.perf_counter()
            self.device._run("pull", "-Z", f"{self._work}/probe", str(dst), timeout=45)
            end = time.perf_counter()
            if dst.read_bytes() != data:
                raise UsbError("USB round trip mismatch")
            return {"bytes": len(data), "push_mib_s": 8 / (mid-start),
                    "pull_mib_s": 8 / (end-mid)}

    def _run(self, rpc: bool) -> None:
        binary = "ggml-rpc-server" if rpc else "llama-simple"
        flags = (f"-H 127.0.0.1 -p {self.device.approved_port} -t 2 -d CPU" if rpc
                 else "-m model.gguf -ngl 0 -n 16 The capital of France is")
        duration = 90 if rpc else 30
        command = f"""
        rm -f pid usage stop
        binary={binary}
        timeout -k 2 {duration} sh -c 'echo $$ >pid; exec ./{binary} {flags}' >stdout 2>stderr &
        job=$!
        for i in $(seq 1 50); do [ -s pid ] && break; sleep 0.02; done
        pid=$(cat pid)
        [ -n "$pid" ] || exit 1
        """
        self._shell(command + _WATCH, timeout=duration + 10)

    def standalone(self, model: Path) -> dict:
        self.resources()
        with model.open("rb") as src:
            if src.read(4) != b"GGUF" or model.stat().st_size > 256 * 1024 * 1024:
                raise UsbError("Use a trusted GGUF of at most 256 MiB for this smoke test")
        self._stage(BIN / "llama-simple", "llama-simple")
        self._stage(model, "model.gguf")
        start = time.perf_counter()
        self._run(False)
        elapsed = time.perf_counter() - start
        text = self._shell("cat stdout")
        timing = self._shell("grep 'decoded .* tokens' stderr")
        match = re.search(r"decoded (\d+) tokens .*speed: ([\d.]+) t/s", timing)
        if not match or int(match[1]) < 1 or "Paris" not in text:
            raise UsbError("No verified decode or unexpected factual response")
        return {"wall_s": elapsed, "tokens": int(match[1]), "speed_t_s": float(match[2]),
                "contains_expected_city": True, **_usage(self._shell("cat usage"))}

    @contextmanager
    def rpc(self) -> Iterator[int]:
        self.resources()
        self._stage(BIN / "ggml-rpc-server", "ggml-rpc-server")
        with self.device.forward(self.device.approved_port) as port, ThreadPoolExecutor(1) as pool:
            worker = pool.submit(self._run, True)
            try:
                for _ in range(30):
                    time.sleep(0.15)
                    if worker.done():
                        raise UsbError("Device RPC worker failed to start")
                    log = self._shell("cat stderr stdout")
                    if (f"127.0.0.1:{self.device.approved_port}" in log
                            and "CPU" in log and "transport" in log):
                        break
                else:
                    raise UsbError("RPC startup timed out")
                with socket.create_connection(("127.0.0.1", port), timeout=3):
                    pass
                time.sleep(0.15)
                if "Accepted client connection" not in self._shell("cat stderr stdout"):
                    raise UsbError("Forwarded RPC connection not observed on device")
                yield port
                if worker.done():
                    raise UsbError("Device RPC worker exited before release")
            finally:
                self._shell("touch stop")
                try:
                    worker.result(timeout=6)
                except UsbError:
                    # SIGTERM is expected on release. Verify the executable is gone.
                    self._shell('p=$(cat pid); [ "$(readlink /proc/$p/exe)" != "$PWD/ggml-rpc-server" ]')

    def worker_usage(self) -> dict:
        return _usage(self._shell("cat usage"))
