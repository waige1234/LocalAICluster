"""Fetch pinned, hash-checked inputs. No installation or model execution."""
import argparse
import hashlib
from pathlib import Path
import shutil
import tarfile
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1] / ".private"
REV = "7b923e60af99239b876f33c192b736623ab573cf"
SOURCE = f"https://codeload.github.com/ggml-org/llama.cpp/tar.gz/{REV}"
ARCHIVE_HASH = "f9de435f3b356d0be32198a3db551c100dcf2f6a4c85afb9c0f69a986a422fc0"
MODEL = ("https://huggingface.co/bartowski/SmolLM2-135M-Instruct-GGUF/resolve/"
         "09816acd5d99df7be770d85ea30822623dab342c/SmolLM2-135M-Instruct-Q4_K_M.gguf")
MODEL_HASH = "2e8040ceae7815abe0dcb3540b9995eaa1fa0d2ca9e797d0a635ae4433c68c2d"


def fetch(path, url, digest):
    path.parent.mkdir(parents=True, exist_ok=True)
    src = path if path.exists() else path.with_suffix(path.suffix + ".partial")
    if src != path:
        with urlopen(url, timeout=120) as response, src.open("wb") as out:
            shutil.copyfileobj(response, out)
    with src.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != digest:
            raise ValueError(f"Unexpected digest for {path.name}")
    if src != path:
        src.rename(path)


def prepare():
    ROOT.mkdir(parents=True, exist_ok=True)
    archive = ROOT / "llama.tar.gz"
    fetch(archive, SOURCE, ARCHIVE_HASH)
    src = ROOT / ("llama.cpp-" + REV)
    if not src.exists():
        with tarfile.open(archive) as f:
            f.extractall(ROOT, filter="data")
    # Work around MSVC 19.38 C1001 when resolving nested braced overloads.
    # Keep the upstream initializer_list overload explicit. No runtime changes.
    path = src / "common/peg-parser.h"
    text = path.read_bytes()
    before = b"return through(content, { { delimiter } });"
    after = b"return through(content, std::initializer_list<common_peg_until_branch>{ { delimiter } });"
    if text.count(before) == 1:
        path.write_bytes(text.replace(before, after))
    elif after not in text:
        raise RuntimeError("Unexpected upstream header")
    return src


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--sample", action="store_true", help="Also fetch 105 MB Apache-2.0 test GGUF")
    if cli.parse_args().sample:
        fetch(ROOT / "smol.gguf", MODEL, MODEL_HASH)
    print(prepare().name)
