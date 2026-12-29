"""Private DNS-SD profile. All datagrams stay on IPv4 loopback."""
from concurrent.futures import ThreadPoolExecutor
from ipaddress import IPv4Address
import socket
from time import monotonic
import unittest
from unittest.mock import patch
from uuid import uuid4

from transport.lan import discovery as dns


class TestDiscovery(unittest.TestCase):
    def setUp(self):
        self.uid = str(uuid4())
        self.query = dns._query()
        self.reply = dns.make_reply(self.query, self.uid, dns._LOCAL)
        self.source = IPv4Address(dns._LOCAL)
        self.allowed = {self.uid}

    def parse(self, packet):
        return dns._parse(packet, self.query, self.source, self.allowed)

    def test_operator_opt_in_no_network(self):
        lan = str(IPv4Address(bytes([172, 16, 0, 1])))
        with patch.object(dns.socket, "socket") as constructor:
            with self.assertRaises(PermissionError):
                dns.discover(lan, self.allowed)
            for interface in ["0.0.0.0", "localhost", "::", "192.0.2.1", dns._LOCAL]:
                with self.assertRaises(ValueError):
                    dns.discover(interface, self.allowed, enabled=True)
            for ids in [[], ["invalid"], [self.uid] * 65]:
                with self.assertRaises(ValueError):
                    dns.discover(lan, ids, enabled=True)
            with self.assertRaises(ValueError):
                dns.discover(lan, self.allowed, enabled=True, timeout=100)
            constructor.assert_not_called()

    def test_roundtrip_and_backwards_compression(self):
        hint = self.parse(self.reply)
        self.assertEqual(hint.node_id, self.uid)
        self.assertEqual(hint.ssh_port, 22)
        self.assertGreater(hint.expires_at, monotonic())
        self.assertNotIn(dns._LOCAL, repr(hint))
        pos = len(self.query)
        compressed = self.reply[:pos] + b"\xc0\x0c" + self.reply[pos + len(dns._wire(dns._LABELS)):]
        self.assertEqual(self.parse(compressed).node_id, self.uid)

    def test_reject_malformed_and_spoofed(self):
        for size in range(len(self.reply)):
            with self.assertRaises(ValueError):
                self.parse(self.reply[:size])
        pos = len(self.query)
        for packet in [
            bytes([self.reply[0] ^ 1]) + self.reply[1:],
            self.reply.replace(b"_tcp", b"_udp"),
            self.reply.replace(b"v=1", b"v=2"),
            self.reply.replace(b"\x00\x00\x00\x0a", bytes(4), 1),
            self.reply.replace(b"\x00\x16$la", b"\xc3\x84$la"),
            self.reply.replace(b"\x27id=", b"\x27xx="),
            self.reply[:-1] + b"\x02",
            self.reply[:pos] + bytes([0xC0, pos]) + self.reply[pos + 2:],
            self.reply + b"trailing",
            bytes(513),
            dns.make_reply(self.query, str(uuid4()), dns._LOCAL),
        ]:
            with self.assertRaises(ValueError):
                self.parse(packet)
        with self.assertRaises(ValueError):
            dns.make_reply(self.query, self.uid, dns._LOCAL, 50052)
        with self.assertRaises(ValueError):
            dns.make_reply(self.query.replace(b"_tcp", b"_udp"), self.uid, dns._LOCAL)

    def exchange(self, ports):
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as responder:
            responder.bind((dns._LOCAL, 0))
            responder.settimeout(2)

            def respond():
                query, client = responder.recvfrom(512)
                self.assertEqual(client[0], dns._LOCAL)
                responder.sendto(b"bad packet", client)
                responder.sendto(dns.make_reply(query, str(uuid4()), dns._LOCAL), client)
                for port in ports:
                    responder.sendto(dns.make_reply(query, self.uid, dns._LOCAL, port), client)

            with ThreadPoolExecutor(max_workers=1) as pool:
                future = pool.submit(respond)
                hints = dns._exchange(dns._LOCAL, responder.getsockname(), self.allowed, 0.5)
                future.result()
        return hints

    def test_loopback_udp_duplicate_identity(self):
        hints = self.exchange([50063, 50063])
        self.assertEqual([(h.node_id, h.ssh_port) for h in hints], [(self.uid, 50063)])

    def test_loopback_udp_conflict_drops_identity(self):
        self.assertEqual(self.exchange([50063, 22, 50063]), [])
