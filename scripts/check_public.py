"""Inspect the exact Git index, without displaying matching content."""
import re
import subprocess
import sys
from pathlib import PurePosixPath

DENY = re.compile(r"(^|/)(\.private|\.venv|\.env[^/]*|data|backups|logs|models|node_modules|build|dist|local\.properties)(/|$)|\.(gguf|safetensors|bin|pfx|pem|jks|key|keystore|sqlite\w*|db|zip|aar|apk|log|jsonl|exe|dll|so)$", re.I)
PRIVATE = re.compile(rb"(?i)(?:[a-z]:[\\/](?:users|program files|workspace|guowairuanjian|huanjingbianliang)[\\/]|(?:10\.\d{1,3}|192\.168|172\.(?:1[6-9]|2\d|3[01]))\.\d{1,3}\.\d{1,3}\b|-----BEGIN [A-Z ]*PRIVATE KEY-----|gh[pousr]_[a-z0-9]{26,}|github_pat_[a-z0-9_]{20,}|sk-[a-z0-9_-]{25,})")


def unsafe(name, data):
    return (DENY.search(name) or PurePosixPath(name).is_absolute() or len(data) > 512_000
            or b"\0" in data or PRIVATE.search(data) or PRIVATE.search(name.encode()))


def inspect_index(entries):
    """Read via one batch process. Reject oversized entries before loading them."""
    with subprocess.Popen(["git", "cat-file", "--batch"], stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE) as git:
        try:
            for entry in entries:
                meta, name = entry.split(b"\t", 1)
                mode, oid, stage = meta.split()
                if mode not in (b"100644", b"100755") or stage != b"0":
                    raise ValueError("unsupported index entry")
                git.stdin.write(oid + b"\n")
                git.stdin.flush()
                hash_read, kind, raw = git.stdout.readline().split()
                size = int(raw)
                if kind != b"blob" or hash_read != oid or not 0 <= size <= 512_000:
                    raise ValueError("invalid or oversized blob")
                data = git.stdout.read(size)
                if len(data) != size or git.stdout.read(1) != b"\n" or unsafe(name.decode(), data):
                    raise ValueError("rejected index content")
        except BaseException:
            git.kill()
            raise
        finally:
            git.stdin.close()
    if git.returncode:
        raise ValueError("incomplete batch")


def main():
    files = subprocess.check_output(["git", "ls-files", "--stage", "-z"]).split(b"\0")
    if len(files) < 2:
        return 1
    inspect_index(filter(None, files))
    print(f"Checked {len(files)-1} index entries")
    return 0


if __name__ == "__main__":
    sys.exit(main())
