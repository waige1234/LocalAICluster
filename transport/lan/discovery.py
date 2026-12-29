"""Opt-in one-shot IPv4 DNS-SD for already approved LocalAICluster UUIDs.

No listener, service publishing, authentication or dialing on import. This module
accepts a deliberately small legacy-unicast mDNS response profile only.
"""
from dataclasses import dataclass, field
from ipaddress import IPv4Address
import secrets
import socket
from struct import Struct, pack, unpack_from
from time import monotonic

from core import canonical_id
from transport.security.ssh import _PRIVATE

SERVICE = "_localaicluster._tcp.local."
_LABELS = tuple(SERVICE[:-1].encode("ascii").split(b"."))
_MDNS = ("224.0.0.251", 5353)
_LOCAL = "127.0.0.1"
_SSH_PORTS = (22, 50063)
_HEADER = Struct("!6H")
_RR = Struct("!HHIH")
_PTR, _TXT, _SRV, _A = 12, 16, 33, 1


@dataclass(frozen=True)
class Hint:
    """Untrusted, short-lived evidence. This object cannot create a route."""
    node_id: str
    address: str = field(repr=False)
    ssh_port: int
    expires_at: float


def _wire(labels):
    return b"".join(bytes([len(label)]) + label for label in labels) + b"\0"


_QUESTION = _wire(_LABELS) + pack("!HH", _PTR, 1)


def _address(value, loopback=False):
    addr = IPv4Address(value)
    if str(addr) != value or not any(addr in block for block in _PRIVATE):
        if not loopback or value != _LOCAL:
            raise ValueError("a private IPv4 interface is required")
    return addr


def _query():
    return _HEADER.pack(secrets.randbelow(65535) + 1, 0, 1, 0, 0, 0) + _QUESTION


def make_reply(query: bytes, node_id: str, address: str, ssh_port: int = 22) -> bytes:
    """Encode a single project reply for an authorized responder. No network I/O."""
    if len(query) < 2 or query[2:] != _HEADER.pack(0, 0, 1, 0, 0, 0)[2:] + _QUESTION:
        raise ValueError("unknown question")
    if type(ssh_port) is not int or ssh_port not in _SSH_PORTS:
        raise ValueError("unsupported control port")
    uid = canonical_id(node_id).encode("ascii")
    label = b"lac-" + uid.replace(b"-", b"")
    instance = _wire((label,) + _LABELS)
    host = _wire((label, b"local"))
    records = [
        (_wire(_LABELS), _PTR, instance),
        (instance, _SRV, pack("!HHH", 0, 0, ssh_port) + host),
        (instance, _TXT, b"\x03v=1\x27id=" + uid),
        (host, _A, _address(address, loopback=True).packed),
    ]
    answer = query[:2] + _HEADER.pack(0, 0x8400, 1, 1, 0, 3)[2:] + _QUESTION
    return answer + b"".join(name + _RR.pack(kind, 1, 10, len(data)) + data
                            for name, kind, data in records)


def _name(data, start):
    # Only backward pointers, at most 16 hops and 255 expanded wire bytes.
    labels = []
    pos, end, length, jumps = start, None, 1, 0
    while pos < len(data):
        n = data[pos]
        if n == 0:
            return tuple(labels), end or pos + 1
        if n & 0xC0 == 0xC0 and pos + 1 < len(data):
            pointer = (n & 63) * 256 + data[pos + 1]
            if not _HEADER.size <= pointer < pos or jumps >= 16:
                raise ValueError("invalid DNS compression")
            end = end or pos + 2
            pos = pointer
            jumps += 1
        else:
            length += 1 + n
            if n > 63 or length > 255 or pos + 1 + n > len(data):
                raise ValueError("invalid DNS label")
            labels.append(data[pos + 1:pos + n + 1].lower())
            pos += n + 1
    raise ValueError("missing DNS name terminator")


