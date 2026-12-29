"""Validated inputs in bytes, seconds, milliseconds and bits per second."""
from dataclasses import KW_ONLY, dataclass
from math import isfinite

from core import LINKS, canonical_id

_ENGINES = frozenset({"llama_cpp", "ollama", "strata"})


def _size(n, minimum=0):
    if type(n) is not int or not minimum <= n <= 2**53:
        raise ValueError("invalid byte or token count")


def _metric(value, minimum=0, maximum=1e16):
    if type(value) not in (int, float) or not minimum <= value <= maximum or not isfinite(value):
        raise ValueError("invalid measurement")


def available_pool(ram_free: int, vram_free: int, *, shared: bool, reserve: int = 0) -> int:
    """Bytes for one accelerator. Never add host RAM to accelerator memory."""
    for size in (ram_free, vram_free, reserve):
        _size(size)
    if type(shared) is not bool:
        raise ValueError("unknown memory topology")
    capacity = min(ram_free, vram_free) if shared else vram_free
    return max(0, capacity - reserve)


@dataclass(frozen=True)
class Candidate:
    node_id: str
    engine: str
    link: str
    available_bytes: int
    tokens_s: float
    bandwidth_bps: float
    rtt_ms: float
    _: KW_ONLY
    online: bool = True
    compatible: bool = True
    rpc: bool = False
    thermal_ok: bool = True
    jitter_ms: float = 0.0
    loss: float | None = None
    watts: float | None = None

    def __post_init__(self):
        object.__setattr__(self, "node_id", canonical_id(self.node_id))
        if self.engine not in _ENGINES or self.link not in LINKS:
            raise ValueError("unknown engine or link")
        if any(type(b) is not bool for b in (self.online, self.compatible, self.rpc, self.thermal_ok)):
            raise ValueError("expected boolean flags")
        _size(self.available_bytes)
        _metric(self.tokens_s, 1e-9)
        _metric(self.bandwidth_bps, 0 if self.link == "local" else 1)
        _metric(self.rtt_ms)
        _metric(self.jitter_ms)
        if self.loss is not None:
            _metric(self.loss, 0, 1)
        if self.watts is not None:
            _metric(self.watts, 1e-9)


@dataclass(frozen=True)
class Request:
    engine: str
    weights_bytes: int
    _: KW_ONLY
    kv_bytes: int = 0
    buffer_bytes: int = 0
    output_tokens: int = 128
    transfer_bytes_per_token: int = 0
    policy: str = "performance"
    mode: str = "auto"
    manual: dict[str, float] | None = None
    allow_wan: bool = False

    def __post_init__(self):
        if self.engine not in _ENGINES:
            raise ValueError("unknown engine")
        if self.mode not in {"auto", "independent", "joint"}:
            raise ValueError("unknown mode")
        if self.policy not in {"performance", "capacity", "stability", "power"}:
            raise ValueError("unknown policy")
        if type(self.allow_wan) is not bool:
            raise ValueError("WAN requires explicit opt-in")
        _size(self.weights_bytes, 1)
        _size(self.output_tokens, 1)
        for n in (self.kv_bytes, self.buffer_bytes, self.transfer_bytes_per_token):
            _size(n)
        if self.manual is not None:
            if not isinstance(self.manual, dict) or not 1 <= len(self.manual) <= 8:
                raise ValueError("expected one to eight node ratios")
            normalized = {}
            for uid, weight in self.manual.items():
                _metric(weight, 1e-9)
                normalized[canonical_id(uid)] = weight
            if len(normalized) != len(self.manual):
                raise ValueError("duplicate node UUID")
            object.__setattr__(self, "manual", normalized)
