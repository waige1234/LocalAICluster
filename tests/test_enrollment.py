from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from api.control import Control
from transport.usb import UsbTransport, UsbError


class EnrollmentTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.ctrl = Control(self.root, usb_test=True)
        self.addCleanup(self.ctrl.close)

    @patch("transport.usb.UsbTransport.discover")
    def test_persistence_and_revocation(self, discover):
        discover.return_value = UsbTransport("fixtureA")
        with self.assertRaises(PermissionError):
            self.ctrl.usb.authorized()
        uid = self.ctrl.pair_usb()["node_id"]
        self.assertEqual(self.ctrl.pair_usb()["node_id"], uid)
        self.assertTrue(self.ctrl.get_node_status(uid)["online"])
        self.ctrl.close()
        other = Control(self.root, usb_test=True)
        self.addCleanup(other.close)
        self.assertEqual(other.usb.authorized()[1], uid)
        discover.return_value = UsbTransport("fixtureB")
        with self.assertRaises(PermissionError):
            other.start_distributed_inference("smol", "usb")
        discover.side_effect = UsbError("offline")
        self.assertFalse(other.get_node_status(uid)["online"])
        with self.assertRaises(KeyError):
            other.revoke_usb(other.node)
        self.assertTrue(other.revoke_usb(uid)["revoked"])
        with self.assertRaises(KeyError):
            other.get_node_status(uid)

    def test_opt_in_required(self):
        self.ctrl.usb_test = False
        with self.assertRaises(PermissionError):
            self.ctrl.pair_usb()
        with self.assertRaises(PermissionError):
            self.ctrl.revoke_usb(self.ctrl.node)
