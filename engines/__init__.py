"""Explicit local engine adapters. Importing this package performs no I/O."""

from typing import Protocol

from model_manager import allowlist, catalogue
from . import ollama
from .chat import prepare, parse
from .http import EngineError, check_timeout, request


class EngineAdapter(Protocol):
    name: str

    def describe(self) -> dict: ...
    def models(self, timeout=5) -> list[dict]: ...
    def chat(self, model, messages, *, tools=None, timeout=60, cancel=None) -> dict: ...
    def load(self, model) -> dict: ...
    def unload(self, model) -> dict: ...


class Engine:
    def __init__(self, name, port, models, api_key=None, *, lifecycle=False):
        if name not in ("llama_cpp", "ollama", "strata"):
            raise EngineError("engine_not_allowed")
        if type(port) is not int or not 1 <= port <= 65535:
            raise EngineError("invalid_port")
        if api_key is not None and (not isinstance(api_key, str) or not 1 <= len(api_key) <= 4096
                                    or not api_key.isascii() or not api_key.isprintable()
                                    or any(c.isspace() for c in api_key)):
            raise EngineError("invalid_authorization")
        if type(lifecycle) is not bool or (lifecycle and name != "ollama"):
            raise EngineError("unsupported_lifecycle")
        self.name = name
        self._port = port
        self._key = api_key
        self._allowed = allowlist(models)
        self._lifecycle = lifecycle
        self._path = "/v1/responses" if name == "strata" else "/v1/chat/completions"

    def describe(self):
        return {"engine": self.name, "mode": "independent", "endpoint": self._path,
                "tools": "model_dependent_unverified", "lifecycle": self._lifecycle}

    def _check(self, model):
        if not isinstance(model, str) or model not in self._allowed:
            raise EngineError("model_not_allowed")

    def models(self, timeout=5):
        data = request(self._port, self._key, "/v1/models", None, timeout, None)
        return catalogue(self.name, self._allowed, data)

    def _change(self, model, load):
        self._check(model)
        if not self._lifecycle:
            raise EngineError("unsupported_lifecycle")
        path, payload = ollama.lifecycle(model, load)
        data = request(self._port, self._key, path, payload, 60, None)
        if data.get("done") is not True or data.get("done_reason") != ("load" if load else "unload"):
            raise EngineError("lifecycle_unconfirmed")
        return {"engine": self.name, "model": model, "action": data["done_reason"]}

    def load(self, model):
        return self._change(model, True)

    def unload(self, model):
        return self._change(model, False)

    def prepare(self, model, messages, tools, timeout):
        self._check(model)
        check_timeout(timeout)
        return prepare(self.name, model, messages, tools)

    def run(self, prepared, timeout, cancel):
        payload, names = prepared
        self._check(payload["model"])
        data = request(self._port, self._key, self._path, payload, timeout, cancel)
        return parse(self.name, data, names)

    def chat(self, model, messages, *, tools=None, timeout=60, cancel=None):
        return self.run(self.prepare(model, messages, tools, timeout), timeout, cancel)
