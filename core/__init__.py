"""Common identity and forwarding contracts. No device discovery on import."""
from typing import ContextManager, Protocol

from .registry import LINKS, Registry, canonical_id

__all__ = ["Registry", "TransportAdapter", "LINKS", "canonical_id"]


class TransportAdapter(Protocol):
    kind: str

    def forward(self, remote_port: int) -> ContextManager[int]:
        """Yield a local loopback port for an approved service, then clean up."""
        ...
