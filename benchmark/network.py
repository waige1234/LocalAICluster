"""Bounded hardware acceptance via the same controller as the authenticated dashboard."""
import argparse
import getpass
import json
from pathlib import Path
import tempfile

from api.control import Control
from benchmark.run import PROMPT


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("probe", "independent", "joint"))
    parser.add_argument("--routes", nargs="+", choices=("usb", "phone-lan", "phone-wan",
                                                       "laptop-lan", "laptop-wan"), required=True)
    parser.add_argument("--approve-smol", action="store_true")
    parser.add_argument("--allow-wan", action="store_true")
    parser.add_argument("--allow-wan-joint", action="store_true")
    parser.add_argument("--repeat", type=int, choices=(1, 3), default=1)
    args = parser.parse_args()
    wan = any(name.endswith("-wan") for name in args.routes)
    if args.mode != "probe" and not args.approve_smol:
        parser.error("Explicit --approve-smol required for inference")
    if wan and not args.allow_wan or args.allow_wan_joint and not wan:
        parser.error("Check private overlay consent")
    if args.mode == "joint" and wan and not args.allow_wan_joint:
        parser.error("Explicit --allow-wan-joint required for this test")
    settings = dict(automatic=False, usb="usb" in args.routes, wan=wan, wide=args.allow_wan_joint)
    if settings["usb"]:
        settings["phone"] = True
    for route in sorted(set(args.routes) - {"usb"}):
        address = getpass.getpass(route + " IPv4 (hidden): ").strip()
        if not address:
            parser.error("Address required")
        settings[route.split("-")[0]] = True
        settings[route.replace("-", "_")] = address
    with tempfile.TemporaryDirectory() as tmp:
        control = Control(Path(tmp), mesh=True)
        try:
            for _ in range(args.repeat):
                row = control.network_task(args.mode, approved=True, prompt=PROMPT, tokens=8, **settings)
                output = row.pop("text", "")
                ok = bool(row.get("links")) and not row.get("offline")
                if args.mode != "probe":
                    ok = ok and "paris" in output.lower()
                print(json.dumps(dict(row, passed=ok), ensure_ascii=False))
                if not ok:
                    return 1
        except Exception as error:
            print("Check failed:", type(error).__name__)
            return 1
        finally:
            control.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
