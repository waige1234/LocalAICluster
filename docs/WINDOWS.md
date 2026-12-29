# Windows runtime

Start from a trusted single-user checkout. In an x64 Visual Studio developer prompt with Python 3.12, Ninja, CMake and the CUDA Toolkit available, run PowerShell from the project root. On exFAT, verify the directory owner yourself first. If Git reports missing ownership, scope the exact trusted path to the current process. Do not trust all folders.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
python scripts/fetch_runtime.py --sample
.\nodes\windows\build.ps1 -CPU
.\nodes\windows\build.ps1 -Architecture native
.\.venv\Scripts\python.exe -m benchmark.run local --cpu
.\.venv\Scripts\python.exe -m benchmark.run loopback --cpu
```

Use the CPU build for a laptop without CUDA. Add `-WorkerOnly` for a CPU worker. The Windows control host needs llama-server. Omit `--cpu` after building the CUDA host for the first visible CUDA device. Verified toolchain selection for CUDA 12.1 uses the x64 vcvars batch file with `-vcvars_ver=14.38`. Use a fresh build directory for other toolchains.

The fetch script pins the upstream archive and test model, validates both SHA-256 digests and disambiguates a single initializer list in the extracted PEG header for MSVC 19.38. The upstream engine is external. Do not modify or replace extracted sources under a trusted checkout. The sample is the only model accepted by the benchmark.

The worker binds IPv4 loopback. Only one remote backend is supported per run. No multi-server collectives. Use only on isolated, trusted machines. The laptop profile expects an already authenticated reverse SSH forward. A port alone proves no identity. Never run a benchmark against an unverified forward. The experimental protocol has no application authentication.

The private report includes repeated latency and throughput, GPU system memory samples (other programs included), host RSS, layer assignments, graph dispatches and completion digests. Debug logs can contain the fixed sample and generated text. Do not use private prompts with debug logging. Startup covers process launch through readiness, excludes tunnel setup and does not imply cold OS caches.
