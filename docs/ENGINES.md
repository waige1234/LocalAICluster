# Local engine adapters and jobs

Configure a trusted local port and exact model IDs explicitly in the owning Python process. No backend is discovered or started automatically. Approve each engine and model for the current task. Confirm that the local service has no cloud routing, remote aliases, or forwarding before submitting private data. Ports, bearer credentials, DB files, prompts and outputs stay private.

| Adapter | Index | Non-streaming inference | Lifecycle |
|---|---|---|---|
| [llama.cpp](https://github.com/ggml-org/llama.cpp/blob/7b923e60af99239b876f33c192b736623ab573cf/tools/server/README.md) | GET /v1/models | POST /v1/chat/completions | externally managed server |
| [Ollama](https://docs.ollama.com/api/openai-compatibility) | GET /v1/models | POST /v1/chat/completions | explicit [generate](https://docs.ollama.com/api/generate) load/unload |
| [Strata](https://github.com/Niko1221/Strata/blob/main/docs/DETAILS.md) | GET /v1/models | POST /v1/responses | externally managed server |

These paths cover independent requests only. Consult the server's own version and model template for actual tool support. No network requests occur on import. A filtered index lists IDs shared between the server and the allowlist. A listing alone doesn't verify load state. API keys must be supplied by trusted configuration, never from a task argument.

```python
from engines import Engine
from task_manager import TaskManager

engine = Engine("llama_cpp", approved_port, [approved_alias], api_key=local_key)
with TaskManager(private_database, [engine]) as queue:
    visible = queue.models("llama_cpp")
    # Keep the owner running during execution. Closing cancels pending work.
```

Use `queue.submit(engine, model, prompt, timeout=60)` and poll `queue.status(task_id)`, `queue.result(task_id)` and `queue.logs(task_id)`. The timeout covers execution after dispatch. Only a trusted host may enable `parallel=True` to dedicate one worker per engine. The default serializes all jobs. An idle queue with an explicitly lifecycle-enabled Ollama engine may issue `queue.load` / `queue.unload`. Verify resident memory separately.

Optional `tools` use Chat Completions function definitions. Submit complete prior `messages` including the assistant tool calls and matching tool outputs. Pass an empty prompt to submit that history unchanged. Returned calls contain untrusted JSON argument strings. The adapter checks their shape and declared function names. A separate authorized caller must validate each schema, authorize each action, and supply any output. There is no shell, automatic execution, retry, or recursive forwarding here.

Requests and normalized results are capped at 64 KiB each, raw replies at 512 KiB, output budgets at 256 tokens, timeouts at 600 seconds, and waiting jobs at 32. HTTP redirects and proxy routing are disabled. Cancellation interrupts local reads. An external service can continue computing. The SQLite owner persists metadata, results and sanitized state changes. Pending request bodies and keys stay in memory. Do not publish this database. A second owner fails closed. Interrupted work becomes failed without replay.

Run `python -B -m unittest discover -s tests -p "test_engines.py" -v`. Nine local HTTP fixture tests passed on Windows with Python 3.12.3. A first run exposed delayed cancellation during blocked reads. Bounded receive intervals fixed it. Coverage includes restart ownership, timeout, cancellation, independent parallel dispatch, tool result round trips, malformed responses, redaction, filtering, redirects and simulated lifecycle acknowledgments. Live Ollama and Strata checks were skipped pending separate authorization. See the project status for any independently verified live engine checks.
