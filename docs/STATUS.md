# LocalAICluster development handoff

Development preview. Read AGENTS.md and [roadmap](ROADMAP.md) first. Check git status, compare origin/main, then read [tests](TESTING.md) and private reports. Do not reuse previous pairing or backend permissions.

## Active checkpoint · Paired defaults

Android v6 is installed with the retained desktop identity. The operator started the service and it was left waiting in the background. USB and Wi-Fi authentication, address learning and physical stream recovery passed. Windows 0.5 passed local and simulated fallback checks. Verify the new EXE on the laptop. The dashboard uses local-first Tailscale fallback for both modes. Authenticate all three devices to a private tailnet and test a separate uplink before claiming WAN acceptance. See [tests](TESTING.md) and [setup](MESH.md).

## Previous checkpoint · Multi-link preview

Read [setup](MESH.md) and [evidence](TESTING.md). The network controller integrates operator-approved tasks through the dashboard. Host-to-laptop LAN joint inference and recovery after an active transfer interruption passed on the earlier provider. New Windows executables passed local CPU and CUDA integration. The shared ARM64 decoder passed on hardware. The new APK and AAR build passed. Continue from the following open items.

1. Updated the development-signed standby app in place. The first network build (v4) failed during TLS on the handset. The v5 EC identity passed manual code comparison, USB and Wi-Fi authentication on the same subnet. The operator started continuous mode. The phone returned 2 threads and a 4480 MiB budget. The phone passed independent requests and three-device joint requests on USB and Wi-Fi, three per configuration. Automatic selection preferred USB. A separate two-device USB stream interruption recovered over Wi-Fi on the second attempt. Leave standby untouched unless authorized.
2. The updated physical laptop reported resource estimates and passed three LAN runs per mode, including model transfer and two cache hits. Verify physical stop/restart and WAN next. Keep any retained pairing unless authorized to revoke it.
3. The host VPN service is installed but awaits operator login. Authenticate each device to the same private network. Test an actual separate uplink, direct and relay detection, rejection gates, resource use and failover. Never publish status JSON.
4. Check long runs, device pressure, calibration across links, address changes, discovery and packaging. No stable release. Earlier snapshots below describe the state when those tests ran.

|Stage|Verified|Open|
|---|---|---|
|0|Private inventory, existing SDKs, CUDA kernel, authorized USB and public Git sync|Recheck capacity on each machine|
|1|Pinned x64 CPU and CUDA builds, local baseline, physical laptop CPU offload and five joint settings, desktop restart|Sustained runs and larger model capacity need separate tests|
|2|ARM64 standalone CPU, USB integrity, collision protection, cleanup, CPU and GPU plus phone inference|Physical cable failure, Wi-Fi pairing and recovery, additional phones, accelerator evaluation|
|3|Manual routes, UUID deduplication, revocation, LAN and opt-in WAN restrictions, scoped discovery UDP tests|Real discovery peers, WAN route and relay tests, loss and session recovery|
|4|Kotlin/JNI AAR, Vue and UTS build, native test APK install, notification, joint run and automatic stop|Custom DCloud base, three links in app, signed heartbeat, sustained and thermal tests|
|5|Advisory scheduling, measured performance comparison, manual ratios and resource checks|Live automatic calibration, interruption and reload, power measurements|
|6|SQLite queue and cancellation, local llama.cpp, verified temporary repair and report, fixture coverage for adapters|Native tool requests on this sample failed. Live Ollama and Strata each need explicit authorization|
|7|Local FastAPI, Vue, 17 stdio tools, actual SDK and model round trip|Full management controls, hardware matrix, distribution review, signed release artifacts|

## Next steps

Next, evaluate multi-day standby and sustained loads separately on authorized hardware. Check an actual handshake before scheduling. A retained notification may coexist with a frozen process.

1. On the next authorized hardware session, use the [Windows EXE](WINDOWS_NODE.md) to check active interruption, task failure, clean reload and operator revocation. Only revoke a retained pair with permission.
2. Re-test actual disconnect, pairing and recovery across USB and Wi-Fi. Keep raw RPC on loopback. Use only the paired private overlay for cross-network jobs.
3. Expand the UI with operator-only management. Keep the native wrapper and custom-base tests separate. Verify remote CI and licenses before packaging. No release has been cut.

## Local state

The original attached instructions and environment report are ignored under .private. Keep private benchmarks, the independent virtual environment, Android build outputs and development keys out of Git. On a filesystem without ownership metadata use a process-scoped Git safe.directory for this verified checkout only. Do not set wildcard trust. A current queue owner must be stopped cleanly before another process uses its database.

## Preview · Operator controls and physical link

Web permissions, USB registration, measured TCP and verified revocation are implemented. Complete Wi-Fi recovery, long-run and security acceptance before a release. The source and local development bundle remain previews.

## Integrated checks · 2026-12-29

Code at 7974a4d passed the full local 74-test run without skips, both Vue fixtures and remote software CI. The Windows CPU preview was extracted and checked. See [integrated verification](TESTING.md). Android foreground operation and independently registered USB shell sessions both passed on the physical phone. Test-only processes and invitations were cleaned up. No public binary release.

## Initial Windows laptop app build

The expired SSH invitation is retired for normal use. The private unsigned build is `dist/LocalAICluster-Node.exe`. Its integrated CPU worker, pairing and restart, rejection, GUI self-test, and resource cleanup passed on one Windows host. No laptop connection or model run occurred in this check. Physical acceptance requires an operator-started laptop node and verified peer codes. Record actual link behavior, allocations, layer split, output consistency and timing separately. Do not modify firewall rules automatically.

## Physical Windows pair

[Stage 1 measurements](TESTING.md) passed. The operator verified both device codes. Local, all-layer CPU offload and five joint splits completed. Clean desktop restart and reloading the equal split passed. All 24 short outputs passed the fact check with some variation across splits. Prefer local CUDA on this sample. The desktop stopped and retained its pairing. The laptop must be stopped by its operator. No real-device revocation or interruption was attempted. The chart now reads the saved standard and custom laptop profiles.

## Device resource estimates

Windows desktop sensing, manual override and auto-sized CPU self-test passed. The new Android package was installed alongside the original. Live memory changed the recommendation on the phone. CPU headroom was unavailable, and the UI correctly showed the fallback. Automatic mode was restored with no worker or model started. At that point no updated hardware inference test had run.

## Earlier checkpoint · Three-device inference and persistent standby

The [matched six-profile run](TESTING.md) completed. Phone standby, clean reconnect after idle and both remote graph paths passed. The Android app runs until the operator stops it, a guard triggers or the OS intervenes. The user requested leaving it waiting after this test. Never infer new authorization from this state. Hardware acceptance for days of operation, memory pressure, interruptions and thermal stress is still open. The earlier automatic APK uses a different package and a mandatory timer. Only the new standby package supports continuous operation.
