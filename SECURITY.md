# Security

Use trusted, single-user machines only. [Upstream RPC warning](https://github.com/ggml-org/llama.cpp/blob/7b923e60af99239b876f33c192b736623ab573cf/tools/rpc/README.md) applies even inside a tunnel. A local process may reach a loopback socket. Never forward it to a wildcard listener. Pair only your authorized devices and revoke access after use. No public network by default.

Report issues privately to the maintainer through GitHub private vulnerability reporting where enabled. Do not post credentials, prompts, device identifiers or live endpoints in public issues. Stop affected nodes before investigation.
