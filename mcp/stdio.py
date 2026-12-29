"""A local stdio owner. Do not run alongside another queue owner."""
import argparse
import tempfile
from functools import wraps
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from mcp.server.fastmcp import FastMCP
from api.control import Control, TOOLS


def guarded(fn):
    @wraps(fn)
    def invoke(**params):
        try:
            return fn(**params)
        except PermissionError:
            return {"error": "not_enabled"}
        except KeyError:
            return {"error": "not_found"}
        except (TypeError, ValueError):
            return {"error": "invalid_request"}
        except Exception:
            return {"error": "operation_failed"}
    return invoke


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument("--sample", action="store_true")
    cli.add_argument("--cpu", action="store_true")
    cli.add_argument("--usb-test", action="store_true")
    cli.add_argument('--ephemeral', action='store_true')
    args = cli.parse_args()
    scratch = tempfile.TemporaryDirectory() if args.ephemeral else None
    extra = {'private': Path(scratch.name)} if scratch else {}
    control = Control(**extra, sample=args.sample, cpu=args.cpu, usb_test=args.usb_test)
    try:
        service = FastMCP("LocalAICluster", log_level="ERROR")
        for name in TOOLS:
            service.add_tool(guarded(getattr(control, name)))
        service.run(transport="stdio")
    finally:
        control.close()
        if scratch:
            scratch.cleanup()


if __name__ == "__main__":
    main()
