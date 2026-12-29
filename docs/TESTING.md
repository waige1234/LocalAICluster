# Verification

### Paired defaults and local-first failover

- Windows 0.5 EXE, Forms, local TLS, membership filtering and route persistence passed. Android v6 signed APK, AAR, UTS and Vue builds passed. The updated physical app retained the trusted desktop and continued beyond 90 seconds. It reported 2 threads and a 4608 MiB budget at startup.
- Android UI automation failed to obtain an idle hierarchy while the timer was active. The host now checks the displayed code against the live certificate over USB TLS. Reconfirmation of the existing pair passed without changing the pin.
- The host learned phone Wi-Fi over USB and reused the laptop pairing. Without typing addresses, a local probe, an independent phone Wi-Fi job and two three-device 8-token jobs passed. The phone used Wi-Fi for the LAN-only request and USB when both paths were available. Each CPU executed eight generation graphs per joint request. A separate USB TLS interruption recovered over Wi-Fi on retry. The cable remained attached.
- A Windows worker and GPU on loopback with simulated interfaces and Tailscale membership ran three correct joint jobs. The first used the local path. After an injected TLS interruption the second used the simulated private relay on retry. The third returned to local. Real tailnet and separate-uplink validation remain pending.
- A later three-device job with ADB offline and USB allowed chose both LAN links without manual input. Both CPUs executed eight generation graphs. A regression test verifies that a single known stream failure leaves the other peer on LAN.
- Local run with the approved CUDA sample enabled passed 95 of 97 checks with two legacy exclusive-port cases skipped. Both dashboard fixtures passed.

### Multi-link preview acceptance

Use the project Python environment. Run `python -m unittest discover -s tests -v`, both dashboard scripts under Node, and the Windows checks and Android build described in the platform guides. The local run enabled the authorized CUDA sample. Of 92 Python checks, 90 passed and 2 were skipped. Both Vue scripts passed. The Windows self-test returned 0 and the APK signature verified. The optional legacy SSH worker and USB staging tests need exclusive ports already held by the paired client and standby worker. They were skipped to preserve those sessions. The old SSH listener was waiting 13.5 s for an unnecessary FQDN lookup on a machine with VPN networking. Disabling that lookup for the already-disabled GSS mechanism fixed both five-second readiness failures.

| Scope | Result |
|---|---|
| Updated physical Windows laptop, LAN | Both independent and joint modes passed three fresh 8-token requests each. The node reported 11 threads and a changing 21376–21504 MiB budget. The first independent request including transfer took 7.938 s, the two cache hits took 1.533 and 1.499 s. GPU 25 layers and laptop 6 layers, 8 generation graphs per request. Median joint decode 25.58 token/s. |
| New Windows host to physical paired legacy laptop, private LAN | Three fresh 8-token joint requests returned the expected Paris response. Host GPU 30 layers and remote CPU 1 layer. Each request had 8 remote generation graph calls. Startup 3.47–4.09 s, median decode 24.0 token/s. CPU and RAM estimates unavailable on this older provider. |
| Interrupted physical LAN load | Aborted this test's TLS stream during model upload. Attempt one failed. The same task reconnected, reloaded and answered correctly on attempt two, with 8 laptop graph calls. No router or adapter changes. |
| Physical screen-off baseline | Existing paired laptop and previous continuous USB APK. One 4-token check used 28/2/1 layers, both peers executed 4 generation graphs, TTFT 200 ms and decode 17.64 token/s. This is separate from the new APK. |
| Physical Android CPU, new decoder | Staged a temporary NDK ARM64 test entry point compiled with the shared generate.cpp, using the existing checksummed ADB session and thermal guard. Three 8-token Paris checks passed on two threads. Sampled peak up to 176664 KiB, thermal state 0. Fixture removed. This did not test Kotlin TLS or APK enrollment. |
| New local Windows binaries | Standalone self-test, Windows Forms, TLS rejection, paired CPU checks and cleanup passed. Two isolated Windows providers on the same host exercised the real dispatcher, cached and uncached independent inference, and GPU joint inference with 27/2/2 layers and 8 generation graphs on each peer. Aborting the first independent TLS transport resulted in a successful second attempt through the authenticated dashboard API. No physical phone or WAN attribution for this fixture. |
| APK, AAR and UI | SDK 36, JDK 17, NDK 27.2.12479018. JNI ARM64 link, APK v3 signature, AAR, Vue and UTS build checks passed. Custom Android runtime not exercised. |
| Updated physical phone | The v4 APK failed the TLS handshake with a Keystore padding error. The v5 update retained the APK signer, used a newly verified EC node certificate and passed both USB and Wi-Fi mutual authentication. Independent requests over USB took 5.749 s including initial transfer, then 2.511 and 2.856 s cached. Three cached Wi-Fi requests took 3.093, 3.151 and 3.291 s. |
| Automatic independent scheduling | With both physical workers authorized, the controller chose the laptop on all three requests. Cached generation passed in 1.514, 1.528 and 1.509 s. |
| Three updated devices, automatic USB/Wi-Fi choice | The measured controller chose phone USB on all three trials. Windows laptop over LAN. Decode 22.45, 20.87 and 21.14 token/s. Median cold startup 3.672 s. |
| Three updated devices, Wi-Fi only for phone traffic | Disabled USB as a candidate in these requests. The cable remained attached for power and status. Decode 13.65, 14.43 and 15.63 token/s. Median cold startup 5.250 s. Both three-device configurations produced 29 GPU layers, one layer per CPU and 8 generation graph requests per CPU in every 8-token trial. All six answers passed. |
| USB to Wi-Fi after a dropped link | During desktop plus phone joint loading, aborted only this job's USB TLS stream after a model data block. The first run failed. The second selected the same phone's Wi-Fi route and answered correctly with 8 generation graphs on the phone. No physical cable removal, power loss or network adapter change. |
| Remaining | Actual tailnet login, direct and relayed WAN, cable removal, sustained load and multi-day standby remain open. Overlay membership and direct/relay decisions have synthetic coverage only. |

