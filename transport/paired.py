"""Transport identities shared with the Windows GUI and the physical USB phone."""
from __future__ import annotations

import hashlib
import hmac
import os
from pathlib import Path
import re
import secrets
import socket
import ssl
import tempfile

from cryptography.hazmat.primitives import hashes, serialization as ser
from cryptography.hazmat.primitives.serialization import pkcs12
from transport.usb import UsbTransport

PACKAGE = "org.localaicluster.worker.standby"


def folder():
    return Path(os.environ["LOCALAPPDATA"]) / "LocalAICluster/Node"


def read(name):
    import win32crypt
    return win32crypt.CryptUnprotectData((folder() / name).read_bytes(), None, None, None, 0)[1]


def pin(peer):
    if peer not in ("phone", "laptop"):
        raise ValueError
    value = read("phone.bin" if peer == "phone" else "peer.bin").decode("ascii").lower()
    if not re.fullmatch("[0-9a-f]{64}", value):
        raise PermissionError
    return value


def addresses(peer, expected):
    """Only use private hints tied to this exact certificate."""
    if peer not in ("phone", "laptop"):
        raise ValueError
    try:
        old, lan, overlay = read("routes-" + peer + ".bin").decode("ascii").split("|")
        if hmac.compare_digest(expected, old) and old:
            return lan, overlay
    except (FileNotFoundError, ValueError):
        pass
    if peer == "laptop":
        try:
            mode, address, _ = read("settings.bin").decode("ascii").split("|")
            if mode == "host":
                return ("", address) if address.startswith("100.") else (address, "")
        except (FileNotFoundError, ValueError):
            pass
    return "", ""


def remember(peer, expected, lan, overlay):
    import win32crypt
    if not hmac.compare_digest(expected, pin(peer)):
        raise PermissionError
    old_lan, old_wan = addresses(peer, expected)
    path = folder() / ("routes-" + peer + ".bin")
    current = lan or old_lan, overlay or old_wan
    if current == (old_lan, old_wan) and path.exists():
        return
    data = "|".join((expected, *current)).encode("ascii")
    protected = win32crypt.CryptProtectData(data, None, None, None, None, 0)
    tmp = path.with_suffix("." + secrets.token_hex(12))
    try:
        with tmp.open("xb") as out:
            out.write(protected)
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def identity():
    key, cert, _ = pkcs12.load_key_and_certificates(read("identity.bin"), b"")
    return key, cert, cert.fingerprint(hashes.SHA256()).hex()


def client():
    key, cert, _ = identity()
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.minimum_version = ctx.maximum_version = ssl.TLSVersion.TLSv1_2
    ctx.check_hostname = False
    # Self-signed peers. Channel checks the exact DER pin before any application bytes.
    ctx.verify_mode = ssl.CERT_NONE
    secret = secrets.token_bytes(32).hex().encode()
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "client.pem"
        path.write_bytes(cert.public_bytes(ser.Encoding.PEM) + key.private_bytes(
            ser.Encoding.PEM, ser.PrivateFormat.PKCS8, ser.BestAvailableEncryption(secret)))
        ctx.load_cert_chain(str(path), password=secret)
    return ctx


def verify(der, expected):
    from cryptography import x509
    from datetime import datetime, timezone
    if not der or not hmac.compare_digest(hashlib.sha256(der).hexdigest(), expected):
        raise PermissionError
    cert = x509.load_der_x509_certificate(der)
    if not cert.not_valid_before_utc <= datetime.now(timezone.utc) <= cert.not_valid_after_utc:
        raise PermissionError


def usb_identity(device, code):
    """Verify the physical handset's displayed code against its live TLS certificate."""
    if not re.fullmatch("[a-fA-F0-9]{16}", code):
        raise ValueError
    with device.forward(50055) as port, socket.create_connection(("127.0.0.1", port), timeout=7) as raw:
        with client().wrap_socket(raw, server_hostname="LocalAICluster") as channel:
            der = channel.getpeercert(binary_form=True)
            digest = hashlib.sha256(der).hexdigest()
            if not hmac.compare_digest(digest[:16], code.lower()):
                raise PermissionError
            verify(der, digest)
            channel.sendall(b"\1")
            if channel.recv(1) != b"\1":
                raise PermissionError
            return digest


def pair_phone(action: str, code: str = "") -> dict:
    import win32crypt
    target = folder() / "phone.bin"
    if action == "forget":
        target.unlink(missing_ok=True)
        (folder() / "routes-phone.bin").unlink(missing_ok=True)
        return {"forgotten": True}
    device = UsbTransport.discover(port=50055)
    if action == "open":
        local = identity()[2]
        device._run("shell", "am", "start", "-W", "-n", PACKAGE + "/org.localaicluster.worker.NodeActivity",
                    "--es", "desktop", local)
        return {"desktop": local[:16].upper()}
    if action != "confirm" or not re.fullmatch("[a-fA-F0-9]{16}", code):
        raise ValueError
    digest = usb_identity(device, code)
    if target.exists():
        if not hmac.compare_digest(pin("phone"), digest):
            raise PermissionError
    else:
        data = win32crypt.CryptProtectData(digest.encode(), None, None, None, None, 0)
        with target.open("xb") as out:
            out.write(data)
    return {"paired": True}
