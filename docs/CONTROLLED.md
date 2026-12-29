# Controlled code test

The optional local demo needs the pinned CPU build, verified sample GGUF and approval to run that sample. Use the project Python environment from the repository root. Nothing is downloaded by this command.

```
python -B -m scripts.controlled_demo --probe-native
```

The process checks the sample digest and starts a private loopback server with two CPU threads, one slot and a 1,024-token context. A fresh temporary folder holds a tiny test project, service log and SQLite queue. The owned child exits and the folder is removed on normal return or a handled error.

1. Host code writes a deliberately incorrect `total` function and verifies a failing baseline.
2. An optional native function-call probe runs once. It never triggers a write.
3. A queued chat request asks the model to select an operation via a fixed [llama.cpp JSON schema](https://github.com/ggml-org/llama.cpp/blob/7b923e60af99239b876f33c192b736623ab573cf/tools/server/README.md). The caller checks the function name, exact keys, duplicates and allowed values.
4. The host tool may replace only its own original source with one of three complete, hardcoded templates. No model-provided source, command or path is executed. The host compiles the exact bytes and runs four fixed cases in a child Python interpreter with isolated mode, a timeout and no shell.
5. A second queued chat turn receives the actual test result as text. The host verifies the returned status independently. A wrong repair or report fails the command. The terminal prints aggregate results only.

## Observations

On Windows x64, Python 3.12.3 and the pinned SmolLM2-135M-Instruct Q4_K_M sample, both the ordinary and `--probe-native` demo runs passed. The source changed, the baseline failed, the repaired version compiled, all four cases passed, and the second-turn report matched. Separate native tool probes using automatic and required selection both reached the 128-token limit without a usable tool call. The optional probe reported `incomplete_response`. This demonstrates a schema-constrained host tool cycle. Native function calling, unsupervised coding and other model backends remain unverified.

Run `python -B -m unittest discover -s tests -p "test_controlled.py" -v` for offline checks of the host tool, malformed or excessive arguments, unexpected source, failed verification and an inaccurate report. These tests never launch the model.
