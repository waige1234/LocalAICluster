# Architecture

Target design. See STATUS for implemented scope.

### Integrated network jobs

The authenticated local dashboard exposes two additional operator methods when launched with `--mesh`. They are absent from the MCP tool list. No job runs on startup. The dispatcher serializes with the other sample controls. It reads protected Windows identity material, loads a password-encrypted temporary client key into TLS and removes the temporary file. Each connection validates a full certificate digest and validity period before application traffic. Android keeps its TLS signing key in Android Keystore. Version code 5 uses a P-256 identity with the system TLS stack. The APK update signer is separate from the node certificate. The phone and Windows pins remain separate from the registry. A stable UUID derived from each pin deduplicates links.

After pairing, the gateway listens on the selected LAN interface and the supported Tailscale address when available. An authenticated probe exchanges a capability echo and eight bytes of IPv4 address hints with current providers. The host stores validated addresses under DPAPI with the certificate digest. A hint cannot enroll a device. Both independent and joint tasks prefer local routes and can fall back to a direct or relayed private connection. Manual benchmark routes stay isolated from remembered settings. Android uses a separate loopback TLS endpoint for USB. Control requests sample headroom and exchange a bounded test block. An independent request permits a single known model digest, bounded input and response frames, and no tool execution. The first request seeds the local model cache. A joint request bridges one fixed loopback RPC worker. A single worker slot prevents concurrent network jobs per node. Windows uses a shared memory-limited Job Object. Android uses a foreground-service process with a PSS guard. Old local USB ports remain trusted-device surfaces.

The host compares live routes and budgets for the pinned sample, then runs remote-only decoding or starts a fresh CUDA service with local RPC bridges. Only typed placement data is collected from the server log stream. A graph meter and model allocations verify every participant. The host reopens channels for each operation and retries whole generations at most twice. No output is streamed to the user until validation. See [policy and limitations](MESH.md).

Three-device comparisons use one local CUDA process. The first local RPC route leads to the paired Windows app. The second goes through a device-scoped ADB forward to the foreground Android worker. Direct peer collectives remain disabled. Separate short-lived IPv4 loopback meters parse only fixed command headers, count completed graph requests and bytes in each direction, and forward payloads without recording them. They add overhead. Remote ordinals in buffer names are local to each server, so resolve both endpoints before attributing memory. Dashboard summaries exclude incomplete and short runs. A foreground notification alone cannot establish liveness.

Windows Capacity.cs and the Android Budget.kt policy size the CPU process locally at launch. Free RAM, commit headroom, thermal state and CPU availability have platform-specific meanings. A recommendation never grants access or changes a running model. These controls do not negotiate cluster capacity or alter the upstream RPC memory query. The scheduler must not assume all system memory is available to a worker.

The [Windows x64 node](WINDOWS_NODE.md) is a standalone WinForms client with a bundled ggml CPU worker. Identity.cs handles user-bound key storage and peer validation, Link.cs owns encrypted network sessions, Worker.cs supervises a bounded native process, and Main.cs controls the user interface. The desktop presents the existing laptop benchmark endpoint on loopback. The Windows peer pin is independent of the Python registry. It grants no dashboard or task-queue permissions.

The laptop benchmark passes optional bounded CUDA weights to the pinned layer splitter. Speed comparisons use observed assignments and RPC graph operations. The dashboard reads a fixed set of validated summary files, including weighted laptop runs. It receives no completion text, identity codes or live connection capability from these files.

- Python core owns stable node UUIDs, configuration, events and connection state. Hardware probes distinguish physical and shared memory. Windows and Android are initial targets.
- Transport adapters own USB forwards and encrypted LAN or opt-in WAN tunnels. Pairing and revocation belong to the control plane. RPC data stays on loopback at both endpoints.
- Only a compatible pinned llama.cpp runtime may split one GGUF. Ollama and Strata are independent inference providers. Model metadata and measured links inform the scheduler. Tasks use bounded inputs and durable SQLite state.
- FastAPI and stdio MCP share a restricted service layer. Vue and uni-app expose explicit actions. Model outputs confer no command permissions. No external tools are executed by inference providers.
- benchmark collects load time, first output, throughput, placement evidence and resource samples. Detailed logs remain private.

The Windows launcher sanitizes engine environment overrides, restricts fan-out to one peer and uses an ephemeral loopback HTTP API key. Test reports separate process readiness from streamed time to first content.

USB transport owns a single approved ADB mapping. A monitored phone shell worker enforces duration, thermal and memory preconditions. Only the host reads the GGUF during split runs.

The transport layer pairs one UUID with multiple expiring links. Forwarding requires a trusted operator route. Reverse invitation grants one temporary forward only and refuses command sessions. WAN independent services need explicit activation.

An ARM64 Kotlin service runs the JNI worker in a dedicated foreground process with a visible notification, resource checks and deadline. The UTS bridge and native test wrapper share the same AAR implementation.

The planner evaluates memory and engine feasibility first, then scores measured links. Plans are advisory and confer no execution capability.

Explicit allowlists and credential-bearing local clients sit behind a single SQLite queue owner. The optional demo tool dispatches only a validated operation enum into a fresh owned project.

Discovery returns private, expiring hints only, never routes. The Android app proof reuses the authorized USB transport without pushing a command-line worker.

The local API and SDK bind to one operation allowlist. Stdio trusts the parent. The web interface adds local host and origin checks, a session credential and a request-size limit. The mcp directory is a launcher directory without a package initializer to avoid shadowing the SDK.

HTTP-only lifecycle and registration routes require explicit process flags. A host-specific USB UUID and existing ADB authorization gate each run. Stdio cannot pair a new peer or switch a model. The private preview package uses the reviewed source tree, CPU runtime, local Vue runtime and notices. No hardware profile, task or model is included.
