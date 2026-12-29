# Development status

## Stage 0

Private inventory complete. A Windows CUDA test kernel compiled and returned the expected result. Android USB shell was authorized after a device prompt. Existing SDK and compiler installations are reusable. A separate official RPC runtime and permitted small test GGUF are needed. GitHub CLI absent, repository created via the signed-in browser. Git transport checked using system TLS.

## Next

Stage 1 in progress. Verify pinned builds and local baseline first. Laptop SSH is unavailable. Limit testing to authorized endpoints. Stage 2 may proceed on USB. Stages 3–7 remain open. No release yet. Read the roadmap, tests, private inventory and Git status before resuming.

## Stage 1 · Windows CPU path verified

The [build guide](WINDOWS.md) covers both targets. Local, remote-only over loopback, default and manual split ran with a licensed test GGUF. The default CPU host placed all 31 reported layers on the RPC worker. The manual split placed 16 on the host and 15 on the worker. The CUDA build and actual laptop check remain open. On this non-NTFS workspace scope Git ownership trust to this single checked directory in the running process only.

## Stages 1–2 · CUDA and USB

Local CUDA, loopback and actual phone CPU participation passed. One phone only. Physical laptop, Wi-Fi, disconnect and recovery, sustained runs and mobile accelerators remain open.

## Stage 3 · Trusted network paths

Loopback tests cover both encrypted Windows worker handshake and rejection paths. Physical peer, loss and retransmission measurements, route classification, and recovery are separate gates.

## Stage 4 · Android builds

AAR, signed local test APK and HBuilderX bundle built. On-device APK acceptance, custom base, Wi-Fi, WAN and release signing remain open.

## Stage 5 · Placement

Advisory planner passed regression tests. Automatic dispatch from calibrated multi-host observations, real power measurements and interruption recovery remain open.

## Stage 6 · Engine adapters and controlled repair

Engine queue, cancellation and controlled sample repair verified. Native function calling on the sample failed. Other real backends require independent authorization.

## Stages 3–4 · On-device foreground acceptance

Native APK installation, visible service state, real computation and automatic stop verified. DCloud custom-base packaging, Wi-Fi and WAN interoperability, thermal stress and physical unplug recovery remain open.
