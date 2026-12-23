import concurrent.futures
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import time
import unittest
from dataclasses import replace
from unittest.mock import patch
import wave

from fastapi import FastAPI
from fastapi.testclient import TestClient

from a1_support import synthetic, workspace
from apps.api.studio import install
from packages.engine import media
from packages.engine.repository import LostLease, Repository, STEPS, transition
from packages.engine.storage import Problem, Settings, checksum, uid
from packages.engine.worker import Worker


class ProcessingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = workspace()
        cls.addClassCleanup(tmp.cleanup)
        root = Path(tmp.name)
        cls.video = synthetic(root / "video.mp4", video=True)
        cls.silent = synthetic(root / "silent.mp4", video=True, audio=False)
        cls.tone = synthetic(root / "audio.wav")

    def setUp(self):
        tmp = workspace()
        self.addCleanup(tmp.cleanup)
        self.cfg = Settings(Path(tmp.name) / "storage", lease=5, reserve_bytes=1024)
        self.repo = Repository(self.cfg)
        self.app = FastAPI()
        install(self.app)
        self.app.state.repo = self.repo
        self.client = TestClient(self.app, base_url="http://127.0.0.1", headers={"X-DubStudio": "1"})
        self.addCleanup(self.client.close)
        p = self.client.post("/api/projects", json={"name": "Test"})
        self.assertEqual(p.status_code, 201)
        self.pid = p.json()["id"]
        self.base = "/api/projects/" + self.pid

    def upload(self, path, content=None, name=None):
        return self.client.post(self.base + "/media", content=content if content is not None else path.read_bytes(),
                                headers={"X-Filename": name or path.name, "Content-Type": "application/octet-stream"})

    def submit(self, path=None):
        r = self.upload(path or self.tone)
        self.assertEqual(r.status_code, 201, r.text)
        r = self.client.post(self.base + "/jobs")
        self.assertEqual(r.status_code, 202, r.text)
        self.assertNotIn("token", r.json())
        return r.json()["id"]

    def test_restart_migration_wal(self):
        repo = Repository(self.cfg)
        self.assertEqual(repo.projects()[0]["name"], "Test")
        with repo.tx() as db:
            for pragma, value in (("user_version", 1), ("journal_mode", "wal"),
                                  ("foreign_keys", 1), ("busy_timeout", 5000), ("synchronous", 2)):
                self.assertEqual(db.execute("PRAGMA " + pragma).fetchone()[0], value)
            db.execute("PRAGMA user_version=42")
        with self.assertRaisesRegex(Problem, "SCHEMA"):
            Repository(self.cfg)

    def test_corrupt_db_safe_failure(self):
        self.repo.file.write_bytes(b"broken local database")
        response = self.client.get("/api/projects")
        self.assertEqual(response.status_code, 503)
        self.assertNotIn(str(self.cfg.root), response.text)
        self.assertNotIn("Traceback", response.text)

    def test_local_only_and_invalid_inputs(self):
        for headers in ({"Origin": "https://example.org"}, {"Host": "example.org"}, {"X-DubStudio": ""}):
            self.assertEqual(self.client.post("/api/projects", json={"name": "Test"}, headers=headers).status_code, 403)
        self.assertEqual(self.client.post("/api/projects", json={"name": "  "}).status_code, 422)
        self.assertEqual(self.client.get("/api/projects/not-an-id").status_code, 422)
        self.assertEqual(self.client.post(self.base + "/jobs?backend=remote_gpu").status_code, 501)

    def test_names_protocols_invalid_and_partial_upload(self):
        for name in ("../bad.mp4", "%2e%2e%2fmedia.wav", "a;touch%20FLAG.wav", r"C:\test.wav",
                     "-i.wav", "a$(id).wav", "a%00.wav", "http://example.invalid/file.wav", "run.exe"):
            self.assertIn(self.upload(self.tone, name=name).status_code, (400, 415))
        for body in (b"broken", b"#EXTM3U\nhttps://example.invalid/bad.ts\n", self.tone.read_bytes()):
            self.assertEqual(self.upload(self.video, body).status_code, 422)
        self.assertEqual(self.upload(self.video, b"").status_code, 400)
        r = self.client.post(self.base + "/media", content=b"abc", headers={
            "Content-Length": "7", "Content-Type": "application/octet-stream", "X-Filename": "test.mp4"})
        self.assertEqual(r.status_code, 400)
        self.assertEqual(self.repo.project(self.pid)["status"], "EMPTY")
        for area in ("source", "temp"):
            self.assertEqual(list(self.cfg.folder(self.pid, area).iterdir()), [])

    def test_size_and_disk_limits(self):
        self.app.state.repo = Repository(replace(self.cfg, upload_bytes=16))
        self.assertEqual(self.upload(self.tone).status_code, 413)
        self.assertEqual(self.upload(self.tone, iter([b"abc", b"x" * 16])).status_code, 413)
        self.app.state.repo = Repository(replace(self.cfg, reserve_bytes=2**60))
        self.assertEqual(self.upload(self.tone).status_code, 507)
        self.assertEqual(self.repo.project(self.pid)["status"], "EMPTY")
        self.assertFalse(list(self.cfg.folder(self.pid, "temp").iterdir()))

    def test_symlinks_and_source_integrity(self):
        folder = self.cfg.folder(self.pid, "source")
        folder.rmdir()
        folder.symlink_to(self.cfg.root)
        self.assertEqual(self.upload(self.tone).status_code, 409)
        folder.unlink()
        folder.mkdir()
        jid = self.submit()
        original = next(folder.iterdir())
        original.unlink()
        original.symlink_to(self.tone)
        Worker(self.repo).run_once()
        self.assertEqual(self.repo.job(jid)["error_code"], "UNSAFE_PATH")

    def test_video_metadata_and_immutable_source(self):
        jid = self.submit(self.video)
        m = self.client.get(self.base + "/media").json()
        self.assertEqual(m["sha256"], hashlib.sha256(self.video.read_bytes()).hexdigest())
        self.assertEqual(self.upload(self.tone).status_code, 409)
        self.assertEqual(self.client.post(self.base + "/jobs").status_code, 409)
        self.assertTrue(m["metadata"]["has_audio"])
        video, audio = m["metadata"]["tracks"]
        self.assertEqual((video["width"], video["height"], video["fps"]), (160, 90, 24))
        self.assertEqual(audio["sample_rate"], 48000)
        Worker(self.repo).serve(True)
        detail = self.client.get("/api/jobs/" + jid).json()
        self.assertEqual(detail["status"], "SUCCEEDED", detail)
        item = detail["artifacts"][-1]
        self.assertEqual(self.client.get(self.base + "/artifacts/" + item["id"]).status_code, 200)
        other = self.repo.create("Other")["id"]
        self.assertEqual(self.client.get(f"/api/projects/{other}/artifacts/" + item["id"]).status_code, 404)
        self.assertEqual(self.client.get("/storage/" + item["id"]).status_code, 404)
        self.assertEqual(checksum(self.cfg.obj(self.pid, m["id"], True)), m["sha256"])
        self.assertEqual(self.client.post("/api/jobs/"+jid+"/retry").status_code, 409)

    def test_silent_video_and_manual_retry(self):
        jid = self.submit(self.silent)
        self.assertFalse(self.repo.source(self.pid)["metadata"]["has_audio"])
        Worker(self.repo).run_once()
        self.assertEqual(self.repo.job(jid)["error_code"], "NO_AUDIO")
        r = self.client.post("/api/jobs/" + jid + "/retry")
        self.assertEqual(r.json()["status"], "QUEUED")
        self.assertEqual(self.client.post("/api/jobs/" + jid + "/cancel").json()["status"], "CANCELLED")
        self.assertIsNone(self.repo.claim(uid()))

    def test_atomic_claim_heartbeat_and_fencing(self):
        jid = self.submit()
        with concurrent.futures.ThreadPoolExecutor(2) as pool:
            claims = list(pool.map(self.repo.claim, (uid(), uid())))
        self.assertEqual(claims.count(None), 1)
        old = next(c for c in claims if c)
        self.repo.heartbeat(old)
        self.assertGreater(self.repo.job(jid)["lease_until"], old["lease_until"])
        with self.repo.tx() as db:
            db.execute("UPDATE jobs SET lease_until=0 WHERE id=?", (jid,))
        new = self.repo.claim(uid())
        self.assertNotEqual(old["token"], new["token"])
        with self.assertRaises(LostLease):
            self.repo.checkpoint(old, "validate", "bad", "bad")
        with self.assertRaises(Problem), self.repo.tx() as db:
            transition(db, new, "RUNNING", time.time())
        self.repo.command(jid, "cancel")
        with self.repo.tx() as db:
            db.execute("UPDATE jobs SET lease_until=0 WHERE id=?", (jid,))
        self.assertIsNone(self.repo.claim(uid()))
        self.assertEqual(self.repo.job(jid)["status"], "CANCELLED")

    def test_transient_backoff_and_corrupt_artifact_repair(self):
        jid = self.submit()
        real = media.convert

        def transient(cfg, src, dest, analysis, pulse):
            if analysis:
                raise Problem("TRANSIENT", "Temporary failure.", transient=True)
            real(cfg, src, dest, analysis, pulse)

        with patch.object(media, "convert", transient):
            Worker(self.repo).run_once()
        j = self.repo.job(jid)
        self.assertEqual(j["status"], "QUEUED")
        self.assertAlmostEqual(j["available_at"] - j["updated_at"], 1)
        self.assertIsNone(self.repo.claim(uid()))
        a = j["artifacts"][0]
        path = self.cfg.obj(self.pid, a["id"])
        path.chmod(0o600)
        path.write_bytes(b"corrupt")
        time.sleep(1.05)
        Worker(Repository(self.cfg)).run_once()
        result = self.repo.job(jid)
        self.assertEqual(result["status"], "SUCCEEDED")
        self.assertNotEqual(result["artifacts"][0]["id"], a["id"])
        self.assertEqual(result["checkpoints"][:2], j["checkpoints"][:2])
        self.assertEqual(result["attempt_count"], 2)

    def test_hard_interruption_preserves_valid_checkpoints(self):
        jid = self.submit()
        # Pause only the disposable worker after the committed extraction.
        script = """
import signal
from packages.engine.worker import Worker, Settings, Repository
class PausingRepo(Repository):
    def checkpoint(self, claim, step, *args):
        super().checkpoint(claim, step, *args)
        if step == "extract":
            print("saved", flush=True)
            signal.pause()
Worker(PausingRepo(Settings.load())).serve(True)
"""
        env = dict(os.environ, DUBSTUDIO_ROOT=str(self.cfg.root), DUBSTUDIO_LEASE="2",
                   DUBSTUDIO_RESERVE_BYTES="1024")
        proc = subprocess.Popen([sys.executable, "-c", script], env=env, stdout=subprocess.PIPE)
        try:
            import select
            self.assertTrue(select.select([proc.stdout], [], [], 25)[0])
            self.assertEqual(proc.stdout.readline(), b"saved\n")
            before = self.repo.job(jid)
            self.assertEqual(len(before["checkpoints"]), 3)
            self.assertIsNone(self.repo.claim(uid()))
        finally:
            proc.kill()
            proc.wait(5)
            proc.stdout.close()
        time.sleep(2.1)
        subprocess.run([sys.executable, "-m", "packages.engine.worker", "--once"],
                       env=env, check=True, timeout=30)
        result = Repository(self.cfg).job(jid)
        self.assertEqual(result["status"], "SUCCEEDED", result)
        self.assertEqual(result["checkpoints"][:3], before["checkpoints"])
        self.assertEqual([c["step"] for c in result["checkpoints"]], list(STEPS))
        self.assertEqual(result["attempt_count"], 2)
        item = result["artifacts"][-1]
        out = self.cfg.obj(self.pid, item["id"])
        self.assertEqual(checksum(out), item["sha256"])
        with wave.open(str(out)) as wav:
            self.assertEqual((wav.getframerate(), wav.getnchannels(), wav.getsampwidth(),
                              wav.getnframes()), (16000, 1, 2, 16000))
        self.assertIsNone(self.repo.claim(uid()))
        with self.repo.tx() as db:
            self.assertEqual(db.execute("SELECT count(*) FROM job_events WHERE status='SUCCEEDED'").fetchone()[0], 1)

    def test_running_ffmpeg_cancellation_and_timeout(self):
        tone = synthetic(self.cfg.root / "slow.wav", seconds=6)
        jid = self.submit(tone)
        original_run = media.run
        popen = subprocess.Popen
        children = []

        def paced(tool, args, *rest):
            if tool == "ffmpeg":
                args = ["-re", *args]
            return original_run(tool, args, *rest)

        def capture(*args, **kwargs):
            p = popen(*args, **kwargs)
            children.append(p)
            return p

        with patch.object(media, "run", paced), patch.object(subprocess, "Popen", capture):
            with concurrent.futures.ThreadPoolExecutor(1) as pool:
                future = pool.submit(Worker(self.repo).run_once)
                for _ in range(200):
                    if children and Path(f"/proc/{children[0].pid}/comm").read_text().strip() == "ffmpeg":
                        break
                    time.sleep(.03)
                else:
                    self.fail("FFmpeg did not start")
                result = self.repo.command(jid, "cancel")
                self.assertEqual(result["status"], "CANCEL_REQUESTED")
                future.result(12)
            self.assertEqual(self.repo.job(jid)["status"], "CANCELLED")
            self.assertIsNotNone(children[0].poll())
            with self.cfg.temp(self.pid, uid()) as dest, self.assertRaisesRegex(Problem, "TIMEOUT"):
                media.convert(replace(self.cfg, timeout=1), tone, dest, False, lambda: None)
        self.assertIsNotNone(children[-1].poll())
        self.assertFalse(list(self.cfg.folder(self.pid, "temp").iterdir()))

    def test_container_matrix_real_audio(self):
        for ext in ("mp4", "mkv", "webm", "mov", "wav", "mp3", "flac", "m4a", "ogg"):
            with self.subTest(ext=ext):
                src = synthetic(self.cfg.root / ("fixture." + ext))
                self.pid = self.repo.create("Container " + ext)["id"]
                self.base = "/api/projects/" + self.pid
                jid = self.submit(src)
                self.assertTrue(Worker(self.repo).run_once())
                result = self.repo.job(jid)
                self.assertEqual(result["status"], "SUCCEEDED", result["error_code"])
                audio = result["artifacts"][-1]["metadata"]["tracks"][0]
                self.assertEqual((audio["sample_rate"], audio["channels"], audio["codec"]),
                                 (16000, 1, "pcm_s16le"))

    def test_failed_validation_and_abandoned_temp_cleanup(self):
        jid = self.submit()
        worker = Worker(self.repo)
        with patch.object(media, "verify", side_effect=Problem("QUEUE", "Temporary.", transient=True)):
            worker.run_once()
        j = self.repo.job(jid)
        self.assertEqual(j["status"], "QUEUED")
        self.assertEqual(j["progress"], 40)
        self.assertFalse(list(self.cfg.folder(self.pid, "temp").iterdir()))
        with self.repo.tx() as db:
            db.execute("UPDATE jobs SET available_at=0")
        claim = self.repo.claim(uid())
        part = self.cfg.folder(self.pid, "temp") / (claim["token"] + "-" + uid() + ".part")
        part.write_bytes(b"partial")
        with self.repo.tx() as db:
            db.execute("UPDATE jobs SET lease_until=0")
        self.assertTrue(Worker(self.repo).run_once())
        self.assertFalse(part.exists())
        self.assertEqual(self.repo.job(jid)["status"], "SUCCEEDED")

    def test_invalid_source_and_retry_ceiling(self):
        jid = self.submit()
        path = self.cfg.obj(self.pid, self.repo.source(self.pid)["id"], True)
        self.assertEqual(path.stat().st_mode & 0o777, 0o400)
        path.chmod(0o600)
        path.write_bytes(b"changed")
        Worker(self.repo).run_once()
        self.assertEqual(self.repo.job(jid)["error_code"], "SOURCE_CHANGED")
        self.repo.command(jid, "retry")
        for i in range(self.cfg.attempts):
            with self.repo.tx() as db:
                db.execute("UPDATE jobs SET available_at=0")
            claim = self.repo.claim(uid())
            self.repo.finish(claim, Problem("IO", "Temporary.", transient=True))
        self.assertEqual(self.repo.job(jid)["status"], "FAILED")
        self.assertIsNone(self.repo.claim(uid()))

    def test_tool_failure_and_protocol_policy(self):
        with patch.object(media.subprocess, "Popen", wraps=subprocess.Popen) as popen:
            media.probe(self.cfg, self.video, "mp4")
            args = popen.call_args.args[0]
            self.assertEqual(args[args.index("-protocol_whitelist") + 1], "fd")
            self.assertNotIn(str(self.video), args)
            self.assertFalse(popen.call_args.kwargs.get("shell", False))
        with patch.object(media.shutil, "which", return_value=None):
            self.assertEqual(self.upload(self.video).json()["code"], "TOOL_UNAVAILABLE")
        with self.cfg.temp(self.pid, uid()) as dest:
            with self.assertRaisesRegex(Problem, "OUTPUT_LIMIT"):
                media.convert(replace(self.cfg, output_bytes=2048), self.tone, dest, False, lambda: None)

    def test_missing_artifact_rebuilds_only_its_suffix(self):
        jid = self.submit()
        real = media.verify

        def stop_at_final_check(cfg, path, analysis, previous, pulse):
            if analysis and path.suffix == ".wav":
                raise Problem("TEMPORARY", "Temporary.", transient=True)
            return real(cfg, path, analysis, previous, pulse)

        with patch.object(media, "verify", stop_at_final_check):
            Worker(self.repo).run_once()
        before = self.repo.job(jid)
        self.assertEqual(len(before["checkpoints"]), 4)
        self.cfg.obj(self.pid, before["artifacts"][1]["id"]).unlink()
        with self.repo.tx() as db:
            db.execute("UPDATE jobs SET available_at=0")
        Worker(self.repo).run_once()
        after = self.repo.job(jid)
        self.assertEqual(after["status"], "SUCCEEDED")
        self.assertEqual(before["checkpoints"][:3], after["checkpoints"][:3])
        self.assertNotEqual(before["artifacts"][1]["id"], after["artifacts"][1]["id"])

    def test_idle_worker_shutdown_and_status(self):
        proc = subprocess.Popen([sys.executable, "-m", "packages.engine.worker"],
                                env=dict(os.environ, DUBSTUDIO_ROOT=str(self.cfg.root)))
        try:
            for _ in range(120):
                if self.repo.queue()["workers"]:
                    break
                time.sleep(.05)
            self.assertEqual(self.client.get("/api/queue").json()["workers"], 1)
        finally:
            proc.terminate()
            proc.wait(8)
        self.assertEqual(proc.returncode, 0)
        self.assertEqual(self.repo.queue()["workers"], 0)

    def test_second_upload_and_database_link_blocked(self):
        with self.cfg.upload_slot(self.pid):
            self.assertEqual(self.upload(self.video).status_code, 409)
        sidecar = self.cfg.root / "studio.sqlite3-wal"
        sidecar.symlink_to(self.tone)
        self.assertEqual(self.client.get("/api/projects").json()["code"], "UNSAFE_PATH")
