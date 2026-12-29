"""Offline USB policy tests. Real-device evidence lives in a private report."""
import unittest
from unittest.mock import patch

from nodes.android import Phone, _resources, _usage
from transport.usb import UsbError, UsbTransport, select_device


class UsbTests(unittest.TestCase):
    def test_selection(self):
        listing = "x1 device\nx2 device\nx3 unauthorized\nhost:5555 device\nemulator-5554 device"
        self.assertEqual(select_device(listing, "x2"), "x2")
        for value in (None, "x3", "missing", "host:5555", "emulator-5554"):
            with self.subTest(value=value), self.assertRaises(UsbError):
                select_device(listing, value)

    def test_reject_ambiguous_id(self):
        with self.assertRaises(UsbError):
            select_device("x1 device\nx1 device", "x1")
        self.assertNotIn("x1", repr(UsbTransport("x1")))

    def test_only_approved_target(self):
        for port in (1, True, "50052", 65536, 8888):
            with self.subTest(port=port), self.assertRaises(UsbError):
                with UsbTransport("x1").forward(port):
                    self.fail()

    def test_scratch_directory_constraint(self):
        for path in ("/", "/data/local/tmp/lac.X/../", "/data/local/tmp/lac.123456789012;"):
            with self.subTest(path=path), self.assertRaises(UsbError):
                Phone(UsbTransport("x1"), path)

    def test_workload_guard(self):
        data = "MemAvailable: 2048000 kB\nThermal Status: 0\n  temperature: 300"
        self.assertEqual(_resources(data)["battery_celsius"], 30)
        for blocked in ("", data.replace("Status: 0", "Status: 2"),
                        data.replace("2048000", "300000")):
            with self.subTest(blocked=blocked), self.assertRaises(UsbError):
                _resources(blocked)
        self.assertEqual(_usage("VmHWM: 4 kB\nVmHWM: 7 kB")["sampled_peak_kib"], 7)
        self.assertIsNone(_usage("")["threads"])

    @patch("transport.usb._loopback_only", return_value=True)
    @patch("transport.usb._adb")
    def test_forward_exit_cleans_only_owned_mapping(self, adb, loopback):
        mapping = "x1 tcp:22222 tcp:50052"
        adb.side_effect = ["x1 device", "22222", mapping, mapping, "", ""]
        with self.assertRaisesRegex(RuntimeError, "abort"):
            with UsbTransport("x1").forward(50052) as port:
                self.assertEqual(port, 22222)
                raise RuntimeError("abort")
        self.assertEqual(adb.call_args_list[1].args[-3:], ("--no-rebind", "tcp:0", "tcp:50052"))
        self.assertEqual(adb.call_args_list[-2].args, ("-s", "x1", "forward", "--remove", "tcp:22222"))

    @patch("transport.usb._loopback_only", return_value=True)
    @patch("transport.usb._adb")
    def test_changed_mapping_is_never_removed(self, adb, loopback):
        adb.side_effect = ["x1 device", "22222", "x1 tcp:22222 tcp:50052", "x2 tcp:22222 tcp:50052"]
        with UsbTransport("x1").forward(50052):
            pass
        self.assertFalse(any("--remove" in c.args for c in adb.call_args_list))

    @patch("transport.usb._loopback_only", side_effect=[True, False])
    @patch("transport.usb._adb")
    def test_exposed_listener_fails_closed(self, adb, loopback):
        mapping = "x1 tcp:22222 tcp:50052"
        adb.side_effect = ["x1 device", "22222", mapping, mapping, "", ""]
        with self.assertRaises(UsbError):
            with UsbTransport("x1").forward(50052):
                self.fail()
        self.assertIn("--remove", adb.call_args_list[-2].args)
