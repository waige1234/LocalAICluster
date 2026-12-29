"""Compile a local Vue 3 / UTS base input with installed HBuilderX plugins."""

import argparse
import os
from pathlib import Path
import shutil
import subprocess

HERE = Path(__file__).resolve().parent
PRIVATE = HERE.parents[1] / ".private"
PLUGIN = Path("uni_modules/lac-worker/utssdk/app-android")


def compile_uni(hbuilderx: Path) -> None:
    plugins = hbuilderx.resolve() / "plugins"
    cli = plugins / "uniapp-cli-vite/node_modules/@dcloudio/vite-plugin-uni/bin/uni.js"
    app = PRIVATE / "android-client/uni"
    output = PRIVATE / "android-client/uni-output"
    compiled = output / PLUGIN / "src/index.kt"
    library = PRIVATE / "android-client/lac-worker.aar"
    if not library.is_file():
        raise RuntimeError("Build the native worker AAR first")
    shutil.copytree(HERE / "uni", app, dirs_exist_ok=True)
    (app / PLUGIN / "libs").mkdir(parents=True, exist_ok=True)
    shutil.copyfile(library, app / PLUGIN / "libs" / library.name)
    compiled.unlink(missing_ok=True)
    env = dict(os.environ, TEMP=str(PRIVATE), TMP=str(PRIVATE),
               HX_APP_ROOT=str(plugins.parent), UNI_INPUT_DIR=str(app),
               UNI_OUTPUT_DIR=str(output), UNI_PLATFORM="app")
    subprocess.run([plugins / "node/node.exe", cli, "build", "-p", "app"],
                   cwd=app, env=env, check=True, timeout=180)
    if ((output / PLUGIN / "libs" / library.name).read_bytes() != library.read_bytes() or
            "openWorkerByJs" not in compiled.read_text(encoding="utf-8") or
            "openWorkerByJs" not in (output / "app-service.js").read_text(encoding="utf-8")):
        raise RuntimeError("Missing generated UTS bridge")
    print("Verified Vue bundle and UTS Kotlin output. A custom runtime is still required.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hbuilderx", type=Path, required=True)
    compile_uni(parser.parse_args().hbuilderx)
