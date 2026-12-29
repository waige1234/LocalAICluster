"""Offline Windows SDK build of a debug APK and a reusable worker AAR."""

import argparse
import io
import os
from pathlib import Path
import secrets
import subprocess
import tempfile
import xml.etree.ElementTree as ET
import zipfile

HERE = Path(__file__).resolve().parent
NATIVE = HERE / "native"
PRIVATE = HERE.parents[1] / ".private"
PIN = "7b923e60af99239b876f33c192b736623ab573cf"
ANDROID = "{http://schemas.android.com/apk/res/android}"
ET.register_namespace("android", ANDROID[1:-1])


def executable_manifest() -> bytes:
    root = ET.parse(NATIVE / "AndroidManifest.xml").getroot()
    root.set("package", "org.localaicluster.worker.standby")
    root.set(ANDROID + "versionCode", "4")
    root.set(ANDROID + "versionName", "0.4.0-dev")
    application = root.find("application")
    application.set(ANDROID + "label", "LocalAICluster 常驻版")
    application.set(ANDROID + "allowBackup", "false")
    activity = application.find("activity")
    activity.set(ANDROID + "exported", "true")
    intent = ET.SubElement(activity, "intent-filter")
    ET.SubElement(intent, "action", {ANDROID + "name": "android.intent.action.MAIN"})
    ET.SubElement(intent, "category", {ANDROID + "name": "android.intent.category.LAUNCHER"})
    return ET.tostring(root, encoding="utf-8", xml_declaration=True)


def verify(artifact: Path) -> None:
    with zipfile.ZipFile(artifact) as archive:
        if archive.testzip() or any(n.endswith((".jks", ".p12", ".keystore")) for n in archive.namelist()):
            raise RuntimeError("Invalid package")
        if artifact.suffix == ".apk":
            folder = "lib"
            if b"Lorg/localaicluster/worker/NodeService;" not in archive.read("classes.dex"):
                raise RuntimeError("Missing worker DEX class")
        else:
            folder = "jni"
            with zipfile.ZipFile(io.BytesIO(archive.read("classes.jar"))) as classes:
                for name in ("NodeService", "NodeActivity"):
                    classes.getinfo(f"org/localaicluster/worker/{name}.class")
        library = archive.read(f"{folder}/arm64-v8a/liblac_worker.so")
        if (not library.startswith(b"\x7fELF") or library[18:20] != b"\xb7\x00" or
                b"Java_org_localaicluster_worker_NodeService_runCpu" not in library):
            raise RuntimeError("Missing ARM64 JNI entry point")
        archive.getinfo("assets/licenses/ggml-MIT.txt")


