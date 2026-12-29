# Roadmap and exit criteria

The [network preview](MESH.md) integrates paired Windows and Android providers, live link probes, one-node CPU jobs and explicitly selected joint jobs. Host LAN interruption recovery, updated laptop jobs, USB and Wi-Fi joint and independent phone jobs and a forced USB stream failure with Wi-Fi recovery passed on physical devices. Complete WAN and sustained-load acceptance before closing stages 3–5. Longer-term work includes discovery, measured per-model performance policies, multi-task queues and further runtime backends.

Three-device smoke acceptance passed with one CUDA and two distinct RPC devices, per-link graph and weight evidence and correct matched requests. Next measure sustained reliability and validate interruption and cleanup. See [the six configurations](TESTING.md).

Resource auto-configuration requires live readings, honest CPU fallback, safe estimates, manual overrides, enforced launch limits and stable settings during a session. Test Windows and Android independently.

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

The Windows path for stages 1 and 3 uses a reusable [CPU node executable](WINDOWS_NODE.md). Physical local, remote and joint tests and clean desktop reconnection passed. Next test interruption under load and explicit revocation with both operators present. Keep a signed public build gated on distribution review.

A blocked hardware gate remains open while independent subfeatures are tested. See [status](STATUS.md).

See [current handoff](STATUS.md) for verified exit criteria and specific open gates. The latest [test evidence](TESTING.md) supersedes earlier intermediate observations.

Preview · Operator controls and physical link · Web permissions, USB registration, measured TCP and verified revocation are implemented. Complete Wi-Fi recovery, long-run and security acceptance before a release. The source and local development bundle remain previews.

Windows acceptance requires a local baseline, remote layer placement, default and equal joint splits, followed by bounded GPU-heavy ratios. Check three correct 16-token trials per setting plus actual assigned layers, remote graph events and connection recovery.
