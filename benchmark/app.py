"""Verify a user-started foreground worker, without starting an Android service."""
import hashlib
import json
import time

from benchmark.rpc_meter import probe
from benchmark.run import REPORTS, completion, evidence
from engines.llama_cpp import ROOT, server
from scripts.fetch_runtime import MODEL_HASH
from transport.usb import UsbTransport


def verify():
    with (ROOT / "smol.gguf").open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != MODEL_HASH:
            raise ValueError("Unexpected test model")
    phone = UsbTransport.discover()
    for _ in range(75):
        state = phone._run("shell", "dumpsys", "activity", "services", "org.localaicluster.worker.standby")
        if "isForeground=true" in state and "NodeService" in state:
            break
        time.sleep(2)
    else:
        raise TimeoutError("No foreground service detected")
    time.sleep(1)
    path = REPORTS / "app.log"
    with phone.forward(50052) as port:
        probe(port)
        with server("joint", path, port=port, verbosity=5) as data:
            trials = [completion(*data[:2]) for _ in range(3)]
    proof = evidence(path.read_text(errors="replace"))
    if not all(proof["layers"].get(key) for key in ("CUDA0", "RPC0")) or not proof["remote_graphs"]:
        raise RuntimeError("Joint placement was not verified")
    result = dict(proof, trials=trials, foreground=True, startup_s=data[2])
    (REPORTS / "app.json").write_text(json.dumps(result, indent=2))
    print(proof, [round(t["decode_tps"], 2) for t in trials])


if __name__ == "__main__":
    verify()
