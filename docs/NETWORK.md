# Trusted transports and advisory placement

## Integrated preview

See the [operator guide](MESH.md) for pinned USB, LAN and automatic Tailscale fallback. These use separate transport code from the legacy SSH helpers below. No legacy WAN RPC permission has been widened.

## Windows node app

Use [the single executable](WINDOWS_NODE.md) as the primary Windows path. Start the laptop CPU worker, then connect from the desktop by entering its private IPv4 address. The selected LAN interface listens on TCP 50168. After pairing, the provider watches the Tailscale interface and automatically adds a second TLS listener while available. The controller tries LAN first, verifies overlay membership for fallback, then checks the certificate pin. TLS 1.2 requires mutual authentication. On first use, manually compare all 16 displayed hexadecimal digits for each direction. Both accounts store the full SHA-256 peer pin under Windows DPAPI. A new identity requires explicit unpairing. A single peer is supported. Stop both ends before revoking the pair.

The desktop accepts local RPC on 127.0.0.1 port 50062 for the existing laptop benchmark. The laptop worker uses a separate loopback port. The protocol supports readiness, bounded capacity probes, fixed-target worker connections and independent generation with one pinned model. There is no generic forwarding or remote shell. Loopback clients are trusted. Closing the program ends that side. Stopping the desktop alone leaves the laptop waiting. The following Python registry and SSH adapters are separate developer options.

## Device identity and authorization

Generate one UUID on first enrollment and persist it privately on that device. Keep the same identity on USB and Wi-Fi. A locally authenticated operator calls `Registry(private_path).pair(node_id)` once. Transfer the returned high-entropy credential privately. Only its digest is stored in the SQLite registry. A duplicate enrollment fails. Never pass the credential to a model, a command line or a log.

Call `register(node_id, link, token)` inside a separately authenticated local control process after checking the corresponding connection. Heartbeats expire after 60 seconds by default. The `nodes()` view groups links by UUID and includes a freshness flag. The operator can call `revoke(node_id)` to remove all saved links and credentials atomically. Database access is a trust boundary. Protect the directory and backups using OS permissions. Avoid shared machines.

## Manual LAN and WAN routes

A trusted operator creates a `transport.security.Route` with a paired node UUID, verified literal IPv4 address, SSH account and a frozen set of permitted services. Discovery and untrusted requests must never construct these routes. LAN accepts RFC 1918 addresses. Services are restricted to RPC on TCP 50052, probe on 50053 and a reserved independent API on 50054. The last port requires a separately secured service. No API server starts automatically.

