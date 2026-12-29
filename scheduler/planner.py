"""Bounded planner for a small trusted cluster. No hardware side effects."""
from fractions import Fraction
from itertools import combinations
from typing import Iterable

from .types import Candidate, Request


def _network_s(c: Candidate, req: Request, joint: bool):
    if c.link == "local":
        return 0.0
    payload_bits = 8 * req.transfer_bytes_per_token * req.output_tokens
    calls = req.output_tokens if joint else 1
    return calls * c.rtt_ms / 1000 + payload_bits / c.bandwidth_bps


def _rank(req, nodes, seconds, spare):
    if req.policy == "capacity":
        return (-spare, seconds)
    if req.policy == "stability":
        # TCP goodput gives no packet-loss measurement. Prefer complete evidence.
        unknown = sum(c.loss is None and c.link != "local" for c in nodes)
        return (unknown, sum(c.loss or 0 for c in nodes), sum(c.jitter_ms for c in nodes), seconds)
    if req.policy == "power":
        return (sum(c.watts for c in nodes) * seconds, seconds)
    return (seconds,)


def _eligible(req, candidates, joint):
    # A second route to a UUID cannot supply a second memory pool.
    per_node = {}
    for c in candidates:
        if not (c.online and c.compatible and c.thermal_ok) or c.engine != req.engine:
            continue
        if c.link == "wan" and (joint or not req.allow_wan):
            continue
        if joint and not c.rpc or req.policy == "power" and c.watts is None:
            continue
        if c.available_bytes <= req.buffer_bytes or c.loss == 1:
            continue
        if req.manual and c.node_id not in req.manual:
            continue
        spare = c.available_bytes - req.buffer_bytes
        if not joint and spare < req.weights_bytes + req.kv_bytes:
            continue
        seconds = req.output_tokens / c.tokens_s + _network_s(c, req, joint)
        rank = (_rank(req, [c], seconds, spare), -c.bandwidth_bps, c.link)
        if c.node_id not in per_node or rank < per_node[c.node_id][0]:
            per_node[c.node_id] = (rank, c)
    if req.manual and set(req.manual) != set(per_node):
        return []
    return [per_node[uid][1] for uid in sorted(per_node)]


def _split(req: Request, group):
    """Water-fill by measured throughput with an exact per-device byte cap."""
    total = req.weights_bytes + req.kv_bytes
    caps = [c.available_bytes - req.buffer_bytes for c in group]
    if sum(caps) < total or total < len(group):
        return None
    weights = [Fraction(str(req.manual[c.node_id] if req.manual else c.tokens_s)) for c in group]
    sizes = [0] * len(group)
    free = list(range(len(group)))
    remaining = total
    while free:
        weight = sum(weights[i] for i in free)
        shares = {i: remaining * weights[i] / weight for i in free}
        capped = [i for i in free if shares[i] > caps[i]]
        if not capped:
            for i in free:
                sizes[i] = int(shares[i])
            residues = sorted(free, key=lambda i: shares[i] - sizes[i], reverse=True)
            for i in residues[:total - sum(sizes)]:
                sizes[i] += 1
            return sizes if min(sizes) > 0 else None
        if req.manual:
            return None
        for i in capped:
            sizes[i] = caps[i]
            remaining -= caps[i]
            free.remove(i)
    return None


def _evaluate(req, group):
    sizes = _split(req, group)
    if sizes is None:
        return None
    joint = len(group) > 1
    total = sum(sizes)
    # Conservative serial layer cost, plus measured traffic. Loading and
    # prefill must be measured separately before dispatch.
    compute_s = req.output_tokens * sum(n / total / c.tokens_s for c, n in zip(group, sizes))
    network_s = sum(_network_s(c, req, joint) for c in group)
    spare = sum(c.available_bytes - req.buffer_bytes for c in group) - total
    allocations = [
        {"node_id": c.node_id, "link": c.link, "fraction": n / total,
         "required_bytes": n + req.buffer_bytes}
        for c, n in zip(group, sizes)
    ]
    if req.manual:
        reason = "Operator ratios fit approved devices"
    elif joint:
        reason = "Joint mode requested" if req.mode == "joint" else "One device cannot fit this workload"
    else:
        reason = "Fits one device; avoids cross-device computation"
    seconds = compute_s + network_s
    return _rank(req, group, seconds, spare), {
        "mode": "joint" if joint else "independent", "engine": req.engine,
        "reason": (f"{reason}. Policy {req.policy}, estimated generation {compute_s:.4g}s "
                   f"plus link {network_s:.4g}s, spare {spare} bytes."),
        "estimated_s": seconds, "allocations": allocations,
    }


def plan(request: Request, candidates: Iterable[Candidate]) -> dict:
    """Prefer a feasible single device unless the operator explicitly requests a split."""
    choices = []
    for c in candidates:
        if len(choices) >= 128:
            raise ValueError("too many candidate links")
        choices.append(c)
    manual_count = len(request.manual or {})
    if request.mode != "joint" and manual_count <= 1:
        singles = [_evaluate(request, [c]) for c in _eligible(request, choices, False)]
        if singles:
            return min(singles, key=lambda option: option[0])[1]
    if request.engine == "llama_cpp" and request.mode != "independent" and manual_count != 1:
        nodes = _eligible(request, choices, True)
        if len(nodes) > 8:
            raise ValueError("narrow joint placement to eight nodes")
        for size in range(manual_count or 2, len(nodes) + 1):
            options = [_evaluate(request, group) for group in combinations(nodes, size)]
            feasible = [option for option in options if option is not None]
            if feasible:
                return min(feasible, key=lambda option: option[0])[1]
    if request.policy == "power" and not any(c.watts for c in choices if c.engine == request.engine):
        raise ValueError("power policy requires measured watts")
    raise ValueError("no feasible placement with the supplied engine, constraints and measurements")
