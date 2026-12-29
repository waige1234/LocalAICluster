"""Explicit local Ollama model lifecycle requests."""


def lifecycle(model, load):
    return "/api/generate", {"model": model, "stream": False, "keep_alive": "5m" if load else 0}
