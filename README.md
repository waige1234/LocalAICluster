# LocalAICluster

Experimental Windows and Android inference cluster. The goal is to compare independent jobs with llama.cpp layer splitting over measured links. No raw RPC exposure to the LAN or Internet.

**Milestone 0** · Host toolchain and authorized USB discovery verified. Multi-device inference is pending. See [status](docs/STATUS.md), [architecture](docs/ARCHITECTURE.md), [tests](docs/TESTING.md) and [中文](README.zh-CN.md).

Start with Python 3.12 and run `python -m unittest discover -s tests -v`. Use the [environment checklist](docs/ENVIRONMENT.md) before provisioning a node. Keep runtime data under `.private/`.
