"""One bounded JSON request to a configured local service, without proxy or redirect handling."""

import http.client
import io
import json
import math
import time

MAX_REQUEST = 64 * 1024
MAX_RESPONSE = 512 * 1024


class EngineError(ValueError):
    """Only stable error codes may be persisted or returned to callers."""


def check_timeout(timeout):
    if type(timeout) not in (float, int) or not 0 < timeout <= 600 or not math.isfinite(timeout):
        raise EngineError("invalid_timeout")


def encoded(payload):
    try:
        body = json.dumps(payload, ensure_ascii=False, allow_nan=False).encode()
    except (TypeError, ValueError, RecursionError):
        raise EngineError("invalid_json") from None
    if len(body) > MAX_REQUEST:
        raise EngineError("request_too_large")
    return body


class _Reader(io.RawIOBase):
    """HTTPResponse input with bounded recv intervals, including on Windows."""

    def __init__(self, sock, check_stop):
        super().__init__()
        self._sock = sock
        self._check_stop = check_stop
        sock.settimeout(0.05)

    def makefile(self, mode):
        return io.BufferedReader(self)

    def readable(self):
        return True

    def readinto(self, buffer):
        while True:
            self._check_stop()
            try:
                return self._sock.recv_into(buffer)
            except TimeoutError:
                continue


def request(port, api_key, path, payload, timeout, cancel):
    """Bound connect and send, then check the deadline throughout the response."""
    check_timeout(timeout)
    deadline = time.monotonic() + timeout
    headers = {"Accept": "application/json", "Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = "Bearer " + api_key
    body = None if payload is None else encoded(payload)
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=min(1.0, timeout))

    def check_stop():
        if cancel is not None and cancel.is_set():
            raise EngineError("canceled")
        if time.monotonic() >= deadline:
            raise EngineError("timed_out")

    try:
        check_stop()
        conn.connect()
        check_stop()
        conn.request("GET" if body is None else "POST", path, body, headers)
        # A single request owns the socket until its response is closed.
        with http.client.HTTPResponse(_Reader(conn.sock, check_stop)) as response:
            response.begin()
            if response.status != 200:
                raise EngineError(f"http_{response.status}")
            if response.length is not None and response.length > MAX_RESPONSE:
                raise EngineError("response_too_large")
            raw = response.read(MAX_RESPONSE + 1)
            if len(raw) > MAX_RESPONSE:
                raise EngineError("response_too_large")
            if response.length:
                raise EngineError("incomplete_response")
            value = json.loads(raw.decode("utf-8"))
            if not isinstance(value, dict):
                raise EngineError("invalid_response")
            check_stop()
            return value
    except (OSError, http.client.HTTPException, ValueError, RecursionError) as exc:
        check_stop()
        if isinstance(exc, EngineError):
            raise
        if isinstance(exc, TimeoutError):
            raise EngineError("timed_out") from None
        if isinstance(exc, (ValueError, RecursionError)):
            raise EngineError("invalid_response") from None
        raise EngineError("engine_unavailable") from None
    finally:
        conn.close()
