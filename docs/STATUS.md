# LocalAICluster development handoff

Development preview. Read AGENTS.md and [roadmap](ROADMAP.md) first. Check git status, compare origin/main, then read [tests](TESTING.md) and private reports. Do not reuse previous pairing or backend permissions.

|Stage|Verified|Open|
|---|---|---|
|0|Private inventory, existing SDKs, CUDA kernel, authorized USB and public Git sync|Recheck capacity on each machine|
|1|Pinned x64 CPU and CUDA builds, local baseline, CPU worker and encrypted loopback handshake|Physical laptop remote-only and split performance|
|2|ARM64 standalone CPU, USB integrity, collision protection, cleanup, CPU and GPU plus phone inference|Physical cable failure, Wi-Fi pairing and recovery, additional phones, accelerator evaluation|
|3|Manual routes, UUID deduplication, revocation, LAN and opt-in WAN restrictions, scoped discovery UDP tests|Real discovery peers, WAN route and relay tests, loss and session recovery|
|4|Kotlin/JNI AAR, Vue and UTS build, native test APK install, notification, joint run and automatic stop|Custom DCloud base, three links in app, signed heartbeat, sustained and thermal tests|
|5|Advisory scheduling, measured performance comparison, manual ratios and resource checks|Live automatic calibration, interruption and reload, power measurements|
|6|SQLite queue and cancellation, local llama.cpp, verified temporary repair and report, fixture coverage for adapters|Native tool requests on this sample failed. Live Ollama and Strata each need explicit authorization|
|7|Local FastAPI, Vue, 17 stdio tools, actual SDK and model round trip|Full management controls, hardware matrix, distribution review, signed release artifacts|

## Next steps

1. Follow [network instructions](NETWORK.md) with the chosen second computer. Verify the authenticated reverse listener before running `python -m benchmark.run laptop`. Stop the temporary tunnel and discard all copies of the invitation afterwards.
2. Re-test actual disconnect, pairing and recovery across USB and Wi-Fi. Keep raw RPC on loopback and WAN joint inference disabled.
3. Expand the UI with operator-only management. Keep the native wrapper and custom-base tests separate. Verify remote CI and licenses before packaging. No release has been cut.

## Local state

The original attached instructions and environment report are ignored under .private. Keep private benchmarks, the independent virtual environment, Android build outputs and development keys out of Git. On a filesystem without ownership metadata use a process-scoped Git safe.directory for this verified checkout only. Do not set wildcard trust. A current queue owner must be stopped cleanly before another process uses its database.

## Preview · Operator controls and physical link

Web permissions, USB registration, measured TCP and verified revocation are implemented. Complete physical laptop, Wi-Fi, long-run and security acceptance before a release. The source and local development bundle remain previews.

## Latest checkpoint · 2026-12-29

Code at 7974a4d passed the full local 74-test run without skips, both Vue fixtures and remote software CI. The Windows CPU preview was extracted and checked. See [integrated verification](TESTING.md). Android foreground operation and independently registered USB shell sessions both passed on the physical phone. Test-only processes and invitations were cleaned up. No public binary release.

The laptop invitation expired without authentication. Do not reuse an old package. At the next authorized pairing, confirm the operator can run the extracted launcher on the second computer during the temporary window. Verify current addresses locally. Check the launcher output and restricted SSH listener before running the hardware benchmark. Do not change firewall rules automatically. Keep the rest of the hardware gates above open.
