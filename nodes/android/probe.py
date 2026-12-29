"""Explicit USB smoke test. No automatic model download or Wi-Fi connection."""

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

from . import PRIVATE, UsbError, UsbTransport, session


def check(device: UsbTransport, model: Path) -> dict:
    original = device._mappings()
    report = {"timestamp": datetime.now(timezone.utc).isoformat()}
    with session(device) as phone:
        report["initial"] = phone.resources()
        report["transfers"] = [phone.transfer() for _ in range(3)]
        report["standalone"] = phone.standalone(model)
        with phone.rpc() as first, device.forward(device.approved_port) as second:
            if first == second:
                raise UsbError("Forwarding port collision")
            try:
                device._run("forward", "--no-rebind", f"tcp:{first}", f"tcp:{device.approved_port}")
            except UsbError:
                if (device.serial, f"tcp:{first}", f"tcp:{device.approved_port}") not in device._mappings():
                    raise UsbError("Original forward disappeared") from None
                report["conflict_rejected"] = True
            else:
                raise UsbError("ADB did not reject a duplicate mapping")
            report["rpc_connected"] = True
            report["rpc_idle"] = phone.worker_usage()
        report["final"] = phone.resources()
    if device._mappings() != original:
        raise UsbError("Forwarding table changed")
    report["cleanup_verified"] = True
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--serial", help="authorized USB device when more than one is present")
    parser.add_argument("--model", type=Path, required=True, help="trusted small GGUF")
    args = parser.parse_args()
    report = check(UsbTransport.discover(args.serial), args.model)
    output = PRIVATE / "reports" / "android-usb.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(report, indent=2)
    output.write_text(payload + "\n", encoding="utf-8")
    print(payload)
