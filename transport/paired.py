"""Transport identities shared with the Windows GUI and the physical USB phone."""
from __future__ import annotations

import hashlib
import hmac
import os
from pathlib import Path
import re
import secrets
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


def pair_phone(action: str, code: str = "") -> dict:
    import win32crypt
    target = folder() / "phone.bin"
    if action == "forget":
        target.unlink(missing_ok=True)
        return {"forgotten": True}
    device = UsbTransport.discover()
    if action == "open":
        local = identity()[2]
        device._run("shell", "am", "start", "-W", "-n", PACKAGE + "/org.localaicluster.worker.NodeActivity",
                    "--es", "desktop", local)
        return {"desktop": local[:16].upper()}
    if action != "confirm" or not re.fullmatch("[a-fA-F0-9]{16}", code):
        raise ValueError
    # Scope the read to our visible activity. Never log, persist or return a UI dump.
    xml = device._run("exec-out", "uiautomator", "dump", "/dev/tty", timeout=15)
    matches = re.findall(r'<node\b[^>]*package="' + re.escape(PACKAGE) +
                         r'"[^>]*content-desc="LAC-pin-([a-f0-9]{64})"', xml)
    if len(matches) != 1 or not hmac.compare_digest(matches[0][:16], code.lower()):
        raise PermissionError
    data = win32crypt.CryptProtectData(matches[0].encode(), None, None, None, None, 0)
    with target.open("xb") as out:
        out.write(data)
    return {"paired": True}
