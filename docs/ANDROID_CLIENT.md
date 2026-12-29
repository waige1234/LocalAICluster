# Android node client

Two local build outputs share a single Kotlin activity and service. The **native test APK** is for device acceptance. The **uni-app project** launches the same activity through a UTS bridge and carries the worker AAR into a custom base build. The Vue bundle alone cannot run a native Android service.

## Network preview

See [phone enrollment and usage](MESH.md). The network build adds a Kotlin mutual TLS service, an Android Keystore identity and a shared native CPU decoder. The first network build (version code 4) failed during TLS on a physical device with an Android Keystore padding error. Version code 5 uses a new EC signing identity and authorizes signing the prehashed TLS transcript as described in the [Android KeyGenParameterSpec reference](https://developer.android.com/reference/android/security/keystore/KeyGenParameterSpec.Builder#setDigests(java.lang.String...)). Recheck the new mobile code before replacing an existing v4 controller pin. The APK uses the existing standby application ID and development signer. Network service requires explicit local approval. Only the native test APK is targeted by USB enrollment. Validate the custom uni-app base separately.

## Build offline on Windows

Use the project's Windows Python environment with the pinned pywin32 dependency. Start with the [ARM64 build](ANDROID_USB.md) to produce the pinned static ggml CPU and RPC libraries. Supply the installed Android SDK, JDK 17, unpacked Gradle 8.7 and HBuilderX roots in your **current shell**. Gradle's Kotlin compiler and stdlib 1.9.22 are used directly, avoiding plugin downloads. The SDK needs Android platform 36 (target 35, minimum 29), Build Tools 35.0.1, NDK 27.2.12479018 and CMake 4.1.1.

```powershell
python apps/android_client/build.py --sdk $env:ANDROID_HOME --jdk $env:JAVA_HOME --gradle $env:GRADLE_HOME
python apps/android_client/build_uni.py --hbuilderx $env:HBUILDERX_HOME
python -m unittest discover -s tests -p test_android_client.py -v
```

Outputs stay in `.private/android-client/`. The installer `lac-test.apk` targets ARM64 Android 10 or newer and uses a local development certificate. The build uses the project environment's pywin32 to protect a reusable development key and password under the current Windows account with DPAPI in the per-user LocalAICluster signing directory. Keep that file private. A clean rebuild on the same account should produce the same signer. A different signing key cannot update an existing installation in place. Never uninstall an existing installation automatically. A production signing and license review is required for distribution.

`lac-worker.aar` contains the worker classes, manifest, ARM64 JNI and ggml license. A consuming app needs Kotlin stdlib and a compatible target API. The local `uni/` staging copy includes the AAR at `uni_modules/lac-worker/utssdk/app-android/libs/`. HBuilderX's bundled Vue 3 compiler creates `uni-output/` with the JS bundle, generated Kotlin bridge and AAR. DCloud requires a [custom base for manifest and dependency changes](https://uniapp.dcloud.net.cn/plugin/uts-plugin.html) and documents [Android native library packaging](https://doc.dcloud.net.cn/uni-app-x/plugin/uts-for-android.html). No cloud packaging or upload occurs. No DCloud account identity is embedded. The standalone test APK avoids a dependency on a provisioned custom base for service debugging.

## Runtime boundaries

On a trusted device, connect USB power and authorize the workstation for debugging. Open **LocalAICluster 常驻版**. Its application ID is `org.localaicluster.worker.standby`. Version code 6 removes the six checkboxes, sliders and timed cutoff. Start once for continuous operation. Previously paired workstations are remembered and new identities require verification. Keep the earlier app if needed, but only start one worker at a time. Separate builds signed with different temporary keys cannot update an existing installation in place.

Automatic allocation is on by default. The activity displays thread and memory budgets, available and total memory, thermal state and addresses. Android 16 and later can provide [CPU headroom](https://developer.android.com/reference/android/os/health/SystemHealthManager#getCpuHeadroom(android.os.CpuHeadroomParams)). Respect the minimum polling interval. When unavailable, use at most two threads (at least one and no more than half the visible processors on multicore devices). Reserve at least one processor on multicore devices, with a minimum of one worker thread. Power saving or light thermal pressure limits the maximum to half the visible processors. Moderate heat blocks operation.

Reserve the largest of 1024 MiB, one eighth of total RAM and the system low-memory threshold plus 512 MiB. Round the remaining available memory down to 128 MiB steps. Block launch below 256 MiB. The service rechecks limits at launch. The notification and running controls reflect accepted settings, which stay fixed for that session. PSS monitoring is a soft stop threshold. This policy only sizes the CPU worker.

Before starting, check power and notification settings. Grant notification permission if prompted. The requested start then continues automatically. The app requires visible notifications. Use Stop in the activity or notification. The service is private, does not restart automatically and runs in its own process so stopping it can end the blocking RPC server without exiting the UI. Android 14+ uses the [specialUse foreground service declaration](https://developer.android.com/develop/background-work/services/fgs/service-types#special-use), subject to separate review before store distribution.

The worker listens on loopback port 50052 for a trusted workstation. Use an explicitly selected ADB transport. The desktop can also attach its paired Windows worker through a separate encrypted connection. The JNI worker sets the upstream flag that disables client collectives. The worker's own linked networking calls additionally reject outbound connections and any bind other than IPv4 loopback port 50052. Local applications can access the raw socket. Do not use an untrusted phone. Continuous operation stops on removal from recents, loss of power or notifications, moderate heat, low available memory or reaching the soft budget. Press Home to leave the user-started foreground service visible in the notification area. The app does not restart itself, hold a wake lock or change OS power policies. Its notification provides elapsed time and a stop action. After a reboot, system termination or safety stop, inspect the device and start manually. One-second PSS sampling can miss transient peaks. Charging does not establish USB data connectivity. The UI reports foreground notification state, not an authenticated client connection.

A device can freeze the worker despite a foreground notification. Use a bounded RPC handshake to test readiness. If needed, the operator may review per-app background power settings without disabling system protections. A suspended process may not execute its own checks until resumed. Use a trusted phone and workstation and stop the node before disconnecting.

## Verification

Local build checks passed for the JNI export, ELF ARM64 ABI, AAR classes, DEX service, ZIP integrity, APK v3 signature and zipalign. Installed HBuilderX compiler 4.36 built the Vue 3 bundle and UTS Kotlin output with the same AAR bytes. It emitted a stale Browserslist data warning. No update was installed.

Build verification covers neither the installed service nor custom base acceptance. See [current status](STATUS.md) for separate device checks. On a dedicated test device verify permission denial, the visible notification, USB RPC inference, timer and stop action, thermal/memory responses and process cleanup. Retain private evidence. Remaining device acceptance includes fresh v6 enrollment and revocation, physical Wi-Fi to WAN failover, thermal throttling, service logs and release signing.

For physical verification, start the installed node on the phone and run python -m benchmark.app with the project interpreter and CUDA build. It checks an existing foreground service and uses the original device forward. See TESTING.md for observations.
