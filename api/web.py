"""Local-only authenticated UI and JSON facade."""
import argparse
import hmac
import json
from pathlib import Path
import secrets

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from pydantic import validate_call
from starlette.concurrency import run_in_threadpool
from starlette.middleware.trustedhost import TrustedHostMiddleware
import uvicorn

from api.control import Control, TOOLS, ROOT

UI = Path(__file__).resolve().parents[1] / "apps/dashboard"
ASSETS = {"icon.svg": "icon.svg", "app.js": "app.js", "style.css": "style.css",
          "vue.js": "node_modules/vue/dist/vue.global.prod.js"}


def error(code, status):
    return JSONResponse({"error": code}, status_code=status)


def create_app(control, key):
    if not isinstance(key, str) or len(key) < 32 or not key.isascii():
        raise ValueError("invalid_session")
    app = FastAPI(openapi_url=None, docs_url=None, redoc_url=None)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])
    calls = {n: validate_call(config={"strict": True})(getattr(control, n)) for n in (*TOOLS, "load_sample", "pair_usb", "revoke_usb")}

    if getattr(control, "mesh", False):
        for name in ("network_task", "pair_network_phone"):
            calls[name] = validate_call(config={"strict": True})(getattr(control, name))

    @app.middleware("http")
    async def restrict(request: Request, call_next):
        if request.client is None or request.client.host not in ("127.0.0.1", "::1"):
            return error("local_only", 403)
        origin = request.headers.get("origin")
        if origin and origin != "http://" + request.headers.get("host", ""):
            return error("origin_denied", 403)
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'")
        return response

    @app.get("/")
    def dashboard():
        return FileResponse(UI / "index.html")

    @app.get("/ui/{name}")
    def asset(name: str):
        if name not in ASSETS or not (UI / ASSETS[name]).is_file():
            return error("asset_missing", 404)
        return FileResponse(UI / ASSETS[name])

    @app.post("/api/{name}")
    async def invoke(name: str, request: Request):
        auth = request.headers.get("authorization", "").encode()
        if not hmac.compare_digest(auth, ("Bearer " + key).encode()):
            return error("unauthorized", 401)
        if name not in calls:
            return error("unknown_tool", 404)
        if request.headers.get("content-type", "").split(";")[0] != "application/json":
            return error("json_required", 415)
        data = bytearray()
        async for block in request.stream():
            if len(block) + len(data) > 65536:
                return error("size_limit", 413)
            data.extend(block)
        try:
            params = json.loads(data)
            if not isinstance(params, dict):
                raise TypeError
            return await run_in_threadpool(calls[name], **params)
        except PermissionError:
            return error("not_enabled", 403)
        except KeyError:
            return error("not_found", 404)
        except (TypeError, ValueError, RecursionError, OverflowError):
            return error("invalid_request", 400)
        except Exception:
            return error("operation_failed", 503)

    return app


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument("--sample", action="store_true")
    cli.add_argument("--allow-sample", action="store_true")
    cli.add_argument("--cpu", action="store_true")
    cli.add_argument("--mesh", action="store_true")
    cli.add_argument("--usb-test", action="store_true")
    cli.add_argument("--port", default=8765, type=int)
    args = cli.parse_args()
    secret = secrets.token_urlsafe(36)
    control = Control(sample=args.sample, cpu=args.cpu, usb_test=args.usb_test,
                      allow_sample=args.allow_sample, mesh=args.mesh)
    session = ROOT / "dashboard.key"
    try:
        with session.open("x", encoding="ascii") as file:
            file.write(secret)
        print("Session credential in .private/dashboard.key. Do not share it.", flush=True)
        uvicorn.run(create_app(control, secret), host="127.0.0.1", port=args.port,
                    proxy_headers=False, access_log=False, limit_concurrency=12)
    finally:
        control.close()
        if session.exists() and session.read_text("ascii") == secret:
            session.unlink()


if __name__ == "__main__":
    main()