These measurements used the same fixed SmolLM2 test prompt. They describe short requests on these devices. Independent request times include the node protocol and decoder but exclude route discovery. The joint speed is decode only. The smaller number of layers per remote CPU does not establish a performance benefit over local CUDA.

After [setup](MESH.md) and current operator approval, these commands use hidden IPv4 inputs, never log answers and check a fixed 8-token response and per-peer compute in joint mode. Check reported routes. Do not pass WAN flags without separate consent.

```powershell
python -m benchmark.network probe --routes laptop-lan phone-lan usb
python -m benchmark.network independent --routes phone-lan --approve-smol --repeat 3
python -m benchmark.network joint --routes laptop-lan phone-lan usb --approve-smol --repeat 3
python -m benchmark.network independent --routes laptop-wan --allow-wan --approve-smol
python -m benchmark.network joint --routes phone-wan --allow-wan --allow-wan-joint --approve-smol
```

For physical WAN evidence put the devices on different external networks. First check independent generation on each. Verify path snapshots, repeat on a direct path, and record relay latency and data transfer separately. Both direct and relay paths are now supported. For a switching test interrupt only the authorized job's link and verify the second attempt's route, prompt outcome and graph counts. Record delayed or incomplete results separately.

### Physical desktop, Windows laptop and Android phone

The desktop used a single pinned CUDA server and SmolLM2 135M Instruct Q4_K_M, context 512, greedy decoding, seed 42, no prompt cache and no explicit warmup. The laptop was connected through the paired Windows EXE. Its operator reported approximately 11 threads and 21248 MiB. This is consistent with the new version but does not verify the state of its automatic checkbox. The phone notification confirmed two threads, 4224 MiB and continuous mode. Android returned no CPU headroom. The app used the conservative fallback. Node budgets and model placement are distinct. Default placement uses upstream device memory reports, which may exceed process limits.

To reproduce, explicitly authorize the model and both peers, connect the Windows client and start [the standby app](ANDROID_CLIENT.md) manually on the sole authorized USB device. Keep both workers available. Use the project Python environment. The last argument in the second command sets a GPU weight, with one part per CPU peer.

```powershell
python -m benchmark.trio trio weighted phone laptop local --gpu-parts 18
python -m benchmark.trio weighted --gpu-parts 28
```

Final matched set after the operator allowed background use for this app. Each row has one fresh process and three 16-token generations. Startup is measured to readiness. Other time and throughput figures are medians. The layer counts include the output layer. Weights in the first column are requested ratios, not fixed layer counts. Measurements include metering overhead.

