# Measuring the Android USB link

This short benchmark measures TCP through the selected phone's [ADB forward](https://android.googlesource.com/platform/packages/modules/adb/+/refs/heads/main/docs/user/adb.1.md). It reuses the [network probe](NETWORK.md) with a small static Android responder. It does not launch inference, copy a model, install an APK or alter device settings.

## Reproduce

Use the project Python environment on Windows, Android Platform Tools on the current process PATH and the installed Android SDK with NDK 27.2.12479018. Connect exactly one trusted ARM64 phone running Android 10 or later. Authorize USB debugging for this workstation. Confirm its status privately with `adb devices -l`. Leave the phone's loopback port 50053 free and avoid other transfers during measurement.

```powershell
python -B -m unittest discover -s tests -p test_usb_link.py -v
python -B -m benchmark.usb_link --sdk $env:ANDROID_HOME --repeats 3
```

If `ANDROID_HOME` is unset, supply the installed SDK directory to `--sdk`. The command accepts one to five sequential trials. Results go to standard output in JSON. Keep any saved output under the ignored private directory.

The script builds [with NDK Clang](https://developer.android.com/ndk/guides/other_build_systems) for `aarch64-linux-android29`, verifies the static ELF headers and uses SHA-256 to check the staged bytes. The first API 28 build was rejected by Android's loader due to underaligned static TLS. The API 29 build uses native 64-byte-aligned TLS and rejects underaligned segments before transfer.

Each trial checks the device's supported thermal and memory counters, starts a one-connection IPv4 loopback responder, creates a dynamic host forward and verifies the listener. A 15-second alarm and Android shell deadline bound the responder even after host loss. The normal cleanup path waits for exit, removes only the owned mapping, checks the original mapping table and verifies deletion of the temporary phone directory. If unplugged, check for leftover files after reconnecting. Never remove all ADB mappings.

## Physical evidence

Windows x64, Python 3.12.3, Platform Tools 36, Clang 18.0.3 and one authorized Android 16 ARM64 phone. Five offline checks cover static ELF compatibility, bounded trials, conflicts, unexpected mapping changes and thermal rejection. The following measurements came from three physical USB runs. Each used twelve small TCP round trips and 524,288 random bytes in each direction with an exact echo comparison.

|Trial|Median RTT (ms)|Jitter (ms)|Host to phone (Mbit/s)|Phone to host (Mbit/s)|
|---|---:|---:|---:|---:|
|1|1.286|0.194|229.39|251.49|
|2|1.830|0.294|227.13|281.26|
|3|1.707|0.367|245.30|279.67|
|Median|1.707|0.294|229.39|279.67|

Jitter is the mean absolute difference of consecutive RTT samples within each trial. Decimal Mbit/s uses application payload bits divided by elapsed seconds, including request or acknowledgment overhead. The measured path includes ADB and host and phone scheduling. The reported thermal status was zero before and after. The mapping table was restored and the temporary device directory was removed. TCP packet loss and retransmissions remain unknown. These measurements cover one short session, one cable and one physical path. Repeat measures after changing ports, hubs, adapters or devices.
