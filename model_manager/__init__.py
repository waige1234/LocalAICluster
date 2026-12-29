"""Local policy comes first. A server catalogue can only narrow it."""

import re


def allowlist(models):
    if not isinstance(models, (list, tuple, set, frozenset)) or not 1 <= len(models) <= 128:
        raise ValueError("invalid_models")
    for model in models:
        if (not isinstance(model, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.+:/-]{0,159}", model)
                or ".." in model or "//" in model or model.lower().endswith(("cloud", ":remote"))):
            raise ValueError("invalid_model_id")
    return frozenset(models)


def catalogue(engine, allowed, response):
    entries = response.get("data")
    if not isinstance(entries, list):
        raise ValueError("invalid_catalogue")
    ids = {item["id"] for item in entries
           if isinstance(item, dict) and isinstance(item.get("id"), str)}
    # Do not copy paths, prompts, unapproved aliases or claimed capabilities.
    return [{"id": model, "engine": engine, "mode": "independent"}
            for model in sorted(ids & allowed)]
