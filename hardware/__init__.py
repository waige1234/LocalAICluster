"""Read-only aggregate host samples, with no identifying metadata."""
import subprocess
import time

import psutil


def snapshot():
    ram = psutil.virtual_memory()
    result = dict(ram_available=ram.available, ram_total=ram.total, vram_free=None,
                  vram_total=None, gpu_temp_c=None, gpu_watts=None, sampled=time.time())
    try:
        row = subprocess.check_output([
            "nvidia-smi", "--id=0",
            "--query-gpu=memory.free,memory.total,temperature.gpu,power.draw",
            "--format=csv,noheader,nounits"
        ], timeout=3, text=True, stderr=subprocess.DEVNULL)
        free, total, temp, watts = row.strip().split(",")
        result.update(vram_free=int(free) << 20, vram_total=int(total) << 20)
        if temp.strip().isdigit():
            result.update(gpu_temp_c=int(temp))
        if watts.strip().replace(".", "", 1).isdigit():
            result.update(gpu_watts=float(watts))
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    return result
