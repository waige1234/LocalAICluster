# Windows x64 development preview

This local preview runs from a checkout or an extracted private ZIP. It requires Windows x64 with SSE4.2 and the Visual C++ x64 and OpenMP runtimes, Python 3.12 and the packages pinned in requirements.txt. It contains no Python interpreter, CUDA toolkit, APK, weights, personal configuration or signing material. The ZIP includes the built CPU executables, Vue browser runtime and license files. A checkout additionally needs the npm step in the README.

1. Extract to a private, writable directory. In the root, use `python -m venv .venv` and `.\.venv\Scripts\python.exe -m pip install -r requirements.txt` once. Reuse an existing project environment when already installed.
2. Double-click LocalAICluster.cmd. Use the dashboard address shown in the console. Read the temporary value locally from .private/dashboard.key and enter it in the password field. Never send this value with reports. Stop with Ctrl+C before closing the console.
3. For an authorized CPU test with the specified model, first use `python scripts/fetch_runtime.py --sample` to verify the source and sample, then `.\.venv\Scripts\python.exe -m api.web --cpu --allow-sample`. Select a thread count and load the sample. Other CLI modes are documented in [control](CONTROL.md).
4. To reproduce the ZIP locally, build the CPU programs and install the locked Vue dependencies. Review HEAD and licenses. Run `python -m scripts.package_preview` from the repository root and keep the artifact under ignored dist. The manifest lists each file digest for integrity checks. It does not authenticate the publisher.

This is a local test bundle only. Public binary releases require separate artifact, third-party notice, signing and hardware review. The live development environment has its own local test APK with an independent temporary Android signing identity.
