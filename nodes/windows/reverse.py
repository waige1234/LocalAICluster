"""One-time Windows CPU worker invitation. Only the SSH listener can face a LAN."""
import argparse
import asyncio
from dataclasses import asdict, dataclass
from ipaddress import IPv4Address
import json
from pathlib import Path
import secrets
import time
import zipfile

import asyncssh

from transport.security.ssh import _PRIVATE

ROOT = Path(__file__).resolve().parents[2]
SOURCE = "llama.cpp-7b923e60af99239b876f33c192b736623ab573cf"
LOCAL = "127.0.0.1"
REVERSE_PORT = 50062
WORKER = "ggml-rpc-server.exe"
USER = "lac-worker"


@dataclass(frozen=True)
class Invitation:
    bind: str
    peer: str
    port: int = 50063

    def __post_init__(self):
        for raw in (self.bind, self.peer):
            address = IPv4Address(raw)
            if raw != str(address) or raw != LOCAL and not any(address in net for net in _PRIVATE):
                raise ValueError("use a private IPv4 address")
        if LOCAL in (self.bind, self.peer) and self.bind != self.peer:
            raise ValueError("loopback is only allowed for a local test")
        if type(self.port) is not int or not 1024 <= self.port <= 65535 or self.port in (50052, REVERSE_PORT):
            raise ValueError("invalid SSH port")


def _launcher(invitation):
    # ASCII only. Relative filenames keep spaces and Unicode out of ssh arguments.
    args = (
        "-F NUL -N -T -a -x -n -o BatchMode=yes -o IdentitiesOnly=yes "
        "-o IdentityAgent=none -o PreferredAuthentications=publickey "
        "-o HostKeyAlgorithms=ssh-ed25519 -o StrictHostKeyChecking=yes "
        "-o UserKnownHostsFile=known_hosts -o GlobalKnownHostsFile=NUL "
        "-o UpdateHostKeys=no -o ExitOnForwardFailure=yes -o ConnectTimeout=10 "
        "-o ServerAliveInterval=10 -o ServerAliveCountMax=2 "
        "-i __IDENTITY__ -R 127.0.0.1:50062:127.0.0.1:50052 "
        f"-p {invitation.port} -l {USER} {invitation.bind}"
    )
    ps = r"""
$ErrorActionPreference='Stop';
$rpc=$null; $tunnel=$null; $tempKey=$null; $code=1;
function Start-LacChild([string]$file,[string]$options) {
    $info=New-Object System.Diagnostics.ProcessStartInfo;
    $info.FileName=$file;
    $info.Arguments=$options;
    $info.UseShellExecute=$false;
    $info.WorkingDirectory=(Get-Location).ProviderPath;
    return [System.Diagnostics.Process]::Start($info);
}
try {
    $ssh=Join-Path $env:SystemRoot 'System32\OpenSSH\ssh.exe';
    if(!(Test-Path -LiteralPath $ssh)){throw 'Windows OpenSSH Client required'};
    $exe=(Resolve-Path -LiteralPath '.\ggml-rpc-server.exe').ProviderPath;
    $sid=[Security.Principal.WindowsIdentity]::GetCurrent().User;
    $acl=New-Object System.Security.AccessControl.FileSecurity;
    $acl.SetAccessRuleProtection($true,$false);
    $acl.AddAccessRule([Security.AccessControl.FileSystemAccessRule]::new($sid,'FullControl','Allow'));
    $name='identity-'+[guid]::NewGuid().ToString('N')+'.key';
    $file=Join-Path (Get-Location).ProviderPath $name;
    $stream=[IO.FileStream]::new($file,[IO.FileMode]::CreateNew,[Security.AccessControl.FileSystemRights]::Write,[IO.FileShare]::None,4096,[IO.FileOptions]::None,$acl);
    $tempKey=$file;
    try {
        $bytes=[IO.File]::ReadAllBytes((Resolve-Path -LiteralPath '.\client.key').ProviderPath);
        $stream.Write($bytes,0,$bytes.Length);
    } finally {$stream.Dispose()};
    $env:GGML_RPC_NO_COMM='1';
    $rpc=Start-LacChild $exe '-H 127.0.0.1 -p 50052 -t 2';
    $listening=$false;
    for($i=0;$i -lt 15;$i++){
        Start-Sleep -Milliseconds 200;
        if($rpc.HasExited){throw 'Worker stopped. Check x64 VC++ runtime and TCP port 50052'};
        $rows=@(Get-NetTCPConnection -OwningProcess $rpc.Id -LocalPort 50052 -State Listen -ErrorAction SilentlyContinue);
        if($rows.Count -eq 1 -and $rows[0].LocalAddress -eq '127.0.0.1'){$listening=$true;break};
    };
    if(!$listening){throw 'Cannot verify worker loopback listener'};
    Write-Host 'Opening the temporary cluster connection. Keep this window open. Ctrl+C stops it.';
    $tunnel=Start-LacChild $ssh ('__OPTIONS__'.Replace('__IDENTITY__',$name));
    $timer=[Diagnostics.Stopwatch]::StartNew();
    while(!$tunnel.WaitForExit(500)){
        if($rpc.HasExited -or $timer.Elapsed.TotalSeconds -gt 1800){throw 'Worker stopped or time limit reached'};
    };
    $code=$tunnel.ExitCode;
} catch {Write-Host $_.Exception.Message}
finally {
    foreach($child in @($tunnel,$rpc)){
        if($child -and !$child.HasExited){$child.Kill();$child.WaitForExit()};
    };
    if($tempKey){[IO.File]::Delete($tempKey)};
};
exit $code;
"""
    combined = " ".join(ps.replace("__OPTIONS__", args).split())
    lines = [
        "@echo off", "setlocal DisableDelayedExpansion", 'pushd "%~dp0" || exit /b 1',
        r'"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -NonInteractive -Command "' + combined + '"',
        "set result=%errorlevel%", "popd", 'if not "%result%"=="0" echo Session closed or failed.',
        "exit /b %result%", "",
    ]
    return "\r\n".join(lines).encode("ascii")