|Configuration|GPU / laptop / phone layers|Startup s|First token ms|Prefill tok/s|Decode tok/s|Request s|
|---|---:|---:|---:|---:|---:|---:|
|Desktop only|31 / 0 / 0|1.16|21.7|951.48|639.90|0.044|
|GPU and laptop|12 / 19 / 0|6.92|449.1|26.46|16.49|1.309|
|GPU and phone|18 / 0 / 13|3.26|233.8|27.96|15.05|1.196|
|Trio default|10 / 15 / 6|5.50|423.5|19.67|10.17|1.856|
|Trio 18 to 1 to 1|28 / 2 / 1|5.52|75.3|73.15|21.55|0.765|
|Trio 28 to 1 to 1|29 / 1 / 1|2.73|75.4|89.23|23.26|0.769|

All 18 responses contained the expected city and reached the requested length. Full digests differed from CUDA for the phone pair and the 18 to 1 to 1 split. Every three-device row had 49 complete graph requests on each link, including 16 per generation, matching 98 logged events. The meter counts protocol operations, not hardware instructions. Default model buffers were 24.01, 34.83 and 40.04 MiB in device order. The laptop path carried 38.03 MiB and USB 51.31 MiB including loading and both directions. Phone process PSS sampled after generation was about 71 MiB. The 29 / 1 / 1 run used the laptop for layer 29 and phone for output layer 30. Local CUDA won for this small workload. No extrapolation to larger models.

**Failures and recovery.** The earlier six-thread fallback on the automatic APK completed two 16-token default trio trials around 0.53 tok/s before automatic shutdown interrupted the third. A separate four-token default set had a 0.23 tok/s median. The new fallback and standby app returned 13.75 tok/s on a four-token default repeat. Different service and power conditions prevent attributing the entire difference to thread count. Short and partial results are excluded from dashboard comparisons.

During initial standby testing the OS reported a foreground service but froze its process. A subsequent model start timed out. An independent four-second RPC probe also timed out. After the operator changed the per-app background power setting, the same process answered a new probe and served fresh inference after over 100 seconds idle without another tap. A multi-day run, reboot recovery and sustained thermal behavior remain unverified.

The ARM64 APK passed v3 signing, alignment and a same-signer rebuild. The AAR and HBuilderX Vue/UTS checks passed. Kotlin budget checks, both dashboard fixtures and 80 Python checks passed. Three opt-in tests (legacy SSH worker, USB shell worker, SDK sample) were skipped. The physical standby run was separate from that suite.

### CPU and memory auto-configuration

The Windows checks in [the node guide](WINDOWS_NODE.md) passed with live system counters, auto-sized CPU startup, manual value retention across refreshes, role switching, encrypted loopback, denial and shutdown. Synthetic plans covered a 32-processor system with more than 16 GiB available to the worker, commit-limited memory and insufficient memory. The updated EXE passed local self-test. The earlier two-PC measurements below predate this version.

For Android, compile `apps/android_client/native/Budget.kt` and `tests/BudgetChecks.kt` together with the installed Kotlin 1.9.22 compiler. Run `org.localaicluster.worker.BudgetChecksKt` with the standard library. Tests passed for reported and unavailable headroom, single-core minimum, memory reserve, manual bounds, power saving and thermal pressure. The offline API 36 build passed APK v3 signature, alignment, ARM64 JNI, DEX and AAR checks. HBuilderX verified the Vue and UTS bundle with the matching AAR.

The first physical install request was declined while locked. The operator unlocked the phone and approved the retry. The new launcher opened alongside the old package. Android 16 on this device returned no usable CPU headroom. The UI showed 8 visible processors, an estimated 6 worker threads and a changing memory recommendation (4352 to 4224 MiB). Switching to manual enabled both sliders. Re-enabling automatic mode disabled both and resumed updates. No service or model was started. No new laptop, high-load or thermal stress test was performed. Python regression passed 75 of 78 checks, skipping the opt-in USB, SSH and live sample tests. Both dashboard fixtures passed.

### Stage 1 · Physical Windows desktop GPU and laptop CPU

The operator verified both identification codes during initial pairing with the Windows EXE from 32a9468. The desktop had an active connection to the paired laptop and a separate local loopback connection to the llama.cpp client during inference. The pinned build spoke RPC 12.0 over the application's mutually authenticated TLS link. The laptop offered one CPU backend. No SSH invitation, firewall change or second copy of the model on disk was needed.

