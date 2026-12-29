# LocalAICluster discovery

The Python standard-library client sends **one** IPv4 mDNS query for the project-specific service `_localaicluster._tcp.local.`. This is a private interoperability profile. It does not establish ownership of the name or authenticate a peer.

An operator must approve the current network and supply a specific local RFC 1918 IPv4 interface and a nonempty list of up to 64 previously approved node UUIDs. The client is disabled by default. It never lists the entire LAN, starts a service, binds a wildcard socket, changes a route or pairs a device. The approved UUID list stays local.

```python
from transport.lan.discovery import discover

hints = discover(local_interface, approved_ids, enabled=True, timeout=2)
```

A hint contains `node_id`, `address`, `ssh_port` and a monotonic `expires_at` timestamp. Keep results private. A matching UUID, source address and DNS transaction do not prove identity. Confirm the endpoint against the operator's manual configuration, verify the SSH host key independently, then require pairing as described in [NETWORK.md](NETWORK.md). Never substitute a hint for an approved route. If the network blocks multicast, responses conflict or the service is absent, retain the manual route and verify it separately.

## Wire profile

- The client follows [RFC 6762 §5.1](https://www.rfc-editor.org/rfc/rfc6762#section-5.1) and [§6.7](https://www.rfc-editor.org/rfc/rfc6762#section-6.7). It uses an ephemeral source port, link-local multicast destination, IP multicast TTL 1, a random transaction ID and a maximum wait of three seconds. Only unicast responses from UDP 5353 on private addresses are considered.
- A single authoritative reply must repeat the question and transaction ID and include one PTR answer and three additional records. This constrained profile requires the optional additional records described in [RFC 6763 §12](https://www.rfc-editor.org/rfc/rfc6763#section-12).
- The instance label is `lac-` plus the node UUID's 32 lowercase hexadecimal digits. The SRV target is that label under `.local.`, with zero priority and weight. Only the standard SSH endpoint or the project's default one-time reverse SSH receiver is recognized. The client refuses raw RPC ports. TXT contains exactly `v=1` and `id=<canonical UUID>` in that order. The A record must match the unicast source.
- `make_reply(query, node_id, address, ssh_port)` encodes a reply for a separately authorized responder without opening a socket. No always-on advertiser is installed. Returning a stable UUID reveals device identity to the querier. Use this only on a trusted network.
- Up to 64 packets of at most 512 bytes are processed per query. Hints expire after at most ten seconds and are never persisted. Duplicate matches collapse by UUID. A conflicting address or SSH port removes that UUID from the result.

## Verification

Run `python -B -m unittest discover -s tests -p test_discovery.py -v`. Five tests passed on Windows with Python 3.12.3. Two sent real UDP queries and replies between ephemeral IPv4 loopback sockets. The tests cover duplicate and conflicting identities, opt-in, private interface validation, compressed names, malformed and stale replies, unauthorized UUIDs, forged source records and raw RPC rejection. No actual LAN multicast, public listener, automatic registration or remote pairing was used. Physical LAN interoperability, automatic responder integration, IPv6 and multi-packet DNS-SD responses remain unverified or unsupported.
