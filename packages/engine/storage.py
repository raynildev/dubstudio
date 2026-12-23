"""Private, server-named files. The local runtime owns the storage root."""
import errno
import fcntl
import hashlib
import os
import re
import shutil
import stat
from contextlib import contextmanager
from dataclasses import dataclass, fields
from pathlib import Path
from uuid import uuid4

GIB = 1 << 30
CHUNK = 1 << 20
ROOT = Path(__file__).resolve().parents[2]


class Problem(Exception):
    def __init__(self, code: str, message: str, status=422, *, transient=False):
        super().__init__(code)
        self.code, self.message, self.status, self.transient = code, message, status, transient


def disk_error():
    return Problem("DISK_FULL", "Insufficient free disk space.", 507, transient=True)


def io_error(exc):
    if getattr(exc, "errno", None) in (errno.ENOSPC, errno.EDQUOT, errno.EFBIG):
        return disk_error()
    return Problem("STORAGE", "Local storage unavailable.", 503, transient=True)


def uid():
    return uuid4().hex


def safe_id(value):
    if not re.fullmatch("[a-f0-9]{32}", value):
        raise Problem("INVALID_ID", "Invalid identifier.", 400)
    return value


def guarded(path: Path):
    if path.absolute() != path.resolve() or path.is_symlink():
        raise Problem("UNSAFE_PATH", "Unsafe storage location.", 409)
    return path


def regular(path):
    guarded(path)
    st = path.lstat()
    if not stat.S_ISREG(st.st_mode) or st.st_nlink != 1:
        raise Problem("UNSAFE_PATH", "Unexpected file type.", 409)
    return path


def reader(path):
    regular(path)
    return os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb")


def writer(path):
    # Never truncate a preexisting target, even if a staging path has been replaced.
    regular(path)
    fd = os.open(path, os.O_WRONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    st = os.fstat(fd)
    if not stat.S_ISREG(st.st_mode) or st.st_nlink != 1 or st.st_size:
        os.close(fd)
        raise Problem("UNSAFE_PATH", "Unexpected staging file.", 409)
    return os.fdopen(fd, "wb")


def checksum(path, pulse=lambda: None):
    sha = hashlib.sha256()
    with reader(path) as f:
        while data := f.read(CHUNK):
            pulse()
            sha.update(data)
    return sha.hexdigest()


def sync_dir(path):
    fd = os.open(path, os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


@dataclass(frozen=True)
class Settings:
    root: Path = ROOT / "storage"
    upload_bytes: int = GIB
    reserve_bytes: int = 10 * GIB
    output_bytes: int = 3 * GIB
    timeout: int = 1800
    probe_timeout: int = 20
    threads: int = 2
    concurrency: int = 1
    lease: int = 30
    attempts: int = 3

    @classmethod
    def load(cls):
        args = {}
        for field in fields(cls):
            value = os.getenv("DUBSTUDIO_" + field.name.upper())
            if value is not None:
                args[field.name] = Path(value).absolute() if field.name == "root" else int(value)
        return cls(**args)

    def __post_init__(self):
        base = guarded(self.root)
        if not base.is_absolute() or ROOT not in base.parents:
            raise ValueError("Choose private storage under the repository")
        if (min(self.upload_bytes, self.output_bytes, self.timeout, self.probe_timeout,
                self.threads, self.attempts, self.concurrency) < 1 or self.reserve_bytes < 0
                or self.lease < 2 or self.threads > 16 or self.concurrency > 4):
            raise ValueError("Invalid local processing limits")

    def free(self, needed=1):
        available = shutil.disk_usage(self.root).free - self.reserve_bytes
        if available < needed:
            raise disk_error()
        return available

    def folder(self, project, area):
        if area not in ("temp", "source", "work", "artifacts"):
            raise ValueError("Unknown storage area")
        return guarded(self.root / "projects" / safe_id(project) / area)

    def create(self, project):
        home = self.folder(project, "source").parent
        home.mkdir(mode=0o700)
        for area in ("source", "work", "temp", "artifacts"):
            self.folder(project, area).mkdir(mode=0o700)
        sync_dir(home)
        sync_dir(home.parent)

    def obj(self, project, key, source=False):
        return self.folder(project, "source" if source else "artifacts") / (
            safe_id(key) + (".media" if source else ".wav"))

    @contextmanager
    def temp(self, project, owner):
        path = self.folder(project, "temp") / (safe_id(owner) + "-" + uid() + ".part")
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
        os.close(fd)
        try:
            yield path
        finally:
            guarded(path).unlink(missing_ok=True)

    def discard_parts(self, project, owner):
        folder = self.folder(project, "temp")
        for path in folder.glob(safe_id(owner) + "-*.part"):
            if re.fullmatch("[a-f0-9]{32}-[a-f0-9]{32}[.]part", path.name):
                guarded(path).unlink(missing_ok=True)

    @contextmanager
    def upload_slot(self, project):
        # One upload/probe at a time across API processes, distinct from the DB lock.
        lock = os.open(self.folder(project, "work").parent.parent, os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise Problem("UPLOADING", "Another upload is active.", 409) from None
            self.discard_parts(project, project)
            with self.temp(project, project) as path:
                yield path
        finally:
            os.close(lock)

    def publish(self, temp, destination):
        regular(temp)
        guarded(destination)
        with reader(temp) as f:
            os.fchmod(f.fileno(), 0o400)
            os.fsync(f.fileno())
        # Link without overwriting any existing object. Both directories share a volume.
        os.link(temp, destination, follow_symlinks=False)
        temp.unlink()
        sync_dir(destination.parent)
        sync_dir(temp.parent)
