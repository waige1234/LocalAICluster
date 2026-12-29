"""Advisory placement only. No network, process launches or model activation."""
from .planner import plan
from .types import Candidate, Request, available_pool

__all__ = ["Candidate", "Request", "plan", "available_pool"]
