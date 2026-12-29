"""WAN is disabled by default and never forwards a raw llama.cpp service."""
from transport.security import LanSSH, RPC_PORT


class WanSSH(LanSSH):
    kind = "wan"

    def __init__(self, registry, route, token, *, ssh, enabled=False):
        if enabled is not True:
            raise PermissionError("WAN forwarding requires operator opt-in")
        super().__init__(registry, route, token, ssh=ssh)

    def _validate_route(self):
        if RPC_PORT in self.route.services:
            raise PermissionError("WAN joint inference is disabled")
