"""Rebuild a local report from reviewed metrics. Never copy logs or arbitrary fields."""
import argparse
import json
import math
from pathlib import Path
import re


def number(value):
    if type(value) not in (float, int) or not math.isfinite(value) or value < 0:
        raise ValueError("Expected a finite, non-negative measurement")
    return value


def metrics(source, keys):
    return {k: number(source[k]) if source.get(k) is not None else None for k in keys.split()}


def label(value, pattern):
    if value is None:
        return None
    if not isinstance(value, str) or not re.fullmatch(pattern, value) or re.search(
        r"(?i)token|password|secret|auth|key|[a-zA-Z0-9_-]{24}", value
    ):
        raise ValueError("Unexpected hardware or version field")
    return value


def timings(events):
    """Intervals use client observations. They include HTTP latency and polling delay."""
    states = [e["event"] for e in events]
    if (states[:2] != ["submit", "response"] or states[-1] != "COMPLETE"
            or not re.fullmatch(r"(?:QUEUED )*RUNNING(?: RUNNING)*", " ".join(states[2:-1]))):
        raise ValueError("Incomplete or unexpected session states")
    t = [number(e["unix"]) for e in events]
    if t != sorted(t):
        raise ValueError("Clock moved backwards")
    first = states.index("RUNNING")
    return {
        "submit_to_first_running_s": round(t[first] - t[0], 3),
        "submit_to_complete_s": round(t[-1] - t[0], 3),
        "first_running_to_complete_s": round(t[-1] - t[first], 3),
        "last_queued_to_first_running_s": round(t[first] - t[first - 1], 3) if first > 2 else None,
        "exact_queue_s": None,
    }


def device(row):
    gpu = metrics(row, "index vram_bytes cuda_total_bytes free_before_bytes free_after_bytes")
    gpu["model"] = label(row["model"], r"[A-Za-z0-9 ().+-]{1,85}")
    gpu["smoke"] = label(row["smoke"], "passed|failed|not run")
    for key in ("fp32", "fp16"):
        value = row.get(key, {})
        result = metrics(value, "median_ms max_abs_error allocated_bytes peak_allocated_bytes peak_reserved_bytes")
        passed = value.get("passed")
        if passed is not None and type(passed) is not bool:
            raise ValueError("Unexpected tensor status")
        if passed and (result["max_abs_error"] != 0 or not result["median_ms"]):
            raise ValueError("Missing validation evidence")
        gpu[key] = dict(result, passed=passed)
    return gpu


def summarize(raw, events=None):
    if raw["kaggle_workdir"] is not True or raw["visible_gpus"] != len(raw["gpu"]):
        raise ValueError("Inconsistent environment")
    report = metrics(raw, "host_logical_cpus affinity_cpus host_ram_bytes host_available_bytes "
                         "disk_total_bytes disk_free_bytes visible_gpus notebook_seconds")
    report["cpu_model"] = label(raw["cpu_model"], r"[a-zA-Z0-9 ()@.+-]{1,100}")
    report["cgroup_v2"] = metrics(raw["cgroup_v2"], "cpu_quota_cores ram_limit_bytes")
    for key in ("python", "torch", "torch_cuda_build", "nvidia_driver", "driver_cuda_max"):
        report[key] = label(raw.get(key), r"[0-9][0-9.a-zA-Z+-]{0,35}")
    for tool in ("ffmpeg", "ffprobe"):
        line = raw.get(tool) or ""
        match = re.match(tool + r" version (\S+)", line)
        report[tool] = label(match[1], r"[a-zA-Z0-9_.:+~-]{1,55}") if match else None
    if raw["cuda_available"] is not None and type(raw["cuda_available"]) is not bool:
        raise ValueError("Unexpected CUDA status")
    report["cuda_available"] = raw["cuda_available"]
    report["gpu"] = [device(gpu) for gpu in raw["gpu"]]
    report["matrix"] = metrics(raw.get("matrix", {}), "size repeats cpu_fp32_median_ms cpu_threads")
    report["gpu_verified"] = bool(
        report["cuda_available"] and report["gpu"] and report["matrix"]["cpu_fp32_median_ms"]
        and all(gpu["smoke"] == "passed" and gpu["fp32"]["passed"] and gpu["fp16"]["passed"]
                for gpu in report["gpu"])
    )
    report["observations"] = timings(events) if events is not None else None
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("metrics", type=Path)
    parser.add_argument("events", type=Path, nargs="?")
    args = parser.parse_args()
    events = [json.loads(line) for line in args.events.read_text().splitlines()] if args.events else None
    print(json.dumps(summarize(json.loads(args.metrics.read_text()), events), indent=2, allow_nan=False))
