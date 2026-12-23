"""Run independently of ASGI with python -m packages.engine.worker."""
import argparse
import hashlib
import logging
import signal
import threading
import time

from . import media
from .repository import LostLease, Repository, STEPS, VERSION
from .storage import Problem, Settings, checksum, io_error, uid

log = logging.getLogger("dubstudio.worker")


class Worker:
    def __init__(self, repo):
        self.repo, self.cfg = repo, repo.cfg
        self.id = uid()
        self.stop = threading.Event()
        self.next_beat = 0

    def pulse(self):
        if self.stop.is_set():
            raise Problem("SHUTDOWN", "Worker stopped.", transient=True)
        now = time.monotonic()
        if now >= self.next_beat:
            if self.repo.heartbeat(self.claim) == "CANCEL_REQUESTED":
                raise Problem("CANCELLED", "Cancellation requested.")
            self.next_beat = now + min(1, self.cfg.lease / 4)
            self.cfg.free()

    def run_once(self):
        claim = self.repo.claim(self.id)
        if not claim:
            return False
        self.claim = claim
        self.next_beat = 0
        try:
            try:
                self.pipeline()
                log.info("Job %s completed", claim["id"])
                return True
            except Problem as exc:
                error = exc
            except OSError as exc:
                error = io_error(exc)
            except LostLease:
                raise
            except Exception:
                error = Problem("INTERNAL", "Unexpected processing error.")
            log.warning("Job %s stopped %s", claim["id"], error.code)
            self.repo.finish(claim, error)
        except LostLease:
            log.warning("Job %s lease lost", claim["id"])
        return True

    def pipeline(self):
        claim = self.claim
        pid = claim["project_id"]
        job = self.repo.job(claim["id"])
        source = self.repo.source(pid)
        path = self.cfg.obj(pid, source["id"], True)
        try:
            digest = checksum(path, self.pulse)
        except FileNotFoundError:
            raise Problem("MISSING_SOURCE", "Source file is missing.") from None
        if digest != source["sha256"]:
            raise Problem("SOURCE_CHANGED", "Source failed integrity verification.")
        meta = source["metadata"]
        checkpoints = {c["step"]: c for c in job["checkpoints"]}
        outputs = {a["id"]: a for a in job["artifacts"]}
        key = None
        extracted = None
        for step in STEPS:
            self.pulse()
            fingerprint = hashlib.sha256(f"{pid}:{VERSION}:{step}:{digest}".encode()).hexdigest()
            cp = checkpoints.get(step)
            if (cp and cp["version"] == VERSION and cp["fingerprint"] == fingerprint
                    and cp["status"] == "SUCCEEDED"):
                if step in ("validate", "metadata") and cp["sha256"] == digest:
                    if step == "metadata":
                        extracted = media.audio(meta)
                    continue
                item = outputs.get(cp["artifact_id"])
                if item and item["role"] == step and cp["sha256"] == item["sha256"]:
                    candidate = self.cfg.obj(pid, item["id"])
                    try:
                        intact = checksum(candidate, self.pulse) == item["sha256"]
                    except FileNotFoundError:
                        intact = False
                    if intact:
                        path, digest, key, meta = candidate, item["sha256"], item["id"], item["metadata"]
                        if step == "extract":
                            extracted = media.audio(meta)
                        continue
            checkpoints.clear()
            self.repo.begin_step(claim, step)
            log.info("Job %s step %s", job["id"], step)
            if step == "metadata":
                # The upload gate probed these exact bytes. Reuse its immutable manifest.
                extracted = media.audio(meta)
            if step in ("extract", "prepare"):
                analysis = step == "prepare"
                with self.cfg.temp(pid, claim["token"]) as temp:
                    media.convert(self.cfg, path, temp, analysis, self.pulse)
                    meta = media.verify(self.cfg, temp, analysis, extracted, self.pulse)
                    digest = checksum(temp, self.pulse)
                    key = uid()
                    self.repo.checkpoint(claim, step, fingerprint, digest, key, temp, meta)
                path = self.cfg.obj(pid, key)
                if not analysis:
                    extracted = media.audio(meta)
            else:
                if step == "verify":
                    media.verify(self.cfg, path, True, extracted, self.pulse)
                    if checksum(path, self.pulse) != digest:
                        raise Problem("INTEGRITY", "Prepared audio failed verification.", transient=True)
                self.repo.checkpoint(claim, step, fingerprint, digest, key)

    def serve(self, once=False):
        try:
            while not self.stop.is_set():
                try:
                    busy = self.run_once()
                except (Problem, OSError):
                    log.error("Local queue unavailable")
                    busy = False
                    if once:
                        return 1
                if once:
                    break
                if not busy:
                    self.stop.wait(min(1, self.cfg.lease/4))
        finally:
            self.repo.offline(self.id)
        return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    try:
        worker = Worker(Repository(Settings.load()))
        for sig in (signal.SIGTERM, signal.SIGINT):
            signal.signal(sig, lambda *_: worker.stop.set())
        return worker.serve(args.once)
    except (OSError, Problem, ValueError):
        log.error("Worker configuration or storage unavailable")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
