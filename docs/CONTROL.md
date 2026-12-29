# Local control preview

Follow the README for installation. Use one control owner per state directory. Each owner locks the queue until it closes. Run the UI or stdio endpoint separately. The stdio server also supports an independent temporary state with `--ephemeral`.

|Command in the project environment|Effect|
|---|---|
|`python -m api.web`|Local dashboard and API, no model|
|`python mcp/stdio.py`|Local MCP for a trusted client, no HTTP listener|
|`--allow-sample`|Web only. Enable operator loading of the verified fixture, with one to four CPU threads|
|`--sample`|Additionally load the pinned sample in the owned CUDA runtime. Add `--cpu` for CPU|
|`--usb-test`|Permit the fixed three-trial USB joint benchmark when the local model is unloaded. Uses an authorized, unique USB phone. Stop the app worker first.|

Launch the stdio script using an absolute path to the project interpreter and the script. No global client registration is changed. The bundled modes provide one approved model alias, smol. Other adapters are Python integration points only. Do not pre-authorize a backend or peer in a shared configuration.

HTTP uses POST /api/{tool} with a JSON object and an Authorization Bearer header. Use the current local session credential. Do not pass it through a query parameter, prompt or command-line argument. The UI keeps it in page memory. No CORS. The server rejects nonlocal clients, untrusted Host and Origin, extra tools and oversized payloads. The stdio transport trusts the local launching process. Treat every process on the machine as trusted. MCP clients can access the same private task history unless ephemeral mode is selected.

|Operations|Arguments|
|---|---|
|list_cluster_nodes, get_cluster_resources, list_inference_engines|Empty object. Resource totals cover the control host. History contains validated sample metrics only.|
|get_node_status, list_node_connections|node_id as UUID|
|benchmark_connection|Empty object. Bounded host TCP loopback only|
|benchmark_node|Empty object. Requires the sample runtime|
|list_models|engine|
|estimate_model_requirements|weights_bytes, kv_bytes, buffer_bytes. Lower bound only|
|plan_model_distribution|request and candidates matching the scheduler dataclasses. Advisory, no activation|
|start_distributed_inference|model smol, link usb. Fixed run and teardown with --usb-test|
|unload_model|engine llama_cpp, model smol. Cancels owned work and closes that runtime|
|submit_task|engine, model, prompt, optional timeout in seconds|
|get_task_status, get_task_result, get_task_logs, cancel_task|task_id returned by submission|

The UI includes resource samples, node status, measured history, local link check, submission and cancellation. Operator pairing and launches are separate trusted workflows. Never treat discovery as proof of identity. The sample server has one slot. A canceled request may continue inside an external provider. A stopped runtime must be relaunched explicitly. Read private results only on a trusted host.

Run `python -m unittest discover -s tests -p test_stdio.py -v` for a real SDK handshake in temporary state. When explicitly authorized and after building CUDA, set LAC_LIVE_SAMPLE=1 in the test process to include model inventory, a short completion benchmark, submission, output verification, logs and unloading.


## Operator lifecycle

Start the web owner with --allow-sample for manual host loading and optionally --usb-test for USB enrollment. The HTTP dashboard uses three extra operator routes. They are intentionally omitted from the 17 MCP tools. load_sample accepts threads from 1 to 4. pair_usb takes an empty object after explicit operator confirmation. revoke_usb takes the host-local node_id, disables new runs and removes this registration. ADB authorization on the phone is separate. A running synchronous benchmark finishes before an operator change.

Only one authorized wired phone may be present for a new enrollment or a run. The host derives a stable, host-specific UUID using a private salt and a USB identifier. No raw serial is stored. This is an additional check on top of trusted ADB, not device attestation or Wi-Fi pairing. A different phone cannot use a saved grant. To call the USB tool from stdio, enroll through the dashboard, stop the dashboard, and start stdio with --usb-test in the same state directory. Ephemeral mode cannot reuse an enrollment.

Use the link probe in [USB_LINK.md](USB_LINK.md) to record USB transport history. A three-run report named .private/reports/usb-tcp.json is read separately from the on-demand loopback test. Only aggregate numbers are returned. Historical observations never enable a peer.
