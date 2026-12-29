"""Short, fixed-volume TCP tests. Never expose the responder on a network."""
from concurrent.futures import ThreadPoolExecutor
import secrets
import socket
import statistics
from time import perf_counter

from core import TransportAdapter
from transport.security import PROBE_PORT

_LOOPBACK = "127.0.0.1"
_SIZE = 512 * 1024
_ROUNDS = 12
_MAGIC = b"LocalAICluster/1\n"


def _receive(sock, size):
    deadline = perf_counter() + 5
    result = bytearray()
    while len(result) < size:
        remaining = deadline - perf_counter()
        if remaining <= 0:
            raise TimeoutError("probe deadline")
        sock.settimeout(remaining)
        chunk = sock.recv(size - len(result))
        if not chunk:
            raise ConnectionError("short probe read")
        result.extend(chunk)
    sock.settimeout(5)
    return result


def _expect(sock, expected):
    if _receive(sock, len(expected)) != expected:
        raise ConnectionError("invalid probe frame")


def _server(listener):
    listener.settimeout(10)
    peer, _ = listener.accept()
    with peer:
        peer.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        _expect(peer, _MAGIC)
        peer.sendall(_MAGIC)
        for i in range(_ROUNDS):
            _expect(peer, bytes([i]))
            peer.sendall(bytes([i]))
        payload = _receive(peer, _SIZE)
        peer.sendall(b"+")
        _expect(peer, b"?")
        peer.sendall(payload)


def serve_once() -> None:
    """Run on the trusted worker before measuring its forwarded probe service."""
    with socket.socket() as listener:
        listener.bind((_LOOPBACK, PROBE_PORT))
        listener.listen(1)
        _server(listener)


def _measure(port: int) -> dict:
    payload = secrets.token_bytes(_SIZE)
    with socket.create_connection((_LOOPBACK, port), timeout=5) as peer:
        peer.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        peer.sendall(_MAGIC)
        _expect(peer, _MAGIC)
        samples = []
        for i in range(_ROUNDS):
            frame = bytes([i])
            start = perf_counter()
            peer.sendall(frame)
            _expect(peer, frame)
            samples.append((perf_counter() - start) * 1000)
        start = perf_counter()
        peer.sendall(payload)
        _expect(peer, b"+")
        upload_s = perf_counter() - start
        start = perf_counter()
        peer.sendall(b"?")
        _expect(peer, payload)
        download_s = perf_counter() - start
    return {
        "rtt_ms": statistics.median(samples),
        "jitter_ms": statistics.mean(abs(b - a) for a, b in zip(samples, samples[1:])),
        "upload_bps": int(_SIZE * 8 / upload_s),
        "download_bps": int(_SIZE * 8 / download_s),
        "rounds": len(samples), "payload_bytes": _SIZE, "loss": None,
    }


def benchmark_loopback() -> dict:
    """Real local TCP smoke test. This does not measure an external device."""
    with socket.socket() as listener:
        listener.bind((_LOOPBACK, 0))
        listener.listen(1)
        with ThreadPoolExecutor(max_workers=1) as executor:
            responder = executor.submit(_server, listener)
            metrics = _measure(listener.getsockname()[1])
            responder.result()
    return {"link": "loopback", **metrics}


def benchmark_transport(transport: TransportAdapter) -> dict:
    """Use the already approved adapter, never a caller-supplied host/port."""
    with transport.forward(PROBE_PORT) as port:
        return {"link": transport.kind, **_measure(port)}
