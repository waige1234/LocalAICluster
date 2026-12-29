"""Build a private CPU development preview from the reviewed Git index."""
import hashlib
import io
import json
from pathlib import Path
import subprocess
from zipfile import ZipFile, ZIP_DEFLATED

from scripts.check_public import main as review
from scripts.fetch_runtime import REV, ROOT


def collect():
    if review() != 0:
        raise RuntimeError("Empty or invalid index")
    subprocess.run(["git", "diff", "--cached", "--quiet", "HEAD"], check=True)
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    source = subprocess.check_output(["git", "archive", "--format=zip", commit])
    with ZipFile(io.BytesIO(source)) as archive:
        files = {n: archive.read(n) for n in archive.namelist()
                 if not n.endswith("/") and not n.startswith(".github/")}
    vue = Path("apps/dashboard/node_modules/vue")
    meta = json.loads((vue / "package.json").read_text(encoding="utf8"))
    if meta["version"] != "3.5.22":
        raise ValueError("Install the locked dashboard runtime")
    for path in ("dist/vue.global.prod.js", "LICENSE"):
        files[(vue / path).as_posix()] = (vue / path).read_bytes()
    upstream = ROOT / ("llama.cpp-" + REV)
    for name in ("ggml-rpc-server.exe", "llama-server.exe"):
        file = ROOT / "cpu/bin" / name
        if file.is_symlink() or file.read_bytes()[:2] != b"MZ":
            raise ValueError("Build the Windows CPU runtime first")
        files[".private/cpu/bin/" + name] = file.read_bytes()
    for path in [upstream / "LICENSE", *sorted((upstream / "licenses").glob("LICENSE-*")),
                 *sorted((upstream / "vendor").rglob("LICENSE*"))]:
        files["notices/" + path.relative_to(upstream).as_posix()] = path.read_bytes()
    notices = (upstream / "ggml/src/ggml-cpu/llamafile/sgemm.cpp").read_bytes().splitlines()
    files["notices/sgemm.txt"] = b"\n".join(notices[:21])
    audio = (upstream / "vendor/miniaudio/miniaudio.h").read_bytes()
    files["notices/miniaudio.txt"] = audio[audio.rindex(b"ALTERNATIVE 2 - MIT No Attribution"):]
    files["notices/sha1.txt"] = b"Public domain implementation by Steve Reid."
    manifest = {n: hashlib.sha256(data).hexdigest() for n, data in files.items()}
    files["manifest.json"] = json.dumps({"commit": commit, "files": manifest},
                                        sort_keys=True, indent=2).encode()
    return commit, files


def verify(path):
    with ZipFile(path) as archive:
        report = json.loads(archive.read("manifest.json"))
        names = set(archive.namelist())
        if names != set(report["files"]) | {"manifest.json"} or len(names) != len(archive.namelist()):
            raise ValueError("Invalid inventory")
        for name, digest in report["files"].items():
            if name.startswith(".private/") and name not in (
                ".private/cpu/bin/ggml-rpc-server.exe", ".private/cpu/bin/llama-server.exe"
            ):
                raise ValueError("Unexpected private entry")
            if hashlib.sha256(archive.read(name)).hexdigest() != digest:
                raise ValueError("Hash mismatch")
        return len(names)


if __name__ == "__main__":
    revision, sources = collect()
    target = Path("dist") / f"LocalAICluster-win-x64-preview-{revision[:8]}.zip"
    target.parent.mkdir(exist_ok=True)
    with ZipFile(target, "x", compression=ZIP_DEFLATED, compresslevel=6) as package:
        for name, data in sources.items():
            package.writestr(name, data)
    print(target.name, verify(target), "entries verified")
