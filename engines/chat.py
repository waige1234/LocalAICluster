"""Text-only, non-streaming turns. Function requests are untrusted data."""

import json
import re

from .http import EngineError, encoded
from .strata import responses_payload, responses_result

_NAME = re.compile(r"[A-Za-z0-9_-]{1,64}")


def _functions(tools):
    if not isinstance(tools, list) or len(tools) > 16:
        raise EngineError("invalid_tools")
    names = set()
    for tool in tools:
        f = tool["function"]
        if (tool["type"] != "function" or set(tool) != {"function", "type"}
                or set(f) - {"name", "description", "parameters", "strict"}
                or not _NAME.fullmatch(f["name"]) or f["name"] in names
                or f["parameters"].get("type") != "object"):
            raise EngineError("invalid_tools")
        names.add(f["name"])
    return names


def _calls(calls, allowed):
    if not isinstance(calls, list) or len(calls) > 16:
        raise EngineError("invalid_tool_calls")
    seen = set()
    result = []
    for call in calls:
        f, cid = call["function"], call["id"]
        args = f["arguments"]
        if (call["type"] != "function" or f["name"] not in allowed
                or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", cid) or cid in seen
                or not isinstance(args, str) or not isinstance(json.loads(args), dict)):
            raise EngineError("invalid_tool_calls")
        seen.add(cid)
        result.append({"type": "function", "id": cid,
                       "function": {"name": f["name"], "arguments": args}})
    return result


def prepare(kind, model, messages, tools):
    """Validate complete turns and take a bounded, detached snapshot before queuing."""
    tools = [] if tools is None else tools
    try:
        messages, tools = json.loads(encoded([messages, tools]))
        names = _functions(tools)
        if not isinstance(messages, list) or not 1 <= len(messages) <= 64:
            raise EngineError("invalid_messages")
        pending = set()
        for msg in messages:
            role, content = msg["role"], msg.get("content")
            keys = {"role", "content"}
            if role == "tool":
                keys.add("tool_call_id")
                pending.remove(msg["tool_call_id"])
            elif pending or role not in ("system", "user", "assistant"):
                raise EngineError("invalid_messages")
            if role == "assistant" and msg.get("tool_calls"):
                keys.add("tool_calls")
                msg["tool_calls"] = _calls(msg["tool_calls"], names)
                pending = {c["id"] for c in msg["tool_calls"]}
                if content is None:
                    msg["content"] = content = ""
            if set(msg) - keys or not isinstance(content, str) or (not pending and not content.strip()):
                raise EngineError("invalid_messages")
        if pending or messages[-1]["role"] not in ("user", "tool"):
            raise EngineError("incomplete_history")
        if kind == "strata":
            payload = responses_payload(messages, tools)
        else:
            payload = {"messages": messages, "max_tokens": 256, "temperature": 0}
            if tools:
                payload["tools"] = tools
        payload.update(model=model, stream=False)
        encoded(payload)
        return payload, names
    except EngineError:
        raise
    except (ValueError, KeyError, TypeError, AttributeError, RecursionError):
        raise EngineError("invalid_request") from None


def parse(kind, data, names):
    try:
        if kind == "strata":
            text, calls = responses_result(data)
        else:
            choice = data["choices"][0]
            if choice.get("finish_reason") not in ("stop", "tool_calls"):
                raise EngineError("incomplete_response")
            message = choice["message"]
            if message["role"] != "assistant":
                raise EngineError("invalid_response")
            text = message.get("content")
            calls = message.get("tool_calls") or []
            if choice.get("finish_reason") == "tool_calls" and not calls:
                raise EngineError("invalid_tool_calls")
        calls = _calls(calls, names)
        if text is None and calls:
            text = ""
        if not isinstance(text, str) or (not text.strip() and not calls):
            raise EngineError("empty_response")
        result = {"content": text, "tool_calls": calls}
        encoded(result)
        return result
    except EngineError:
        raise
    except (KeyError, IndexError, AttributeError, TypeError, ValueError, RecursionError):
        raise EngineError("invalid_response") from None
