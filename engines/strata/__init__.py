"""Stateless Responses conversions for a user-configured Strata instance."""


def responses_payload(messages, tools):
    items = []
    for item in messages:
        if item["role"] == "tool":
            items.append({"type": "function_call_output", "call_id": item["tool_call_id"],
                          "output": item["content"]})
        else:
            if item.get("content"):
                items.append({"role": item["role"], "content": item["content"]})
            for call in item.get("tool_calls", []):
                items.append({"type": "function_call", "call_id": call["id"], **call["function"]})
    payload = {"input": items, "max_output_tokens": 256, "store": False}
    if tools:
        payload["tools"] = [{"type": "function", **t["function"]} for t in tools]
    return payload


def responses_result(data):
    if data.get("status") != "completed" or data.get("error"):
        raise ValueError("incomplete_response")
    calls, texts = [], []
    for item in data["output"]:
        if item["type"] == "function_call":
            calls.append({"id": item["call_id"], "type": "function",
                          "function": {"name": item["name"], "arguments": item["arguments"]}})
        elif item["type"] == "message" and item.get("role") == "assistant":
            texts.extend(c["text"] for c in item["content"] if c["type"] == "output_text")
    return "".join(texts), calls
