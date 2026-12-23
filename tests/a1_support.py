"""All generated media and databases live in a fresh ignored directory."""
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]


def workspace():
    folder = ROOT / ".local" / "a1-tests"
    folder.mkdir(parents=True, exist_ok=True)
    return TemporaryDirectory(dir=folder)


def synthetic(path: Path, video=False, audio=True, seconds=1):
    command = ["ffmpeg", "-v", "error", "-nostdin", "-filter_threads", "1"]
    if video:
        command.extend(["-f", "lavfi", "-i", f"color=c=teal:s=160x90:r=24:d={seconds}"])
    if audio:
        command.extend(["-f", "lavfi", "-i", f"sine=frequency=440:sample_rate=48000:d={seconds}"])
    if video:
        command.extend(["-c:v", "mpeg4"])
    command.extend(["-threads", "1", str(path)])
    subprocess.run(command, check=True, timeout=30)
    return path
