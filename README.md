# LocalAICluster

Experimental Windows and Android inference cluster. The goal is to compare independent jobs with llama.cpp layer splitting over measured links. No raw RPC exposure to the LAN or Internet.

**Milestone 0** · Host toolchain and authorized USB discovery verified. Multi-device inference is pending. See [status](docs/STATUS.md), [architecture](docs/ARCHITECTURE.md), [tests](docs/TESTING.md) and [中文](README.zh-CN.md).

Start with Python 3.12 and run `python -m unittest discover -s tests -v`. Use the [environment checklist](docs/ENVIRONMENT.md) before provisioning a node. Keep runtime data under `.private/`.

[Windows builds and benchmarks](docs/WINDOWS.md) now cover CPU and loopback RPC. Follow the dependency installation step before running the full test suite.

[Android USB](docs/ANDROID_USB.md) now supports ARM64 smoke tests. CUDA and phone CPU layer placement verified on one device. Local GPU won the small prompt test.

[Network tools](docs/NETWORK.md) add paired SSH forwarding, a private Windows CPU worker invitation and bounded TCP measurement. WAN RPC is disabled.

[Build the Android test APK and uni-app bundle](docs/ANDROID_CLIENT.md). A custom base still needs testing.

[Placement](docs/NETWORK.md) uses measured link and device inputs. Power mode requires measured watts.

[Queued engine jobs](docs/ENGINES.md) and a [controlled repair demo](docs/CONTROLLED.md) are available. Ollama and Strata have fixture coverage only.

User-started Android foreground service verified with CUDA. [Scoped mDNS](docs/DISCOVERY.md) has loopback coverage.
