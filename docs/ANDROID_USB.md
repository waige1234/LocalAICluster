# Android USB prototype

Use a trusted ARM64 Android phone on a direct USB data connection. Approve USB debugging for this workstation only. The Android shell account stages files under a newly created, mode-restricted temporary directory. Use public test inputs. RPC is unauthenticated and local applications may connect to loopback. Do not run it on a shared or untrusted device. Never start ADB with `-a`.

## Reproduce on Windows

1. Use the pinned llama.cpp source tree in `.private/llama.cpp-7b923e60af99239b876f33c192b736623ab573cf`. Verify the upstream archive before extracting it. Have a trusted small GGUF with a known answer available under `.private/`. The factual smoke check targets the project's SmolLM2 fixture.
2. Point `$env:ANDROID_HOME` at the installed SDK for this shell and ensure Platform Tools is on the process PATH. Check `adb devices -l` locally. Use `--serial` when multiple phones are present. The test uses the standard loopback ADB server.
3. From the repository root run the following commands.

```powershell
./nodes/android/build.ps1 -Sdk $env:ANDROID_HOME -Jobs 2
python -m unittest discover -s tests -p test_usb.py -v
python -m nodes.android.probe --model .private/smol.gguf
```

The build uses the [NDK toolchain](https://developer.android.com/ndk/guides/cmake), API 28 baseline, static C++ runtime, NDK 27.2.12479018, SDK CMake 4.1.1 and Ninja 1.12.1. It builds two targets only, `ggml-rpc-server` and `llama-simple`. It does not download an SDK, install an APK or modify the host PATH. The smoke probe needs Android thermal status reporting, shell access and an authorized ADB transport. Devices without readable status are rejected.

## USB session

`UsbTransport.discover(serial)` selects a single authorized wired device and rejects ambiguous selectors. Use `with session(device) as phone, phone.rpc() as port:` from `nodes.android` to obtain a temporary host port. Inside the context point a compatible llama.cpp client at loopback and that port. Inspect `phone.worker_usage()` for the sampled process high-water mark. [ADB forwarding](https://android.googlesource.com/platform/packages/modules/adb/+/refs/heads/main/docs/user/adb.1.md) uses the selected device, a dynamic host port and no rebind. The listener and mapping are checked before use. Only the owned entry is removed.

The phone RPC worker binds to IPv4 loopback with two CPU threads. The RPC worker has a 90-second lifetime and the greedy decoder has a 30-second lifetime. A phone-side monitor requests termination at Android thermal status 2 or above. Startup requires 1 GiB of available RAM and the standalone test caps the model at 256 MiB. SHA-256 validates pushed model and executable bytes. These checks cover a small development fixture. Keep models and resource planning separate for larger runs.

On normal exit the probe checks removal of its temporary directory and forwards. With an unplugged cable the on-device deadline still bounds execution, but file cleanup may require a manual check after reconnecting. Avoid global forward removal. A lost connection fails the current operation. Resume with a fresh verified session.

## Evidence and limits

On one authorized ARM64 Android 16 phone, Platform Tools 36.0.0, the offline tests and native build passed. Three 8 MiB uncompressed random round trips matched byte for byte. Median effective push and pull were 34.37 and 36.90 MiB/s respectively. This includes file I/O and ADB overhead. A 16-token greedy CPU run contained the expected city and reported 28.18 tokens/s, sampled high-water RSS 169600 KiB and thermal status 0. The device log confirmed a forwarded client connection. Two concurrent forwards had distinct host ports. Reusing an occupied port failed, and the original mapping table was restored.

The smoke report is local at `.private/reports/android-usb.json`. This probe alone does not establish joint computation. Record split inference separately. Physical cable interruption and reconnect, multiple physical phones, Wi-Fi identity matching, GPU and NPU require further verification.

For a joint run use the Windows guide, then python -m benchmark.run usb from the activated environment. See TESTING.md for placement and graph evidence.