Verify the SSH host key out of band in advance and provision a forwarding-only account. Restrict the SSH server to the approved destinations and use a trusted absolute path to OpenSSH. Read [ssh forwarding](https://man.openbsd.org/ssh.1) and [host key and forwarding options](https://man.openbsd.org/ssh_config.5). The adapters ignore external SSH config, use public key authentication, enforce strict host key checks and disable interactive sessions, agent forwarding and X11.

- Construct `transport.lan.LanSSH(registry, route, token, ssh=trusted_path)`.
- Use `with adapter.forward(approved_port) as local_port` and connect only to IPv4 loopback. Both listener and destination are restricted to loopback. Exit the context to terminate the owned SSH process. The adapter watches pairing revocation and closes the process if the trust store becomes unavailable.
- Reconnect with a new context after independently checking the failed operation. A tunnel alone cannot verify service availability. OpenSSH debug output is consumed in memory. If the expected startup marker is missing the adapter fails closed.
- `transport.wan.WanSSH` requires explicit `enabled=True` for an already authorized route. Only the probe and reserved independent service are eligible. WAN RPC is always denied.

Keep raw RPC inaccessible to other machines and untrusted local processes. The [upstream RPC warning](https://github.com/ggml-org/llama.cpp/blob/7b923e60af99239b876f33c192b736623ab573cf/tools/rpc/README.md) applies inside a tunnel as well. Treat each endpoint and each local user as trusted. No firewall changes or inbound router mappings are required by these modules.

## Legacy developer test with a one-time reverse connection

This optional path uses AsyncSSH 2.25.0 on the desktop, Windows OpenSSH and Windows PowerShell 5.1 on the laptop. Build the pinned CPU worker under the private directory first. Require a private NTFS extraction directory, x64 with SSE4.2 and the Microsoft VC++ and OpenMP runtime libraries. Do not upload or publish the generated archive.

1. After the operator approves both machines and the temporary SSH listener, run `python -m nodes.windows.reverse prepare --bind <desktop-private-v4> --peer <laptop-private-v4>` using the project interpreter. Both addresses must be literal LAN addresses, or both must be IPv4 loopback for a local test.
2. Privately transfer only `.private/laptop.zip` to the approved machine. It contains the worker, licenses, a single-use client identity, pinned public host key and launcher. Keep the host private key on the desktop. The preparation expires in an hour.
3. Run `python -m nodes.windows.reverse serve --bind <same-desktop-v4> --peer <same-laptop-v4> --ttl 900`. The default SSH port is 50063. Use the same optional `--port` on both commands. Lifetime includes waiting and cannot exceed 1800 seconds. Stop early with Ctrl+C.
4. Extract privately on the laptop and run `start.cmd`. Keep its console open. The launcher creates a temporary key readable only by the current account, checks the local worker listener, then requests one SSH reverse forward. No system SSH service, firewall or system policy changes are performed.
5. Verify desktop loopback 50062 separately before dispatch. The receiver accepts one authenticated client from the approved source, denies commands and direct forwarding, and allows the reverse listener on IPv4 loopback 50062 only. The trusted laptop launcher chooses its own destination on loopback 50052. The SSH receiver cannot attest which executable the client connects to. Keep the private archive under operator control. Set `GGML_RPC_NO_COMM=1` on the inference client as well.
6. Check both listeners and processes after stopping. Securely discard both copies of the private package and the extracted files. A fresh invitation is required for a new session. Investigate any stale session files after abnormal termination before preparing another invitation.

See [AsyncSSH's server authorization callbacks](https://asyncssh.readthedocs.io/en/latest/api.html#asyncssh.SSHServer) and [OpenSSH remote forwarding](https://man.openbsd.org/ssh.1).

## Measuring a path

Run the following one-shot local test from the project root.

```sh
python -B -c "from transport.lan import benchmark_loopback; print(benchmark_loopback())"
```

For a paired forward route only, the approved worker can run `python -m transport.lan.responder` immediately before `benchmark_transport(adapter)` on the controller. The responder listens only on loopback and accepts one connection. The client measures 12 small application round trips, then uploads and downloads the same random 512 KiB block. Each direction includes acknowledgment or request overhead. RTT is the median. Jitter is the mean absolute difference between adjacent round trips. TCP hides loss and retransmissions, so loss is reported as unknown. Do not substitute loopback measurements for device links or nominal bus bandwidth for delivered throughput.

## Placement rules

Use `scheduler.plan(Request(...), candidates)` on trusted, current measurements. The planner never starts or moves workloads. Send only previously authorized device and engine combinations. Each `Candidate` carries UUID, engine, link, available bytes after reserves, generated tokens per second, bits per second and RTT in milliseconds. Exclude unsupported operators, excessive heat and stale nodes through the compatibility, thermal and online flags. A shared accelerator pool uses the lower of free RAM and GPU-accessible memory. A dedicated GPU uses only free VRAM. Host-side memory requirements must also pass an independent preflight.

The request supplies weights, KV cache, per-device buffer, output tokens and observed transfer bytes per generated token. A zero transfer value omits payload cost. The estimate adds measured compute time, payload time and round-trip time. Independent inference pays one RTT. Joint estimation assumes serial layer work and one round trip per generated token per remote node. Cold loading and prefill require separate measurements. Byte fractions are targets and require verification against actual layer placement.

- Auto mode favors one eligible device. A second link cannot increase a UUID's capacity. Consider extra nodes for capacity or an explicit operator split only.
- Joint mode is restricted to compatible RPC-enabled llama.cpp candidates and at most eight distinct nodes. Weighted allocation caps each share by free memory. An explicit `manual` map of UUIDs to positive ratios must fit as requested.
- Performance minimizes estimated generation time. Capacity prioritizes headroom. Stability prefers complete loss evidence followed by lower loss and jitter. Power minimizes estimated joules using supplied measured watts only.
- On disconnect, stop the affected task. Refresh state and measurements, plan again, reload and explicitly report any new execution attempt. The planner does not replay work.

## Verification and open checks

```sh
python -B -m unittest discover -s tests -p "test_network.py" -v
python -B -m unittest discover -s tests -p "test_scheduler.py" -v
python -B -m unittest discover -s tests -p "test_reverse.py" -v
```

Windows Python 3.12.3 passed nine transport tests and nine planner tests. These cover real loopback measurements, SQLite registration and revocation, OpenSSH 9.5 configuration parsing without connecting, process lifecycle fixtures and synthetic placement cases. The optional Windows reverse test requires the pinned private build, an idle worker and free ports. Set the process environment variable `LAC_WINDOWS_LOOPBACK=1` only for that test. Four reverse tests passed locally with AsyncSSH 2.25.0. A real Windows worker in a Unicode path with spaces answered HELLO and reported one RPC device through the SSH forward. The initial run exposed excessive inherited permissions on the client key and delayed shutdown with an active transport. The launcher now creates an owner-only temporary key and the receiver closes the transport before awaiting listener shutdown.

Real private-network forwarding, mDNS discovery, tunnel reconnection, packet counters, WAN path and relay classification, physical Wi-Fi identity matching and workload calibration are separate acceptance gates. Check [project status](STATUS.md) for subsequent hardware evidence.
