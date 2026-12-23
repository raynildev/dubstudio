"""Only a regular file descriptor crosses the media input boundary."""
from fractions import Fraction
import json
import math
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time

from .storage import Problem, reader, writer

FORMATS = {
    "mov": {"mov", "mp4", "m4a"}, "matroska": {"mkv", "webm"},
    "mp3": {"mp3"}, "ogg": {"ogg"}, "wav": {"wav"}, "flac": {"flac"},
}
SUFFIXES = set.union(*FORMATS.values())
LAUNCH = Path(__file__).with_name("limit_exec.py")
PROBE_FIELDS = (
    "format=format_name,duration:"
    "stream=index,codec_type,codec_name,width,height,avg_frame_rate,sample_rate,channels,"
    "duration_ts,time_base,start_time:stream_tags=language:stream_disposition=attached_pic"
)


def invalid():
    return Problem("INVALID_MEDIA", "Unreadable or unsupported media.")


def suffix(name):
    if (not name or len(name) > 240 or name.startswith((".", "-"))
            or re.search(r"[^\w .()+-]", name) or ".." in name or "." not in name):
        raise Problem("FILENAME", "Use a plain filename without paths or special characters.", 400)
    ext = name.rsplit(".", 1)[1].lower()
    if ext not in SUFFIXES:
        raise Problem("FORMAT", "Unsupported file extension.", 415)
    return ext


def run(tool, args, src, output, limit, seconds, pulse):
    exe = shutil.which(tool)
    if exe is None:
        raise Problem("TOOL_UNAVAILABLE", "Media tool unavailable.", 503, transient=True)
    command = [sys.executable, "-I", "-S", str(LAUNCH), str(os.getpid()), str(limit),
               str(seconds), exe, "-v", "error", "-max_alloc", "268435456",
               "-protocol_whitelist", "fd", "-format_whitelist", ",".join(FORMATS),
               "-max_streams", "32", *args]
    pulse()
    deadline = time.monotonic() + seconds
    with reader(src) as source:
        proc = subprocess.Popen(command, stdin=source, stdout=output, stderr=subprocess.DEVNULL,
                                start_new_session=True, cwd="/",
                                env={"PATH": os.environ["PATH"], "LC_ALL": "C", "OPENBLAS_NUM_THREADS": "1"})
        try:
            while proc.poll() is None:
                pulse()
                if time.monotonic() >= deadline:
                    raise Problem("TIMEOUT", "Media processing timed out.", 504, transient=True)
                try:
                    proc.wait(timeout=.1)
                except subprocess.TimeoutExpired:
                    continue
        finally:
            if proc.poll() is None:
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                proc.wait()
        pulse()
        if os.fstat(output.fileno()).st_size >= limit:
            raise Problem("OUTPUT_LIMIT", "Media output exceeds the allowed size.", 413)
        if proc.returncode:
            if proc.returncode in (125, 126, 127):
                raise Problem("TOOL_FAILED", "Cannot run media tool.", 503, transient=True)
            raise invalid()


def parse(data, ext):
    fmt = data["format"]["format_name"].split(",")[0]
    if ext not in FORMATS.get(fmt, set()):
        raise invalid()
    duration = float(data["format"]["duration"])
    if not 0 < duration <= 12 * 3600:
        raise Problem("DURATION", "Media duration must be positive and at most 12 hours.")
    tracks = []
    for s in data["streams"]:
        kind = s["codec_type"]
        if kind not in ("audio", "video") or s.get("disposition", {}).get("attached_pic"):
            continue
        codec = s["codec_name"]
        if not re.fullmatch(r"[a-z0-9_]{1,48}", codec) or codec == "unknown":
            raise invalid()
        lang = s.get("tags", {}).get("language", "")
        tb = Fraction(s["time_base"])
        start = float(s.get("start_time", 0))
        if tb <= 0 or not math.isfinite(start):
            raise invalid()
        track = dict(index=int(s["index"]), kind=kind, codec=codec, time_base=str(tb),
                     start=start, language=lang if re.fullmatch("[a-zA-Z]{2,3}", lang) else None)
        if kind == "audio":
            rate, channels = int(s["sample_rate"]), int(s["channels"])
            if not (1000 <= rate <= 192000 and 1 <= channels <= 8):
                raise invalid()
            samples = int(int(s["duration_ts"]) * tb * rate) if "duration_ts" in s else None
            track.update(sample_rate=rate, channels=channels, samples=samples)
        else:
            w, h = int(s["width"]), int(s["height"])
            fps = float(Fraction(s["avg_frame_rate"])) if s.get("avg_frame_rate", "0/0") != "0/0" else None
            if min(w, h) <= 0 or max(w, h) > 8192 or (fps is not None and not 0 <= fps <= 240):
                raise invalid()
            track.update(width=w, height=h, fps=fps)
        tracks.append(track)
    if not tracks:
        raise invalid()
    return dict(format=fmt, duration=duration, tracks=tracks,
                has_audio=any(t["kind"] == "audio" for t in tracks))


def probe(cfg, path, ext, pulse=lambda: None):
    with tempfile.TemporaryFile(dir=cfg.root) as out:
        run("ffprobe", ["-threads", str(cfg.threads), "-show_entries", PROBE_FIELDS,
                        "-of", "json", "-i", "fd:"], path, out, 256 * 1024, cfg.probe_timeout, pulse)
        out.seek(0)
        try:
            return parse(json.load(out), ext)
        except (ValueError, KeyError, ArithmeticError, TypeError, AttributeError):
            raise invalid() from None


def audio(meta):
    for t in meta["tracks"]:
        if t["kind"] == "audio":
            return t
    raise Problem("NO_AUDIO", "The source contains no audio track.")


def convert(cfg, src, dest, analysis, pulse):
    threads = str(cfg.threads)
    args = ["-nostdin", "-xerror", "-filter_threads", threads, "-threads", threads, "-i", "fd:",
            "-map", "0:a:0", "-map_metadata", "-1", "-map_chapters", "-1", "-threads", threads]
    args += ["-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le"] if analysis else ["-c:a", "pcm_s24le"]
    limit = min(cfg.free(4096), cfg.output_bytes)
    with writer(dest) as out:
        run("ffmpeg", args + ["-f", "wav", "-fd", "1", "fd:"], src, out, limit, cfg.timeout, pulse)
    cfg.free()


def verify(cfg, path, analysis, previous, pulse):
    meta = probe(cfg, path, "wav", pulse)
    track = audio(meta)
    expected = (16000, 1, "pcm_s16le") if analysis else (
        previous["sample_rate"], previous["channels"], "pcm_s24le")
    if ((track["sample_rate"], track["channels"], track["codec"]) != expected
            or not track["samples"] or track["samples"] < 1 or len(meta["tracks"]) != 1):
        raise invalid()
    if analysis and abs(track["samples"] - previous["samples"] * 16000 / previous["sample_rate"]) > 1:
        raise invalid()
    return meta
