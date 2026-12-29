# Changelog

## Unreleased

- Simplified paired Android and Windows workers. One start enables continuous phone standby, resource allocation, LAN and automatic Tailscale fallback in both modes. First pairing checks the live phone certificate over USB. The host remembers protected route hints and rechecks local routes on each job.

- Fixed Android TLS signing on a physical handset with a new Keystore EC identity. Verified the development-signed in-place update, USB and Wi-Fi connections, independent CPU generation and automatic three-device placement. The APK signer and Windows computer pair were retained.
- Added dashboard-based route selection, reconnection and whole-job retries. Added paired Android networking, optional Tailscale endpoints, bounded independent CPU generation and measured joint execution. Verified host LAN recovery, Android decoder hardware and local Windows providers. Physical private-overlay tests remain open.
- Removed the unnecessary offline hostname lookup in the legacy SSH listener.

- Verified three-device inference with per-route graph and byte counters, bounded liveness probes, short-run diagnostics and dashboard history. Added user-controlled Android continuous standby alongside the timed test, conservative CPU fallback and a reusable Windows user-protected development signer.

- Windows and Android workers now display local CPU and RAM readings, recommend device-specific launch budgets and offer manual control. The Android APK uses a separate test package and labels estimates when the device supplies no CPU headroom.

- Physical Windows pair · Verified laptop CPU offload, five GPU and CPU splits, and desktop reconnection. Added bounded CUDA weighting, separate KV and compute buffer reporting and dashboard history for custom ratios. [See timings](docs/TESTING.md).

- Windows node preview · [One x64 EXE](docs/WINDOWS_NODE.md) provides a laptop CPU worker and desktop connection mode. Includes persistent peer verification, resource limits, local self-test and encrypted loopback acceptance checks.

- Stage 0 · Verified the desktop build chain and authorized USB shell. Added a private inventory procedure, public template and publication checks.
- Stage 1 · Pinned Windows CPU build, authenticated sample server and real loopback layer split.
- Stages 1–2 · CUDA and USB · [Android USB](docs/ANDROID_USB.md) now supports ARM64 smoke tests. CUDA and phone CPU layer placement verified on one device. Local GPU won the small prompt test.
- Stage 3 · Trusted network paths · [Network tools](docs/NETWORK.md) add paired SSH forwarding, a private Windows CPU worker invitation and bounded TCP measurement. WAN RPC is disabled.
- Stage 4 · Android builds · [Build the Android test APK and uni-app bundle](docs/ANDROID_CLIENT.md). A custom base still needs testing.
- Stage 5 · Placement · [Placement](docs/NETWORK.md) uses measured link and device inputs. Power mode requires measured watts.
- Stage 6 · Engine adapters and controlled repair · [Queued engine jobs](docs/ENGINES.md) and a [controlled repair demo](docs/CONTROLLED.md) are available. Ollama and Strata have fixture coverage only.
- Stages 3–4 · On-device foreground acceptance · User-started Android foreground service verified with CUDA. [Scoped mDNS](docs/DISCOVERY.md) has loopback coverage.
- Stage 7 · Local API, 17 stdio tools, Vue control preview and software CI.
- Preview · Operator controls and physical link · [Windows local preview](docs/PREVIEW.md), [USB link measurement](docs/USB_LINK.md), enrollment and revocation are available. The dashboard requires explicit --allow-sample or --usb-test flags for operator actions.
- Verified all 74 local checks in one run, real dashboard USB operation and a fresh preview extraction. This earlier run did not include a physical laptop.
