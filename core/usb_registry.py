"""Host-local USB consent. A serial alone is neither a credential nor a LAN identity."""
import hmac
from uuid import UUID

from core import canonical_id
from transport.usb import UsbTransport, UsbError


class UsbRegistry:
    def __init__(self, directory, registry, salt):
        self.folder = directory / "paired-usb"
        self.registry = registry
        self.salt = bytes.fromhex(salt)

    def _identity(self, device):
        digest = hmac.digest(self.salt, b"usb-v1\0" + device.serial.encode("ascii"), "sha256")
        return str(UUID(bytes=digest[:16], version=4))

    def pair(self):
        device = UsbTransport.discover()
        uid = self._identity(device)
        self.folder.mkdir(exist_ok=True)
        record = self.folder / (uid + ".key")
        if not record.exists():
            token = self.registry.pair(uid)
            try:
                with record.open("x", encoding="ascii") as f:
                    f.write(token)
            except BaseException:
                self.registry.revoke(uid)
                raise
        self.registry.register(uid, "usb", record.read_text("ascii"))
        return {"node_id": uid, "paired": True}

    def authorized(self):
        device = UsbTransport.discover()
        uid = self._identity(device)
        record = self.folder / (uid + ".key")
        if not record.is_file():
            raise PermissionError("unknown_usb")
        self.registry.register(uid, "usb", record.read_text("ascii"))
        return device, uid

    def current(self):
        if self.folder.is_dir():
            try:
                return self.authorized()[1]
            except (OSError, UsbError, PermissionError):
                pass
        return None

    def revoke(self, node_id):
        uid = canonical_id(node_id)
        record = self.folder / (uid + ".key")
        if not record.is_file():
            raise KeyError
        self.registry.revoke(uid)
        record.unlink()
        return {"revoked": True}
