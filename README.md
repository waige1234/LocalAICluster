# LocalAICluster

Windows and Android local inference lab · [简体中文](README.zh-CN.md) · [Status](docs/STATUS.md) · [Benchmarks](docs/TESTING.md) · [Roadmap](docs/ROADMAP.md)

Run a small GGUF locally or put part of the same model on a trusted Android CPU. Compare latency and throughput before adding a device. A separate task queue handles independent inference. This is a development preview.

**Measured example.** With SmolLM2 135M Q4_K_M, the desktop GPU decoded about 738 tokens/s alone. The default USB split assigned 18 layers to the GPU and 13 to a phone, yielding about 34 tokens/s. Use local inference for this workload. The experiment proves placement and computation across devices. Larger models need new measurements.

## Network scheduling preview

Launch `LocalAICluster.cmd` on the prepared Windows host and open **多机调度**. [Pair and configure the workers](docs/MESH.md) before sending the pinned sample. The host measures approved USB and on-link LAN routes before automatically falling back to a paired Tailscale route for either mode. An independent job executes on one remote CPU. Joint mode checks actual graph work on every selected peer. A lost connection triggers bounded whole-request retries. [See the acceptance matrix](docs/TESTING.md) for physical Windows and Android results and outstanding WAN checks. Use APK version code 6 or newer for one-touch startup and automatic address sharing.

## Three-device inference

[Compare the six measured configurations](docs/TESTING.md). The latest [Android standby app](docs/ANDROID_CLIENT.md) provides user-started visible continuous operation with one start button. With the paired Windows worker and the authorized phone already active, run `python -m benchmark.trio trio` for the default split. The desktop, laptop and phone received 10, 15 and 6 layers. Both remote links performed graph operations. The small sample remained faster on local CUDA. Multi-day availability remains unverified.

## Windows laptop worker

Use the same `LocalAICluster-Node.exe` on both PCs. Choose **提供算力** to start the laptop CPU worker and **连接节点** on the desktop to connect by private IPv4. Compare the peer codes on both screens. Pairing survives restart. Closing the app stops the endpoint. No Python or SSH is needed on the laptop. See [build and usage guide in Chinese](docs/WINDOWS_NODE.md) and [network details](docs/NETWORK.md). [Physical two-PC inference](docs/TESTING.md) passed with 16 layers on the desktop GPU and 15 on the laptop CPU. Equal weighting decoded at 12.61 tok/s. The fastest tested joint split reached 35.93 tok/s with just the output layer on the laptop. Local CUDA reached 778.41 tok/s on the same small model.

Both [Windows](docs/WINDOWS_NODE.md) and [Android](docs/ANDROID_CLIENT.md) estimate CPU and memory budgets by default. Windows offers manual adjustment before starting. Android uses conservative estimates when CPU headroom is unavailable. Running worker settings stay fixed until stopped.

## Quick start

Use a trusted Windows x64 machine with Python 3.12, Node 20 and npm 10. From the project root in PowerShell run the following.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
npm.cmd --prefix apps/dashboard ci --prefer-offline --ignore-scripts --no-audit --no-fund
.\.venv\Scripts\python.exe -m api.web
```

Open [the local dashboard](http://127.0.0.1:8765/). Enter the temporary value from `.private/dashboard.key`. No model is started by default. Stop with Ctrl+C. Keep this directory private and restrict access to trusted local users. [Control interface and MCP](docs/CONTROL.md) describes explicit sample modes and the 17 allowed operations.

## Run experiments

- [Check the environment](docs/ENVIRONMENT.md) and [build the Windows runtime](docs/WINDOWS.md) from a pinned llama.cpp archive. Use `--sample` only if authorized to download or run the fixture as described by each command.
- [Android USB](docs/ANDROID_USB.md) covers standalone and split testing. [Android client](docs/ANDROID_CLIENT.md) covers the native test APK, Kotlin/JNI AAR and HBuilderX Vue/UTS bundle.
- [Network and placement](docs/NETWORK.md) covers Windows connections and advisory scheduling. [Discovery](docs/DISCOVERY.md) is opt-in. No raw RPC on LAN or WAN.
- [Engine adapters](docs/ENGINES.md) include independent Ollama and Strata protocol tests. Neither was used for the measurements. [Controlled tool demo](docs/CONTROLLED.md) limits changes to a temporary exercise.

Read [security limits](SECURITY.md) and [architecture](docs/ARCHITECTURE.md). See [testing](docs/TESTING.md) for separate physical, loopback and fixture results. The public tree contains no model weights, runtime binaries, private setup or hardware logs.

[Windows local preview](docs/PREVIEW.md), [USB link measurement](docs/USB_LINK.md), enrollment and revocation are available. The dashboard requires explicit --allow-sample or --usb-test flags for operator actions.