def _parse(data, query, source, approved):
    if not _HEADER.size <= len(data) <= 512 or data[:2] != query[:2]:
        raise ValueError("invalid size or stale transaction")
    _, flags, questions, answers, ns, additional = _HEADER.unpack_from(data)
    if (flags, questions, answers, ns, additional) != (0x8400, 1, 1, 0, 3):
        raise ValueError("expected one complete authoritative reply")
    pos = _HEADER.size + len(_QUESTION)
    if data[_HEADER.size:pos] != _QUESTION:
        raise ValueError("unknown service")
    records = {}
    lifetime = 10
    for index in range(4):
        owner, pos = _name(data, pos)
        if pos + _RR.size > len(data):
            raise ValueError("short DNS record")
        kind, cls, ttl, size = _RR.unpack_from(data, pos)
        pos += _RR.size
        if (kind in records or kind not in {_PTR, _SRV, _TXT, _A} or cls != 1 or ttl == 0
                or index == 0 and kind != _PTR or pos + size > len(data)):
            raise ValueError("conflicting or unsupported DNS record")
        records[kind] = (owner, pos, data[pos:pos + size])
        lifetime = min(lifetime, ttl)
        pos += size
    if pos != len(data):
        raise ValueError("trailing data")
    _, _, txt = records[_TXT]
    if not txt.startswith(b"\x03v=1\x27id=") or len(txt) != 44:
        raise ValueError("invalid project TXT profile")
    uid = canonical_id(txt[8:].decode("ascii"))
    if uid not in approved:
        raise ValueError("unapproved UUID")
    label = b"lac-" + uid.replace("-", "").encode("ascii")
    instance = (label,) + _LABELS
    host = (label, b"local")
    ptr_owner, ptr_pos, ptr = records[_PTR]
    if ptr_owner != _LABELS or _name(data, ptr_pos) != (instance, ptr_pos + len(ptr)):
        raise ValueError("mismatched service instance")
    srv_owner, _, srv = records[_SRV]
    if (srv_owner != instance or records[_TXT][0] != instance or len(srv) < 6
            or srv[:4] != bytes(4) or srv[6:].lower() != _wire(host)):
        raise ValueError("invalid service target")
    port = unpack_from("!H", srv, 4)[0]
    owner, _, value = records[_A]
    if port not in _SSH_PORTS or owner != host or value != source.packed:
        raise ValueError("unauthorized endpoint")
    return Hint(uid, str(source), port, monotonic() + lifetime)


def _exchange(interface, destination, approved, timeout):
    local_test = interface == _LOCAL
    if (local_test and destination[0] != _LOCAL) or (not local_test and destination != _MDNS):
        raise ValueError("unknown discovery endpoint")
    addr = _address(interface, loopback=local_test)
    query = _query()
    by_id = {}
    conflicts = set()
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.bind((str(addr), 0))
        if sock.getsockname()[1] == _MDNS[1]:
            raise OSError("ephemeral port required")
        if not local_test:
            sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, addr.packed)
            sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 1)
        sock.sendto(query, destination)
        deadline = monotonic() + timeout
        for _ in range(64):
            left = deadline - monotonic()
            if left <= 0:
                break
            sock.settimeout(left)
            try:
                packet, (ip, port) = sock.recvfrom(513)
            except TimeoutError:
                break
            except OSError as exc:
                if getattr(exc, "winerror", None) == 10040:  # oversized UDP datagram
                    continue
                raise
            if port != destination[1] or local_test and ip != _LOCAL:
                continue
            try:
                hint = _parse(packet, query, _address(ip, local_test), approved)
            except ValueError:
                continue
            old = by_id.get(hint.node_id)
            if old and (old.address, old.ssh_port) != (hint.address, hint.ssh_port):
                conflicts.add(hint.node_id)
            by_id[hint.node_id] = hint
    return [hint for uid, hint in sorted(by_id.items())
            if uid not in conflicts and hint.expires_at > monotonic()]


def discover(interface: str, approved_ids, *, enabled: bool = False, timeout: float = 2) -> list[Hint]:
    """Send exactly one private-interface query. An operator must opt in each time."""
    if enabled is not True:
        raise PermissionError("discovery requires explicit operator opt-in")
    _address(interface)
    if type(timeout) not in (int, float) or not 0.05 <= timeout <= 3:
        raise ValueError("invalid discovery timeout")
    if not isinstance(approved_ids, (list, set, tuple, frozenset)) or not 1 <= len(approved_ids) <= 64:
        raise ValueError("approved UUIDs required")
    approved = {canonical_id(uid) for uid in approved_ids}
    return _exchange(interface, _MDNS, approved, timeout)
