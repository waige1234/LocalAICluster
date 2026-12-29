# Roadmap and exit criteria

|Stage|Prerequisite|Exit evidence|
|---|---|---|
|0 Inventory|Authorized host|Private inventory, compiler and USB checks, sanitized Git publication|
|1 Windows RPC|Pinned source, small licensed GGUF, paired laptop|Local baseline, remote-only and joint layer/compute evidence, repeated matched measurements|
|2 Android prototype|ARM64 NDK, authorized USB and paired Wi-Fi|Standalone and joint runs, measured links, reconnect, identity and cleanup|
|3 Connectivity|Trusted peers|USB, LAN discovery and manual pairing, authenticated tunnel, revocation, failure tests and opt-in WAN route evidence|
|4 Android client|Device and native builds|uni-app/UTS, AAR, user-started visible service, thermal/resource limits, tested APK|
|5 Scheduler|Measured capacity and links|Explainable plans, compatibility, failure/reload, matched multi-host benchmarks|
|6 Engines|Explicit backend authorization|Verified independent adapters, queued tasks, cancellation, model lifecycle and tool round trips|
|7 Management and release|Validated engines|Vue dashboard, API, MCP, controlled code test, CI, signed and reviewed artifacts|

A blocked hardware gate remains open while independent subfeatures are tested. See [status](STATUS.md).

Stage 1 CPU baseline and loopback verified. Keep physical laptop and GPU gates separate.

Stages 1–2 · CUDA and USB · Local CUDA, loopback and actual phone CPU participation passed. One phone only. Physical laptop, Wi-Fi, disconnect and recovery, sustained runs and mobile accelerators remain open.

Stage 3 · Trusted network paths · Loopback tests cover both encrypted Windows worker handshake and rejection paths. Physical peer, loss and retransmission measurements, route classification, and recovery are separate gates.

Stage 4 · Android builds · AAR, signed local test APK and HBuilderX bundle built. On-device APK acceptance, custom base, Wi-Fi, WAN and release signing remain open.

Stage 5 · Placement · Advisory planner passed regression tests. Automatic dispatch from calibrated multi-host observations, real power measurements and interruption recovery remain open.

Stage 6 · Engine adapters and controlled repair · Engine queue, cancellation and controlled sample repair verified. Native function calling on the sample failed. Other real backends require independent authorization.

Stages 3–4 · On-device foreground acceptance · Native APK installation, visible service state, real computation and automatic stop verified. DCloud custom-base packaging, Wi-Fi and WAN interoperability, thermal stress and physical unplug recovery remain open.

Stage 7 local control preview is runnable. Operator controls, complete cross-device measurements and artifact review remain release gates.
