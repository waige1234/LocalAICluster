# External components

No runtime binaries, SDKs or model weights are included in this repository.

- [llama.cpp](https://github.com/ggml-org/llama.cpp/blob/7b923e60af99239b876f33c192b736623ab573cf/LICENSE), v1.2.0, MIT. Retain the upstream copyright and license when distributing compiled portions. Review bundled dependency licenses separately.
- [SmolLM2 135M Instruct GGUF](https://huggingface.co/bartowski/SmolLM2-135M-Instruct-GGUF/tree/09816acd5d99df7be770d85ea30822623dab342c), Apache-2.0 per model card. Test separately. Redistribution requires applicable license, notices, attribution and change notices.
- CUDA, Microsoft toolchains, Android SDK/NDK, HBuilderX and host inference services are external prerequisites where applicable. Use locally under vendor terms. No redistribution approval is implied.

Review dependencies and bundled runtimes of each artifact before release. The project MIT grant applies to original code.

### Local Windows node preview

The optional Tailscale client is installed separately by the operator and is not bundled. See [Tailscale downloads](https://tailscale.com/download).

The local executable embeds the pinned ggml CPU RPC server and a fixed-task llama.cpp decoder, built statically with MSVC. Its software notices include the project license, upstream MIT notice and Mozilla Foundation notice from llamafile sgemm. The isolated source copy disables multi-peer communication setup, removes local paths from assertion text and omits an unsupported MSVC compiler option. No model or .NET redistributable is embedded. Review all static components and signing before public distribution.

### Python and web dependencies

The exact Python environment is in requirements.txt. Installed package metadata was checked for each dependency. No Python wheels are bundled.

- MIT family (preserve notices where required) — annotated-doc, annotated-types, anyio, attrs, cffi (MIT-0), FastAPI, h11, httpx-sse, jsonschema and its specifications, MCP Python SDK, Pydantic and its core and settings, PyJWT, referencing, rpds-py, typing-inspection and Vue 3.5.22.
- BSD-3-Clause (preserve notices and non-endorsement terms) — Click, httpcore, httpx, idna, psutil, pycparser, python-dotenv, sse-starlette, Starlette and Uvicorn. Cryptography offers BSD-3-Clause or Apache-2.0.
- Apache-2.0 — opentelemetry-api and python-multipart. Preserve applicable notices, attribution and license. PSF terms apply to pywin32 and typing_extensions.
- Certifi is MPL-2.0. AsyncSSH uses EPL-2.0 or GPL-2.0-or-later. Keep them as separate upstream installs. Check corresponding source and notice obligations before redistributing them or modified files.
- [Vue license](https://github.com/vuejs/core/blob/v3.5.22/LICENSE). Keep its copyright and permission notice with any runtime copy. See the dashboard lockfile for the exact dependency tree.
