"""Create a separate pinned source tree for the portable single-peer worker."""
from pathlib import Path
import subprocess
import tarfile
from scripts.fetch_runtime import ARCHIVE_HASH, SOURCE, REV, ROOT, fetch


def prepare():
    archive = ROOT / "llama.tar.gz"
    fetch(archive, SOURCE, ARCHIVE_HASH)
    base = ROOT / "desktop"
    src = base / ("llama.cpp-" + REV)
    if not src.exists():
        with tarfile.open(archive) as tar:
            tar.extractall(base, filter="data")
    cpp = src / "ggml/src/ggml-rpc/ggml-rpc.cpp"
    head = b"bool rpc_server::comm_init(const rpc_msg_comm_init_req & request, rpc_msg_comm_init_rsp & response) {"
    content = cpp.read_bytes()
    block = head + b"\n    response.ok = 0; return true; // Single peer only"
    if content.count(head) != 1:
        raise ValueError("Recheck the pinned RPC protocol")
    if block not in content:
        cpp.write_bytes(content.replace(head, block))
    # Use only upstream file names in assertion messages, never local build paths.
    for folder in (src / "ggml", src / "tools/rpc"):
        for path in folder.rglob("*"):
            if path.suffix not in (".c", ".cpp", ".h", ".hpp", ".inc"):
                continue
            raw = path.read_bytes()
            if b"__FILE__" in raw:
                path.write_bytes(raw.replace(b"__FILE__", b'"' + path.name.encode() + b'"'))
    # MSVC 19.38 ignores /arch:SSE4.2. Keep ggml's explicit intrinsic selection.
    cmake = src / "ggml/src/ggml-cpu/CMakeLists.txt"
    flag = b"list(APPEND ARCH_FLAGS /arch:SSE4.2)"
    if flag in cmake.read_bytes():
        cmake.write_bytes(cmake.read_bytes().replace(flag, b"# baseline x64 with SSE4.2 intrinsics"))
    output = base / "build"
    opts = ["-D" + key + "=OFF" for key in (
        "BUILD_SHARED_LIBS", "GGML_NATIVE", "GGML_CUDA", "GGML_OPENMP", "GGML_CCACHE",
        "GGML_BMI2", "GGML_AVX2", "GGML_AVX", "GGML_F16C", "GGML_FMA", "GGML_AVX512",
        "LLAMA_BUILD_TESTS", "LLAMA_BUILD_EXAMPLES", "LLAMA_BUILD_SERVER", "LLAMA_BUILD_APP",
        "LLAMA_OPENSSL", "LLAMA_BUILD_UI", "LLAMA_USE_PREBUILT_UI", "LLAMA_SUBPROCESS")]
    subprocess.run(["cmake", "-S", src, "-B", output, "-G", "Ninja",
                    "-DCMAKE_BUILD_TYPE=Release", "-DGGML_RPC=ON",
                    "-DCMAKE_POLICY_DEFAULT_CMP0091=NEW",
                    "-DCMAKE_MSVC_RUNTIME_LIBRARY=MultiThreaded", *opts], check=True)
    subprocess.run(["cmake", "--build", output, "--clean-first", "--parallel", "3",
                    "--target", "ggml-rpc-server", "llama"], check=True)
    build_task()
    if str(ROOT).lower().encode() in (output / "bin/ggml-rpc-server.exe").read_bytes().lower():
        raise RuntimeError("Native artifact contains private build path")
    deps = subprocess.check_output(["dumpbin", "/dependents", output / "bin/ggml-rpc-server.exe"])
    libraries = {row.strip().upper() for row in deps.splitlines() if row.upper().endswith(b".DLL")}
    if not libraries or libraries - {b"ADVAPI32.DLL", b"KERNEL32.DLL", b"WS2_32.DLL"}:
        raise RuntimeError("Unexpected native runtime dependency")


def build_task():
    src = ROOT / "desktop" / ("llama.cpp-" + REV)
    out = ROOT / "desktop/build"
    ggml = out / "ggml/src"
    subprocess.run(["cl", "/nologo", "/MT", "/O2", "/EHsc", "/std:c++17",
                    "/I", src / "include", "/I", src / "ggml/include",
                    ROOT.parent / "nodes/generate.cpp", "src/llama.lib", ggml / "ggml.lib",
                    ggml / "ggml-base.lib", ggml / "ggml-cpu.lib", ggml / "ggml-rpc/ggml-rpc.lib",
                    "ws2_32.lib", "advapi32.lib", "/Fe:bin/task.exe"], cwd=out, check=True)


if __name__ == "__main__":
    prepare()
