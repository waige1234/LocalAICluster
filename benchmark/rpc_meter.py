"""Count complete ggml RPC v12 requests per pre-authorized loopback link."""
from contextlib import contextmanager
import select
import socket
import struct
from threading import Event, Thread

from engines.llama_cpp import LOCAL


def probe(port):
    """Require a live v12 single-device reply before starting a model server."""
    if type(port) is not int or not 1024 <= port <= 65535:
        raise ValueError("Expected local worker port")
    with socket.create_connection((LOCAL, port), timeout=4) as sock, sock.makefile("rb") as stream:
        sock.sendall(struct.pack("<BQ24x", 14, 24))
        hello = stream.read(36)
        if len(hello) != 36 or struct.unpack_from("<QBB", hello) != (28, 12, 0):
            raise ValueError("Unexpected RPC version")
        sock.sendall(struct.pack("<BQ", 15, 0))
        if stream.read(12) != struct.pack("<QI", 4, 1):
            raise ValueError("Expected one worker device")


class Frames:
    """Parse request headers only. No tensor payloads are retained."""

    def __init__(self):
        self.header = bytearray()
        self.remaining = 0
        self.command = None
        self.graphs = 0

    def feed(self, data):
        pos = 0
        while pos < len(data):
            if not self.remaining:
                size = min(9 - len(self.header), len(data) - pos)
                self.header.extend(data[pos:pos + size])
                pos += size
                if len(self.header) < 9:
                    return
                self.command, self.remaining = struct.unpack("<BQ", self.header)
                self.header.clear()
            size = min(self.remaining, len(data) - pos)
            self.remaining -= size
            pos += size
            if not self.remaining and self.command in (10, 16):
                self.graphs += 1


class Meter:
    def __init__(self):
        self.graphs = self.up = self.down = 0
        self.stop = Event()

    def serve(self, listener, target):
        while not self.stop.is_set():
            try:
                client, _ = listener.accept()
            except socket.timeout:
                continue
            try:
                with client, socket.create_connection((LOCAL, target), timeout=4) as worker:
                    for sock in (client, worker):
                        sock.settimeout(4)
                        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                    self.transfer(client, worker)
            except OSError:
                # Close both ends. The benchmark must fail on broken inference.
                continue

    def transfer(self, client, worker):
        frames = Frames()
        while not self.stop.is_set():
            ready, _, _ = select.select([client, worker], [], [], 0.1)
            for source in ready:
                chunk = source.recv(262144)
                if not chunk:
                    return
                if source is client:
                    worker.sendall(chunk)
                    self.up += len(chunk)
                    before = frames.graphs
                    frames.feed(chunk)
                    self.graphs += frames.graphs - before
                else:
                    client.sendall(chunk)
                    self.down += len(chunk)

    def summary(self):
        return dict(graphs=self.graphs, sent=self.up, received=self.down)


@contextmanager
def observe(target):
    if type(target) is not int or not 1024 <= target <= 65535:
        raise ValueError("Expected local worker port")
    meter = Meter()
    with socket.socket() as listener:
        listener.bind((LOCAL, 0))
        listener.listen(4)
        listener.settimeout(0.1)
        thread = Thread(target=meter.serve, args=(listener, target), daemon=True)
        thread.start()
        try:
            yield listener.getsockname()[1], meter
        finally:
            meter.stop.set()
            thread.join(6)
            if thread.is_alive():
                raise RuntimeError("Meter did not stop")