Use [the Windows node guide](WINDOWS_NODE.md) and a prepared desktop environment with the pinned CUDA build and verified SmolLM2 135M Instruct Q4_K_M sample. Equivalent commands for an authorized run are below.

```powershell
python -m benchmark.run local
python -m benchmark.run laptop
foreach ($n in 3,7,15) { python -m benchmark.run laptop --mode joint --gpu-parts $n }
```

Context 512, seed 42, greedy decoding, no prompt cache, no warmup. Each row has one fresh server start, followed by three matched requests generating 16 tokens each. Startup measures process launch to readiness and includes placement. File caches were not flushed. All other timing and throughput columns show medians. Counts include the output layer. Ratios are requested CUDA to RPC weights.

|Setting|GPU / laptop layers|Startup s|First token ms|Prefill tok/s|Decode tok/s|Request s|GPU / laptop weights MiB|
|---|---:|---:|---:|---:|---:|---:|---:|
|Desktop CUDA|31 / 0|4.81|6.37|1281.07|778.41|0.031|98.93 / 0|
|All layers on laptop|0 / 31|9.12|805.26|9.35|7.59|2.782|0 / 98.87|
|Default joint|12 / 19|7.09|563.81|13.46|10.07|2.065|28.71 / 70.18|
|1 to 1|16 / 15|5.89|385.20|16.70|12.61|1.641|37.86 / 61.04|
|3 to 1|24 / 7|4.74|201.67|41.08|19.68|0.912|56.40 / 42.52|
|7 to 1|28 / 3|4.81|78.05|75.04|26.46|0.665|65.80 / 33.13|
|15 to 1|30 / 1|3.27|35.65|155.71|35.93|0.451|70.24 / 28.69|

Each laptop run logged 49 remote graph operations, compared with zero locally. At 1 to 1 the GPU and laptop allocated 6.00 and 5.25 MiB of KV buffers and 29.05 and 18.91 MiB of compute buffers, respectively. The desktop process used about 524 MiB RSS. The GPU system-wide usage delta was 314 MiB and includes unrelated activity. Model buffers exclude CPU mappings. All-layer offload still uses the desktop for serving and orchestration. At 15 to 1 only the output layer was on the laptop. This was the fastest joint test, while local CUDA was about 22 times faster for decoding this small model. No general speed or capacity claim follows.

After a clean desktop application restart the existing peer pin worked without re-enrollment. The 1 to 1 repeat again placed 16 and 15 layers, logged 49 remote graph operations and decoded at 12.66 tok/s. All 24 requests completed and included the expected city. Each setting produced stable output digests across repetitions. The 1 to 1 and 7 to 1 completions differed from local CUDA. The check only establishes the expected fact and length.

Twenty device-count requests over an established encrypted session had median round trip 2.96 ms and nearest-rank p95 7.58 ms. A second batch after restart measured 2.82 and 3.98 ms. All 40 returned. ICMP yielded no usable samples. The desktop counted roughly 479 MiB of bidirectional application payload over both sessions, including loading and probes. These are application measurements. Link capacity, packet loss, laptop process RSS, sustained thermals, disruption during inference and revocation on real hardware remain unverified.

The desktop test processes exited and the local listener closed. The laptop's stop control belongs to its operator. The default Python run passed 75 of 78 tests with three opt-in checks skipped (USB, old SSH worker and the separate live model SDK test). Both Vue fixtures passed. Seven primary Windows profiles were independently read through the dashboard history function.

### Windows node executable

Follow [the standalone build and checks](WINDOWS_NODE.md). The x64 EXE passed `--self-test` from a path containing spaces and Chinese characters. The private ZIP contained only the EXE, Chinese instructions and a SHA-256 checksum. A fresh extraction matched the build, passed self-test and left no worker or application listener. The embedded worker imports only KERNEL32, ADVAPI32 and WS2_32. A private path check caught compiler assertion strings. The isolated native build now strips those paths and performs a clean rebuild. A UI self-test also exposed a cross-thread update on completion. Dispatching updates through the form fixed the failure.

