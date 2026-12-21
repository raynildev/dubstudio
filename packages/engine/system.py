"""Read-only inventory. No model imports, downloads or test jobs."""

import ctypes
import json
import os
import platform
import shutil
import subprocess
from pathlib import Path


def tool_version(name: str) -> str | None:
    executable = shutil.which(name)
    if not executable:
        return None
    try:
        result = subprocess.run(
            [executable, "-version"], capture_output=True, timeout=3,
            stdin=subprocess.DEVNULL, check=True, text=True, errors="replace",
        )
    except (OSError, subprocess.SubprocessError):
        return None
    fields = result.stdout.split()
    if len(fields) >= 3 and fields[:2] == [name, "version"]:
        return fields[2][:80]
    return None


def cuda_devices() -> list[dict] | None:
    """Query the driver, independent of a particular Torch build. None = unknown."""
    try:
        if platform.system() == "Windows":
            driver = ctypes.WinDLL("nvcuda.dll", winmode=0x800)
        elif platform.system() == "Linux":
            driver = ctypes.CDLL("libcuda.so.1")
        else:
            return None
        count = ctypes.c_int()
        if driver.cuInit(0) or driver.cuDeviceGetCount(ctypes.byref(count)):
            return None
        devices = []
        for index in range(count.value):
            device = ctypes.c_int()
            if driver.cuDeviceGet(ctypes.byref(device), index):
                return None
            name = ctypes.create_string_buffer(256)
            size = ctypes.c_size_t()
            named = driver.cuDeviceGetName(name, len(name), device)
            sized = driver.cuDeviceTotalMem_v2(ctypes.byref(size), device)
            devices.append({
                "name": None if named else name.value.decode(errors="replace"),
                "vram_bytes": None if sized else size.value,
            })
        return devices
    except (OSError, AttributeError):
        return None


def memory_bytes(path: Path = Path("/proc/meminfo")) -> dict:
    """Host values on Linux, explicitly unknown on unsupported systems."""
    values = {"total": None, "available": None}
    try:
        for line in path.read_text().splitlines():
            label, _, value = line.partition(":")
            key = {"MemTotal": "total", "MemAvailable": "available"}.get(label)
            if key:
                values[key] = int(value.split()[0]) * 1024
    except (OSError, ValueError, IndexError):
        pass
    return values


def inventory(root: Path = Path(".")) -> dict:
    disk = shutil.disk_usage(root)
    try:
        cpus = len(os.sched_getaffinity(0))
    except (AttributeError, OSError):
        cpus = os.cpu_count()
    devices = cuda_devices()
    return {
        "os": platform.system(),
        "arch": platform.machine(),
        "logical_cpus": cpus,
        "memory_bytes": memory_bytes(),
        "disk_bytes": {"total": disk.total, "free": disk.free},
        "cuda_devices": devices,
        "profile": "cuda-candidate" if devices else "cpu",
        "tools": {tool: tool_version(tool) for tool in ("ffmpeg", "ffprobe")},
    }


if __name__ == "__main__":
    print(json.dumps(inventory(), indent=2))