def build(sdk: Path, jdk: Path, gradle: Path, work: Path) -> None:
    sdk, jdk, gradle = sdk.resolve(), jdk.resolve(), gradle.resolve()
    env = dict(os.environ, TEMP=str(work), TMP=str(work), JAVA_HOME=str(jdk))
    cmake = sdk / "cmake/4.1.1/bin"
    ndk = sdk / "ndk/27.2.12479018"
    tools = sdk / "build-tools/35.0.1"
    android = sdk / "platforms/android-36/android.jar"
    stdlib = gradle / "lib/kotlin-stdlib-1.9.22.jar"
    java = jdk / "bin/java.exe"
    output = PRIVATE / "android-client"
    output.mkdir(exist_ok=True)
    jni = PRIVATE / "client-jni"

    def run(*command: str | Path) -> None:
        subprocess.run(command, cwd=work, env=env, check=True, timeout=180)

    run(cmake / "cmake.exe", "-G", "Ninja", "-S", NATIVE, "-B", jni,
        f"-DCMAKE_MAKE_PROGRAM={cmake / 'ninja.exe'}",
        f"-DCMAKE_TOOLCHAIN_FILE={ndk / 'build/cmake/android.toolchain.cmake'}",
        "-DANDROID_ABI=arm64-v8a", "-DANDROID_PLATFORM=android-29",
        "-DANDROID_STL=c++_static", "-DCMAKE_BUILD_TYPE=Release")
    run(cmake / "cmake.exe", "--build", jni, "--parallel", "2")
    libname = "liblac_worker.so"
    run(ndk / "toolchains/llvm/prebuilt/windows-x86_64/bin/llvm-strip.exe",
        "--strip-unneeded", "-o", work / libname, jni / libname)
    run(java, "-cp", gradle / "lib/*", "org.jetbrains.kotlin.cli.jvm.K2JVMCompiler",
        "-no-stdlib", "-no-reflect", "-jvm-target", "1.8",
        "-classpath", os.pathsep.join(map(str, (android, stdlib))),
        "-d", "classes.jar", NATIVE / "Peer.kt", NATIVE / "Budget.kt", NATIVE / "NodeService.kt", NATIVE / "NodeActivity.kt")

    def include_worker(archive: zipfile.ZipFile, folder: str) -> None:
        archive.write(work / libname, f"{folder}/arm64-v8a/{libname}")
        archive.write(PRIVATE / f"llama.cpp-{PIN}/LICENSE", "assets/licenses/ggml-MIT.txt")

    with zipfile.ZipFile(work / "lac-worker.aar", "w", zipfile.ZIP_DEFLATED) as aar:
        aar.write(NATIVE / "AndroidManifest.xml", "AndroidManifest.xml")
        aar.write(work / "classes.jar", "classes.jar")
        aar.writestr("R.txt", "")
        aar.writestr("proguard.txt", "-keep class org.localaicluster.worker.** { *; }")
        include_worker(aar, "jni")
    (work / "AndroidManifest.xml").write_bytes(executable_manifest())
    run(tools / "aapt2.exe", "link", "-I", android, "--manifest", "AndroidManifest.xml",
        "-o", "app.unsigned.apk")
    run(java, "-cp", tools / "lib/d8.jar", "com.android.tools.r8.D8", "--min-api", "29",
        "--lib", android, "--output", work, "classes.jar", stdlib)
    with zipfile.ZipFile(work / "app.unsigned.apk", "a", zipfile.ZIP_DEFLATED) as apk:
        apk.write(work / "classes.dex", "classes.dex")
        include_worker(apk, "lib")
        apk.write(gradle / "LICENSE", "assets/licenses/Apache-2.0.txt")
        apk.writestr("assets/licenses/kotlin.txt", "Kotlin stdlib 1.9.22, JetBrains, Apache 2.0")
    run(tools / "zipalign.exe", "-p", "4", "app.unsigned.apk", "app.aligned.apk")

    # Reuse a developer identity only for this Windows user and standby package.
    import win32crypt
    home = Path(os.environ["LOCALAPPDATA"]) / "LocalAICluster" / "Signing"
    home.mkdir(parents=True, exist_ok=True)
    protected = home / "standby.dpapi"
    store = work / "temp.p12"
    if protected.exists():
        _, raw = win32crypt.CryptUnprotectData(protected.read_bytes(), None, None, None, 1)
        env["LAC_TEST_SIGN"] = raw[:48].decode("ascii")
        store.write_bytes(raw[48:])
    else:
        env["LAC_TEST_SIGN"] = secrets.token_hex(24)
        run(jdk / "bin/keytool.exe", "-genkeypair", "-keystore", "temp.p12",
            "-storetype", "PKCS12", "-storepass:env", "LAC_TEST_SIGN", "-alias", "test",
            "-keyalg", "RSA", "-keysize", "2048", "-validity", "3650",
            "-dname", "CN=LocalAICluster Standby Development")
        raw = env["LAC_TEST_SIGN"].encode("ascii") + store.read_bytes()
        with protected.open("xb") as dest:
            dest.write(win32crypt.CryptProtectData(raw, "LocalAICluster Standby", None, None, None, 1))
    signer = tools / "lib/apksigner.jar"
    run(java, "-jar", signer, "sign", "--ks", "temp.p12", "--ks-pass", "env:LAC_TEST_SIGN",
        "--v4-signing-enabled", "false", "--out", "lac-test.apk", "app.aligned.apk")
    del env["LAC_TEST_SIGN"]
    run(java, "-jar", signer, "verify", "--verbose", "lac-test.apk")
    run(tools / "zipalign.exe", "-c", "4", "lac-test.apk")
    for name in ("lac-test.apk", "lac-worker.aar"):
        verify(work / name)
    for name in ("lac-test.apk", "lac-worker.aar"):
        (work / name).replace(output / name)
    print("Verified local APK and AAR. No installation performed.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for parameter in ("sdk", "jdk", "gradle"):
        parser.add_argument("--" + parameter, type=Path, required=True)
    args = parser.parse_args()
    PRIVATE.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=PRIVATE) as tmp:
        build(args.sdk, args.jdk, args.gradle, Path(tmp))
