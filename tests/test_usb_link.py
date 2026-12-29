"""Offline USB guard tests. Run the explicit benchmark separately for physical evidence."""
from contextlib import nullcontext
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import Mock, patch

from benchmark import usb_link as usb


class StaticProbeChecks(unittest.TestCase):
    def test_reject_incompatible_binaries(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "probe"
            header = bytearray(176)
            header[:6] = b"\x7fELF\x02\x01"
            struct.pack_into("<HH", header, 16, 2, 183)
            struct.pack_into("<Q", header, 32, 64)
            struct.pack_into("<HH", header, 54, 56, 2)
            struct.pack_into("<I", header, 64, 1)
            struct.pack_into("<I", header, 120, 7)
            struct.pack_into("<Q", header, 168, 64)
            path.write_bytes(header)
            usb._verify(path)
            for offset, byte in [(0, 0), (18, 62), (56, 3), (120, 3), (168, 8)]:
                damaged = bytearray(header)
                damaged[offset] = byte
                path.write_bytes(damaged)
                with self.subTest(offset=offset), self.assertRaises(ValueError):
                    usb._verify(path)

    def test_limits_before_adb(self):
        with patch.object(usb.UsbTransport, "discover") as discover:
            for repeats in [False, 0, 6, 2.5]:
                with self.assertRaises(ValueError):
                    usb.measure(Path("."), repeats)
            discover.assert_not_called()

    def test_conflicting_forward_stops_before_staging(self):
        device = Mock(serial="fixture")
        device._run.return_value = "36"
        device._mappings.return_value = {("fixture", "tcp:12345", f"tcp:{usb.PROBE_PORT}")}
        with (patch.object(usb.UsbTransport, "discover", return_value=device),
              patch.object(usb, "_loopback_only", return_value=True),
              patch.object(usb, "session") as session):
            with self.assertRaisesRegex(usb.UsbError, "already"):
                usb.measure(Path("."))
            session.assert_not_called()

    def test_unexpected_mapping_change_blocks_result(self):
        device = Mock(serial="fixture")
        device._run.return_value = "36"
        device._mappings.side_effect = [set(), {("changed",)}]
        phone = Mock()
        phone.resources.return_value = {"thermal_status": 0}
        with (patch.object(usb.UsbTransport, "discover", return_value=device),
              patch.object(usb, "_loopback_only", return_value=True),
              patch.object(usb, "_compile"),
              patch.object(usb, "session", return_value=nullcontext(phone)),
              patch.object(usb, "_trial", return_value={})):
            with self.assertRaisesRegex(usb.UsbError, "forward table changed"):
                usb.measure(Path("."), repeats=1)

    def test_thermal_guard_precedes_worker(self):
        phone = Mock()
        phone.resources.side_effect = usb.UsbError("too hot")
        with self.assertRaisesRegex(usb.UsbError, "too hot"):
            usb._trial(phone)
        phone._shell.assert_not_called()
