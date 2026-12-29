# Private inventory template

Copy into .private before filling. Never commit real observations or identifying screenshots.

|Component|Installed and version|Path and PATH|Command|Actual result|Gap or next step|
|---|---|---|---|---|---|
|OS, CPU, RAM, disk and GPU| | |Get-CimInstance, nvidia-smi, nvcc --version| | |
|Git and optional gh| | |git --version, gh --version| | |
|Python 3.12, pip, venv| | |python -m pip --version, python -m venv .venv| | |
|MSVC, CUDA, CMake, Ninja| | |vswhere, compile and run a tiny kernel| | |
|Node, npm, HBuilderX| | |node --version, npm --version, IDE metadata| | |
|Android Studio, JDK, Gradle, SDK, NDK, ADB| | |java -version, gradle --version, adb devices -l| | |
|Installed engines, GGUF and MCP| | |Check allowlisted metadata, processes and listening ports only| | |
|LAN, Wi-Fi, USB, SSH, VPN| | |Get-NetAdapter, ssh -V, check device authorization| | |

Start with x64 Windows and an ARM64 phone. Verify free resources before building. Use CPU-only where CUDA is unavailable. Do not install duplicate SDKs or change global PATH.