Two isolated Windows identities on IPv4 loopback passed mutual TLS, protocol v12.0 negotiation, one CPU enumeration, allocation and release of a 64 KiB buffer, subsequent device enumeration, two sequential sessions and a repeat after identity reload. Tests rejected wildcard, loopback in production mode, non-private and IPv6 targets, rejected first pairing without saving a pin, denied a different client and verified revocation. Tests also checked closed ports, worker cleanup, role switches, invalid input and the self-test button. Normal Python regression passed 71 tests, with three opt-in tests skipped (USB, legacy SSH worker and CUDA sample). Both dashboard fixture suites passed. This earlier loopback check did not cover physical PCs. Firewall variations, long runs, low battery and memory pressure remain untested.

Run `python -m unittest discover -s tests -v` and `python scripts/check_public.py` after staging. Check `git diff --cached --check` and inspect the diff. The scanner is a guardrail and needs human review.

Stage 0 local hardware checks on Windows x64 with Python 3.12.3, MSVC 14.38, CMake 3.31.6, Ninja 1.12.1 and CUDA Toolkit 12.1 compiled a test kernel and returned 42 as expected. ADB 36 reported an authorized ARM64 device. No model launched during inventory. Laptop SSH was unreachable. Full commands and paths remain in the private report. CI does not validate hardware.

### Stage 1 · Local CPU and loopback

The first Windows build hit MSVC C1001 in the PEG overload. The fetch helper explicitly names the initializer list type and the affected build now passes. Four runtime unit tests check allowed arguments, placement records and corrupt files. Three runs per configuration with SmolLM2 135M Q4_K_M, context 512, seed 42, greedy decoding, prompt caching disabled and 16 output tokens each. Each answer contained the expected city. Other compilation was active. Treat performance as a smoke check.

|CPU mode|Readiness s|Median first output ms|Prefill tok/s|Decode tok/s|Total request s|
|---|---:|---:|---:|---:|---:|
|Local|0.84|113|44.6|38.9|0.49|
|Loopback remote|0.58|125|41.4|31.6|0.60|
|Loopback default|0.77|145|36.5|30.8|0.65|
|Loopback split|0.59|124|41.0|30.2|0.62|

The three remote configurations produced graph work events. All four modes produced matching first completion digests. The worker and host were on the same computer.

### Stages 1–2 · CUDA and USB

The 376-step CUDA build completed. Device enumeration reported one CUDA device. Use the [Windows procedure](WINDOWS.md) then run `python -m benchmark.run local`, repeat with `loopback` and `usb` in the activated environment. Also tested USB with `--cpu`. Eight offline USB checks and the [device probe](ANDROID_USB.md) passed.

|Host and peer|Host / RPC assigned layers|Readiness s|Median first output ms|Prefill tok/s|Decode tok/s|Request s|
|---|---:|---:|---:|---:|---:|---:|
|GPU only|31 / 0|1.16|6|1246.6|737.8|0.03|
|GPU + loopback default|20 / 11|1.17|42|128.7|87.7|0.22|
|GPU + loopback manual|16 / 15|1.22|54|98.5|75.2|0.25|
|GPU host, USB remote only|0 / 31|4.09|176|44.6|23.9|0.80|
|GPU + USB default|18 / 13|3.02|100|79.6|33.6|0.55|
|GPU + USB manual|16 / 15|3.05|122|72.1|31.5|0.58|
|CPU + USB manual|16 / 15|2.38|189|41.7|23.0|0.84|

Same sample, 3 runs per configuration. GPU and USB default reported model buffers of 42.56 and 56.35 MiB, with 49 remote graph events including setup. Phone high-water RSS 88228 KiB, thermal status 0. The answer check passed across placements. Generated continuations differed by backend. These short prompts are unsuitable for general speed forecasts. Layer count includes output placement. Remote-only refers to offloaded layers, with host orchestration and mapped input retained.

### Stage 3 · Trusted network paths

Run test_network.py and test_reverse.py via unittest discovery. Nine network checks and four invitation checks passed on Windows including an opt-in real Windows worker handshake. The launcher initially inherited an unsafe ACL. It now creates a new user-only temporary identity file. The opt-in case requires LAC_WINDOWS_LOOPBACK=1, an unused forwarding port and the private worker build. Keep it off during physical sessions.

### Stage 4 · Android builds

Four client checks passed. HBuilderX 4.36 produced a Vue and UTS bundle with the matching AAR. The native APK passed v3 verification and alignment checks. The first install attempt was rejected by Android. No permission was bypassed.

### Stage 5 · Placement

