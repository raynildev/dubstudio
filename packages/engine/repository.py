"""SQLite is confined to this module. Transactions never span a transcode or upload."""
from contextlib import contextmanager
import fcntl
import json
import os
from pathlib import Path
import sqlite3
import time

from .storage import Problem, Settings, guarded, regular, safe_id, uid

STEPS = ("validate", "metadata", "extract", "prepare", "verify")
VERSION = "pcm-v1"
TRANSITIONS = {
    "QUEUED": {"RUNNING", "CANCELLED"},
    "RUNNING": {"SUCCEEDED", "FAILED", "QUEUED", "CANCEL_REQUESTED"},
    "CANCEL_REQUESTED": {"CANCELLED"},
    "FAILED": {"QUEUED"},
    "SUCCEEDED": set(),
    "CANCELLED": set(),
}
ACTIVE = ("RUNNING", "CANCEL_REQUESTED")


class LostLease(Exception):
    pass


def conflict():
    return Problem("CONFLICT", "Action not available in the current state.", 409)


def one(db, query, *values):
    row = db.execute(query, values).fetchone()
    if not row:
        raise Problem("NOT_FOUND", "Resource not found.", 404)
    return dict(row)


def asset(row):
    return dict(row, metadata=json.loads(row["metadata"]))


def event(db, job, now, code=None):
    db.execute("UPDATE projects SET updated_at=? WHERE id=?", (now, job["project_id"]))
    db.execute("UPDATE jobs SET updated_at=? WHERE id=?", (now, job["id"]))
    db.execute("INSERT INTO job_events(job_id,status,step,created_at,code) VALUES(?,?,?,?,?)",
               (job["id"], job["status"], job["current_step"], now, code))


def transition(db, job, status, now, *, error=None, delay=0):
    old = job["status"]
    if status not in TRANSITIONS[old]:
        raise conflict()
    final = status in {"CANCELLED", "FAILED", "SUCCEEDED"}
    code = error.code if error else None
    if old in ACTIVE and status not in ACTIVE:
        db.execute("UPDATE job_attempts SET ended_at=?,outcome=? WHERE id=?",
                   (now, code or status, job["token"]))
        job["token"] = job["lease_until"] = None
    if status == "SUCCEEDED":
        job.update(progress=100, current_step="completed")
    db.execute("""UPDATE jobs SET status=?,progress=?,current_step=?,error_code=?,error_message=?,
                  finished_at=?,available_at=?,token=?,lease_until=?,worker_id=?,heartbeat=?,
                  attempt_count=?,max_attempts=?,started_at=? WHERE id=?""",
               (status, job["progress"], job["current_step"], code, error.message if error else None,
                now if final else None, now + delay, job["token"], job["lease_until"],
                job["worker_id"], job["heartbeat"], job["attempt_count"], job["max_attempts"],
                job["started_at"], job["id"]))
    job["status"] = status
    event(db, job, now, code)