def prepare(invitation: Invitation, root: Path = ROOT) -> Path:
    """Create the private package once. Never copy the SSH host key into it."""
    private = root / ".private"
    worker = private / "cpu" / "bin" / WORKER
    upstream = private / SOURCE
    artifacts = [(worker, WORKER), (root / "LICENSE", "LICENSE"),
                 (upstream / "LICENSE", "LICENSE-llama.cpp")]
    artifacts.extend((path, "licenses/" + path.name)
                     for path in sorted((upstream / "licenses").glob("LICENSE-*")))
    if not all(path.is_file() for path, _ in artifacts):
        raise FileNotFoundError("missing CPU build or license")
    session = private / "session"
    package = private / "laptop.zip"
    if package.exists() or (session / "current").exists():
        raise FileExistsError("an invitation already exists")
    host = asyncssh.generate_private_key("ssh-ed25519")
    client = asyncssh.generate_private_key("ssh-ed25519")
    folder = session / secrets.token_hex(12)
    folder.mkdir(mode=0o700, parents=True)
    (folder / "host.key").write_bytes(host.export_private_key())
    (folder / "client.pub").write_bytes(client.export_public_key())
    (folder / "session.json").write_text(json.dumps({
        **asdict(invitation), "expires": time.time() + 3600,
    }), encoding="ascii")
    with zipfile.ZipFile(package, "x", zipfile.ZIP_DEFLATED) as archive:
        for path, name in artifacts:
            archive.write(path, name)
        notice = upstream / "ggml" / "src" / "ggml-cpu" / "llamafile" / "sgemm.cpp"
        text = notice.read_text("utf-8").splitlines()[:21]
        if not text[0].startswith("// Copyright") or not text[-1].endswith("SOFTWARE."):
            raise ValueError("review changed llamafile license")
        archive.writestr("licenses/LICENSE-llamafile", "\n".join(text) + "\n")
        archive.writestr("client.key", client.export_private_key())
        archive.writestr("known_hosts", f"[{invitation.bind}]:{invitation.port} ".encode()
                         + host.export_public_key())
        archive.writestr("start.cmd", _launcher(invitation))
    with (session / "current").open("x", encoding="ascii") as pointer:
        pointer.write(folder.name)
    return package