Nine scheduler tests cover capacity, shared memory, compatibility, slow links, explicit placement, power and failure cases. These use fixtures. See USB comparisons for actual separate measurements.

### Stage 6 · Engine adapters and controlled repair

Nine HTTP and SQLite tests and five controlled tool tests passed. Two real CPU demo runs repaired a tiny temporary Python project with a schema-constrained operation, compiled it and verified four test cases. Native tool calls did not complete within the sample budget. Live Ollama and Strata were intentionally skipped.

### Stages 3–4 · On-device foreground acceptance

After user approval the test package installed and launched on Android 16. The user started the node. Android confirmed an ongoing foreground notification. Run python -m benchmark.app while the service is active. Three valid answers, CUDA 16 layers plus 15 on the app worker, 49 RPC graph dispatches, median 13.72 tok/s, startup 3.19 s. The service and forward were gone after about 90 seconds with ADB still connected. The initial rejected install was not bypassed. Five scoped mDNS tests passed including two local UDP exchanges.

### Stage 7 · Local control smoke

With the Windows virtual environment active, run python -X utf8 -m unittest discover -s tests -v. The first integrated run with LAC_LIVE_SAMPLE=1 passed 64 checks with one opt-in reverse listener test skipped because the port was reserved. The latter passed separately on Windows. The SDK initially returned text only for bare dict annotations. Explicit string-keyed mappings restored structuredContent. Both the isolated no-model and actual CUDA stdio tests passed. The server advertised exactly 17 tools. A live local HTTP session retrieved the model, submitted a question, verified the result and read sanitized events. The Vue component and empty-state checks passed using node apps/dashboard/test.cjs. Edge rendered the local UI. Software CI excludes device tests.

The controlled sample repair used host-validated JSON, compiled the repaired source and verified four checks. This does not establish native tool-call support. See [controlled test](CONTROLLED.md).

### Preview · Operator controls and physical link

A Windows run with LAC_LIVE_SAMPLE=1 and LAC_LIVE_USB=1 passed 73 tests. One real reverse listener check was reserved for a separate run. FastAPI enrollment, repeat identity, three real joint trials, revocation and rejection after revocation passed. Android ADB permissions were unchanged. Two Vue fixture suites passed. In Edge an isolated session loaded the sample with two threads, ran a completion, verified the queued answer, measured the host loopback and unloaded the sample. Invalid authentication was rejected. Hardware link results and the fixed static ELF alignment failure are documented in USB_LINK.md. The standalone workflow commit ran before the dashboard existed and failed at npm ci. Its merged successor [passed on Windows](https://github.com/waige1234/LocalAICluster/actions/runs/52461317635).

## Integrated verification · 2026-12-29

The code at 7974a4d passed 74 tests with no skips on the Windows host. The SDK, CUDA sample, physical USB registration and joint run, and OpenSSH loopback checks were enabled together. Run only after explicit sample and phone authorization, with idle worker ports. From a disposable shell with the project environment activated run the following.

```powershell
$env:LAC_LIVE_SAMPLE='1'
$env:LAC_LIVE_USB='1'
$env:LAC_WINDOWS_LOOPBACK='1'
python -B -X utf8 -m unittest discover -s tests -v
node apps/dashboard/test.cjs
node apps/dashboard/test-runtime.cjs
```

The two dashboard fixture suites passed. On the actual host, an isolated Edge session enrolled the approved phone, exercised the USB action, observed 16 GPU and 15 phone layers with 49 graph events, and revoked the registration. The three decode rates were 32.3, 31.9 and 31.2 tokens/s. Starting another joint run was disabled after revocation. The earlier installed native client service and the temporary ADB shell worker are separate tests. A deprecation warning from Starlette affects the test client HTTP library. Current tests pass with the pinned versions.

An actual laptop invitation expired without an authenticated connection. That earlier attempt produced no physical result. The desktop discarded the invitation and temporary host key. Listener, owned model process, phone worker and ADB forwarding cleanup were checked after the suite. Only the Android test app remains installed. The root cause of the absent laptop connection is unknown.

The private Windows CPU ZIP built from this commit passed verification of all 125 entries. A clean temporary extraction served all five dashboard resources, denied a request without its credential, and ran the included CPU server version check using the existing Python environment. No clean-machine install or binary redistribution claim. [Windows CI](https://github.com/waige1234/LocalAICluster/actions/runs/52462711525) independently passed the software gates.
