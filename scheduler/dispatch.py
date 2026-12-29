"""Explicit sample tasks. Reconnect by replanning whole read-only generations."""
import asyncio
from contextlib import AsyncExitStack, ExitStack
import http.client
import json
import struct
import time

from benchmark.rpc_meter import observe, probe
from benchmark.trio import allocation
from engines.llama_cpp import ROOT, server
from transport import paired, mesh
from transport.usb import UsbError


def score(route):
    # Approximation for one cold decoder. Only compare authorized candidates.
    penalty = 1 + route.rtt / 60 + route.jitter / 50 + (0.5 if route.path == "relay" else 0)
    return min(16, route.threads) * min(1, route.memory / 512) / penalty


async def independent(route, ctx, prompt, tokens):
    start = time.perf_counter()
    async with asyncio.timeout(160), route.channel(ctx, 4) as (reader, writer):
        ack = await reader.readexactly(1)
        cached = ack == b"\1"
        if ack == b"\0":
            with (ROOT / "smol.gguf").open("rb") as model:
                while block := model.read(262144):
                    writer.write(block)
                    await writer.drain()
            ack = await reader.readexactly(1)
        if ack != b"\1":
            raise ConnectionError
        data = prompt.encode()
        writer.write(struct.pack(">HB", len(data), tokens) + data)
        length, = struct.unpack(">H", await reader.readexactly(2))
        if not 1 <= length <= 16384:
            raise ConnectionError
        answer = (await reader.readexactly(length)).decode(errors="replace")
        return dict(text=answer, cached=cached, seconds=round(time.perf_counter()-start, 3))


def generation(port, key, prompt, tokens):
    conn = http.client.HTTPConnection(mesh.LOCAL, port, timeout=90)
    try:
        payload = dict(prompt=prompt, temperature=0, n_predict=tokens, cache_prompt=False,
                       seed=42, stream=False)
        conn.request("POST", "/completion", json.dumps(payload),
                     {"Authorization": "Bearer " + key, "Content-Type": "application/json"})
        response = conn.getresponse()
        if response.status != 200:
            raise RuntimeError("generation failed")
        data = json.load(response)
        if not data.get("content") or data.get("truncated"):
            raise RuntimeError("empty or truncated")
        return data["content"], data["timings"]["predicted_per_second"]
    finally:
        conn.close()


def joint_task(targets, parts, prompt, tokens):
    with ExitStack() as stack:
        for port in targets.values():
            try:
                probe(port)
            except ValueError as exc:
                raise ConnectionError from exc
        links = {k: stack.enter_context(observe(port)) for k, port in targets.items()}
        ports = {k: v[0] for k, v in links.items()}
        mode = "trio" if len(ports) == 2 else "joint"
        port = tuple(ports.values()) if len(ports) == 2 else next(iter(ports.values()))
        log = []
        with server(mode, log, port=port, verbosity=5, gpu_parts=parts) as (api, key, load, _):
            before = {k: m.graphs for k, (_, m) in links.items()}
            text, speed = generation(api, key, prompt, tokens)
            graphs = {k: m.graphs - before[k] for k, (_, m) in links.items()}
            if min(graphs.values()) < 1:
                raise RuntimeError("missing peer compute")
        evidence = allocation("\n".join(log), ports)
        return dict(text=text, startup_s=round(load, 3), decode_tps=round(speed, 2),
                    layers=evidence["layers"], graphs=graphs)


async def joint(routes, ctx, prompt, tokens):
    async with AsyncExitStack() as stack:
        ports = {r.peer: await stack.enter_async_context(mesh.bridge(r, ctx)) for r in routes}
        # Avoid allocating most layers to slower CPUs or high-latency links.
        parts = max(4, min(24, round(36 / max(1, min(map(score, routes))))))
        if any(r.legacy for r in routes):
            parts = 18
        return await asyncio.to_thread(joint_task, ports, parts, prompt, tokens)


async def dispatch(mode, configs, prompt, tokens, wide):
    ctx = paired.client()
    if mode not in ("probe", "independent", "joint") or not configs:
        raise ValueError
    failures = []
    previous = {}
    for attempt in range(3):
        if attempt:
            await asyncio.sleep(1 << (attempt-1))
        try:
            with ExitStack() as stack:
                routes = []
                for name, settings in configs.items():
                    choices = list(mesh.candidates(stack, name, *settings))
                    link = None
                    if attempt == 1 and name in previous:
                        other = [r for r in choices if r.kind != previous[name]]
                        choices = [r for r in choices if r.kind == previous[name]]
                        link = await mesh.choose(ctx, other, mode == "joint", wide)
                    if link is None:
                        link = await mesh.choose(ctx, choices, mode == "joint", wide)
                    if link and not (mode == "independent" and link.legacy):
                        if len(settings) >= 4 and settings[3]:
                            lan, vpn = link.hints
                            paired.remember(name, link.expected,
                                            link.address if link.kind == "lan" else lan,
                                            link.address if link.kind == "wan" else vpn)
                        routes.append(link)
                if len({r.node_id for r in routes}) != len(routes):
                    raise PermissionError
                missing = sorted(configs.keys() - {r.peer for r in routes})
                if mode == "probe":
                    return dict(links=[r.summary() for r in routes], offline=missing)
                if not routes or (mode == "joint" and missing):
                    raise ConnectionError
                if mode == "independent":
                    routes = [max(routes, key=score)]
                    previous = {routes[0].peer: routes[0].kind}
                    result = await independent(routes[0], ctx, prompt, tokens)
                else:
                    try:
                        result = await joint(routes, ctx, prompt, tokens)
                    finally:
                        # One broken stream must not move healthy peers to a
                        # metered overlay. Re-probe all if attribution is unclear.
                        previous = {r.peer: r.kind for r in routes if len(routes) == 1 or r.interrupted}
                return dict(**result, links=[r.summary() for r in routes], offline=missing,
                            attempts=attempt+1, failures=failures)
        except PermissionError:
            raise
        except (ConnectionError, TimeoutError, EOFError, OSError, RuntimeError, UsbError) as exc:
            failures.append(type(exc).__name__)
    return dict(error="任务未完成，请检查配对、链路和运行资源", attempts=3, failures=failures)