class _Gate:
    def __init__(self, peer, client_key):
        self.peer = peer
        self.client_key = client_key
        self.active = None
        self.done = asyncio.Event()
        self.authenticated = False
        self.requested = False


class _Receiver(asyncssh.SSHServer):
    """AsyncSSH denies shell, command, direct, Unix and other channels by default."""
    def __init__(self, gate):
        self.gate = gate
        self.connection = None

    def connection_made(self, conn):
        self.connection = conn
        if (conn.get_extra_info("peername")[0] != self.gate.peer
                or self.gate.active is not None or self.gate.authenticated):
            conn.abort()
            return
        self.gate.active = conn

    def connection_lost(self, exc):
        if self.connection is self.gate.active:
            self.gate.active = None
            if self.gate.authenticated:
                self.gate.done.set()

    def public_key_auth_supported(self):
        return True

    def validate_public_key(self, username, key):
        return (self.connection is self.gate.active and username == USER
                and key == self.gate.client_key)

    def auth_completed(self):
        self.gate.authenticated = True
        print("AUTHORIZED", flush=True)

    def server_requested(self, listen_host, listen_port):
        if (not self.gate.authenticated or self.connection is not self.gate.active
                or self.gate.requested or (listen_host, listen_port) != (LOCAL, REVERSE_PORT)):
            return False
        self.gate.requested = True
        return True


async def serve(invitation: Invitation, ttl: int = 900, root: Path = ROOT, *, ready=None):
    if type(ttl) is not int or not 1 <= ttl <= 1800:
        raise ValueError("lifetime must be between 1 and 1800 seconds")
    session = root / ".private" / "session"
    pointer = session / "current"
    name = pointer.read_text("ascii")
    if len(name) != 24 or any(ch not in "0123456789abcdef" for ch in name):
        raise ValueError("invalid session")
    folder = session / name
    metadata = json.loads((folder / "session.json").read_text("ascii"))
    if metadata.pop("expires") < time.time() or metadata != asdict(invitation):
        raise ValueError("expired or mismatched invitation")
    gate = _Gate(invitation.peer, asyncssh.read_public_key(folder / "client.pub"))
    host_file = folder / "host.key"
    host = asyncssh.read_private_key(host_file)
    with (folder / "used").open("x"):
        pass
    try:
        async with asyncssh.listen(
            invitation.bind, invitation.port, config=None, server_factory=lambda: _Receiver(gate),
            server_host_keys=[host], public_key_auth=True, password_auth=False,
            # Skip FQDN lookup on offline/VPN adapters. GSS is disabled.
            kbdint_auth=False, host_based_auth=False, gss_auth=False, gss_kex=False, gss_host=None,
            agent_forwarding=False, x11_forwarding=False, allow_pty=False, allow_scp=False,
            login_timeout=10, keepalive_interval=10, keepalive_count_max=2, max_startups=3,
        ):
            print("READY", flush=True)
            if ready is not None:
                ready.set()
            try:
                await asyncio.wait_for(gate.done.wait(), timeout=ttl)
            except TimeoutError:
                print("EXPIRED", flush=True)
            finally:
                # asyncio 3.12 waits for accepted connections in server.wait_closed.
                # End the authenticated transport before leaving the listener context.
                gate.authenticated = True
                if gate.active is not None:
                    conn = gate.active
                    conn.close()
                    try:
                        await asyncio.wait_for(conn.wait_closed(), 3)
                    except TimeoutError:
                        conn.abort()
    finally:
        host_file.unlink(missing_ok=True)
        pointer.unlink(missing_ok=True)
        print("CLOSED", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["prepare", "serve"])
    parser.add_argument("--bind", required=True)
    parser.add_argument("--peer", required=True)
    parser.add_argument("--port", type=int, default=50063)
    parser.add_argument("--ttl", type=int, default=900)
    args = parser.parse_args()
    invitation = Invitation(args.bind, args.peer, args.port)
    if args.action == "prepare":
        prepare(invitation)
        print("Private package prepared. Transfer laptop.zip only to the authorized worker.")
    else:
        asyncio.run(serve(invitation, args.ttl))


if __name__ == "__main__":
    main()