class Repository:
    def __init__(self, cfg: Settings):
        self.cfg = cfg
        self.file = cfg.root / "studio.sqlite3"
        guarded(cfg.root).mkdir(mode=0o700, parents=True, exist_ok=True)
        guarded(cfg.root / "projects").mkdir(mode=0o700, exist_ok=True)
        with self.tx(init=True) as db:
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if not version:
                schema = Path(__file__).with_name("schema.sql").read_text()
                for stmt in schema.split(";"):
                    if stmt.strip():
                        db.execute(stmt)
            elif version != 1:
                raise Problem("SCHEMA", "Unsupported database version.", 503)
            if (db.execute("PRAGMA quick_check").fetchone()[0] != "ok"
                    or db.execute("PRAGMA foreign_key_check").fetchone()):
                raise Problem("DATABASE", "Storage integrity check failed.", 503)

    @contextmanager
    def tx(self, init=False):
        # Serialize through connection close including WAL checkpoint/reset on older SQLite.
        lock = os.open(guarded(self.cfg.root), os.O_DIRECTORY | os.O_NOFOLLOW)
        db = None
        try:
            end = time.monotonic() + 5
            while True:
                try:
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except BlockingIOError:
                    if time.monotonic() > end:
                        raise Problem("BUSY", "Storage temporarily busy.", 503, transient=True)
                    time.sleep(.01)
            for extra in ("", "-wal", "-shm", "-journal"):
                path = guarded(Path(str(self.file) + extra))
                if path.exists():
                    regular(path)
            db = sqlite3.connect(self.file, timeout=5, isolation_level=None)
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys=ON")
            if init and db.execute("PRAGMA journal_mode=WAL").fetchone()[0] != "wal":
                raise Problem("DATABASE", "WAL unavailable.", 503)
            db.execute("PRAGMA synchronous=FULL")
            db.execute("BEGIN IMMEDIATE")
            yield db
            db.commit()
        except sqlite3.IntegrityError:
            raise conflict() from None
        except sqlite3.Error:
            raise Problem("DATABASE", "Local database unavailable.", 503, transient=True) from None
        finally:
            if db is not None:
                db.close()  # Rolls back any uncommitted changes.
            os.close(lock)

    def create(self, name):
        now, pid = time.time(), uid()
        with self.tx() as db:
            self.cfg.create(pid)
            db.execute("INSERT INTO projects VALUES(?,?,?,?)", (pid, name, now, now))
        return self.project(pid)

    def projects(self, pid=None):
        with self.tx() as db:
            return [dict(row) for row in db.execute("""
                SELECT p.*,coalesce((SELECT status FROM jobs j WHERE j.project_id=p.id
                    ORDER BY j.updated_at DESC LIMIT 1),
                    CASE WHEN m.id IS NULL THEN 'EMPTY' ELSE 'READY' END) status
                FROM projects p LEFT JOIN media_assets m ON m.project_id=p.id
                WHERE ? IS NULL OR p.id=? ORDER BY p.updated_at DESC""", (pid, pid))]

    def project(self, pid):
        rows = self.projects(safe_id(pid))
        if not rows:
            raise Problem("NOT_FOUND", "Project not found.", 404)
        return rows[0]

    def source(self, pid):
        with self.tx() as db:
            return asset(one(db, "SELECT * FROM media_assets WHERE project_id=?", safe_id(pid)))

    def attach(self, pid, temp, ext, size, digest, metadata):
        key, now = uid(), time.time()
        with self.tx() as db:
            db.execute("INSERT INTO media_assets VALUES(?,?,?,?,?,?,?)",
                       (key, pid, ext, size, digest, json.dumps(metadata), now))
            db.execute("UPDATE projects SET updated_at=? WHERE id=?", (now, pid))
            self.cfg.publish(temp, self.cfg.obj(pid, key, True))
        return self.source(pid)

    def submit(self, pid):
        source = self.source(pid)
        now, jid = time.time(), uid()
        with self.tx() as db:
            db.execute("""INSERT INTO jobs(id,project_id,task_type,status,current_step,max_attempts,
                created_at,updated_at,available_at) VALUES(?,?,'prepare_audio','QUEUED',?,?,?,?,?)""",
                       (jid, source["project_id"], STEPS[0], self.cfg.attempts, now, now, now))
            event(db, self._job(db, jid), now)
        return self.job(jid)

    @staticmethod
    def _job(db, jid):
        return one(db, "SELECT * FROM jobs WHERE id=?", safe_id(jid))

    def jobs(self, pid=None):
        if pid:
            self.project(pid)
        with self.tx() as db:
            return [dict(r) for r in db.execute(
                "SELECT * FROM jobs WHERE ? IS NULL OR project_id=? ORDER BY updated_at DESC", (pid, pid))]

    def job(self, jid):
        with self.tx() as db:
            job = self._job(db, jid)
            job["checkpoints"] = [dict(r) for r in db.execute(
                "SELECT * FROM checkpoints WHERE job_id=? ORDER BY rowid", (jid,))]
            job["artifacts"] = [asset(r) for r in db.execute(
                "SELECT * FROM artifacts WHERE job_id=? ORDER BY rowid", (jid,))]
            return job

    def artifact(self, pid, key):
        with self.tx() as db:
            return asset(one(db, """SELECT a.* FROM artifacts a JOIN jobs j ON a.job_id=j.id
                          WHERE a.id=? AND j.project_id=? AND j.status='SUCCEEDED'""",
                             safe_id(key), safe_id(pid)))

    def command(self, jid, action):
        with self.tx() as db:
            j = self._job(db, jid)
            if action == "retry" and j["status"] == "FAILED":
                j["max_attempts"] = j["attempt_count"] + self.cfg.attempts
                transition(db, j, "QUEUED", time.time())
            elif action == "cancel" and j["status"] in ("QUEUED", "RUNNING"):
                transition(db, j, "CANCELLED" if j["status"] == "QUEUED" else "CANCEL_REQUESTED",
                           time.time())
            else:
                raise conflict()
        return self.job(jid)

    def queue(self):
        with self.tx() as db:
            return dict(workers=db.execute("SELECT count(*) FROM workers WHERE expires>?",
                                          (time.time(),)).fetchone()[0],
                        counts=dict(db.execute("SELECT status,count(*) FROM jobs GROUP BY status")),
                        concurrency=self.cfg.concurrency)

    def _alive(self, db, wid, now):
        db.execute("DELETE FROM workers WHERE expires<=?", (now,))
        db.execute("INSERT OR REPLACE INTO workers VALUES(?,?,?)", (wid, now, now+self.cfg.lease))

    def offline(self, wid):
        with self.tx() as db:
            db.execute("DELETE FROM workers WHERE id=?", (wid,))

    def claim(self, wid):
        with self.tx() as db:
            now = time.time()
            self._alive(db, wid, now)
            for row in db.execute("SELECT * FROM jobs WHERE lease_until<=?", (now,)).fetchall():
                j = dict(row)
                self.cfg.discard_parts(j["project_id"], j["token"])
                if j["status"] == "CANCEL_REQUESTED":
                    transition(db, j, "CANCELLED", now)
                else:
                    status = "QUEUED" if j["attempt_count"] < j["max_attempts"] else "FAILED"
                    transition(db, j, status, now, error=Problem("INTERRUPTED", "Worker lease expired."))
            count = db.execute("SELECT count(*) FROM jobs WHERE lease_until IS NOT NULL").fetchone()[0]
            if count >= self.cfg.concurrency:
                return None
            row = db.execute("""SELECT * FROM jobs WHERE status='QUEUED' AND available_at<=?
                                ORDER BY available_at,created_at LIMIT 1""", (now,)).fetchone()
            if not row:
                return None
            j = dict(row)
            j.update(worker_id=wid, heartbeat=now, token=uid(), lease_until=now+self.cfg.lease,
                     attempt_count=j["attempt_count"]+1, started_at=j["started_at"] or now)
            db.execute("INSERT INTO job_attempts(id,job_id,number,worker_id,started_at) VALUES(?,?,?,?,?)",
                       (j["token"], j["id"], j["attempt_count"], wid, now))
            transition(db, j, "RUNNING", now)
            return self._job(db, j["id"])

    def owned(self, db, claim):
        j = self._job(db, claim["id"])
        if (not j["token"] or j["token"] != claim["token"] or j["worker_id"] != claim["worker_id"]
                or j["lease_until"] <= time.time()):
            raise LostLease
        return j

    def heartbeat(self, claim):
        with self.tx() as db:
            j = self.owned(db, claim)
            now = time.time()
            self._alive(db, j["worker_id"], now)
            db.execute("UPDATE jobs SET heartbeat=?,lease_until=? WHERE id=?",
                       (now, now+self.cfg.lease, j["id"]))
            return j["status"]

    def finish(self, claim, error):
        with self.tx() as db:
            j = self.owned(db, claim)
            if j["status"] == "CANCEL_REQUESTED":
                transition(db, j, "CANCELLED", time.time())
            elif error.transient and j["attempt_count"] < j["max_attempts"]:
                transition(db, j, "QUEUED", time.time(), error=error,
                           delay=min(60, 2 ** min(6, j["attempt_count"]-1)))
            else:
                transition(db, j, "FAILED", time.time(), error=error)

    def begin_step(self, claim, step):
        with self.tx() as db:
            j = self.owned(db, claim)
            if j["status"] != "RUNNING":
                raise Problem("CANCELLED", "Cancellation requested.")
            prior = [r[0] for r in db.execute(
                "SELECT step FROM checkpoints WHERE job_id=? ORDER BY rowid", (j["id"],))]
            index = STEPS.index(step)
            if tuple(prior[:index]) != STEPS[:index]:
                raise conflict()
            # Invalidate the suffix of the dependency chain in the same transaction.
            obsolete = []
            for later in reversed(STEPS[STEPS.index(step):]):
                obsolete.extend(r[0] for r in db.execute(
                    "SELECT id FROM artifacts WHERE job_id=? AND role=?", (j["id"], later)))
                db.execute("DELETE FROM checkpoints WHERE job_id=? AND step=?", (j["id"], later))
                db.execute("DELETE FROM artifacts WHERE job_id=? AND role=?", (j["id"], later))
            j["current_step"] = step
            db.execute("UPDATE jobs SET current_step=?, progress=? WHERE id=?",
                       (step, STEPS.index(step)*20, j["id"]))
            event(db, j, time.time())
        for key in obsolete:
            guarded(self.cfg.obj(j["project_id"], key)).unlink(missing_ok=True)

    def checkpoint(self, claim, step, fingerprint, digest, key=None, temp=None, meta=None):
        with self.tx() as db:
            j = self.owned(db, claim)
            if j["status"] != "RUNNING":
                raise Problem("CANCELLED", "Cancellation requested.")
            if j["current_step"] != step:
                raise conflict()
            now = time.time()
            if temp is not None:
                dest = self.cfg.obj(j["project_id"], key)
                self.cfg.publish(temp, dest)
                db.execute("INSERT INTO artifacts VALUES(?,?,?,?,?,?,?)",
                           (key, j["id"], step, dest.stat().st_size, digest, json.dumps(meta), now))
            db.execute("INSERT INTO checkpoints VALUES(?,?,'SUCCEEDED',?,?,?,?,?)",
                       (j["id"], step, fingerprint, key, digest, now, VERSION))
            index = STEPS.index(step) + 1
            if index == len(STEPS):
                transition(db, j, "SUCCEEDED", now)
            else:
                db.execute("UPDATE jobs SET current_step=?,progress=? WHERE id=?",
                           (STEPS[index], index*20, j["id"]))
                event(db, j, now, "CHECKPOINT")
