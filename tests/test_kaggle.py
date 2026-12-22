"""Offline tests. No installed Kaggle client, credentials or external requests required."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from research.kaggle import prepare, report


class StagingTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        staging = patch.object(prepare, "STAGING", self.root / "out")
        staging.start()
        self.addCleanup(staging.stop)

    def test_private_two_file_packages(self):
        for name in prepare.NOTEBOOKS:
            folder = prepare.prepare(name, "example")
            self.assertEqual({p.name for p in folder.iterdir()}, {name+".ipynb", "kernel-metadata.json"})
            meta = json.loads((folder / "kernel-metadata.json").read_text())
            self.assertEqual(meta["id"], "example/" + meta["title"].lower().replace(" ", "-"))
            self.assertIs(meta["is_private"], True)
            self.assertIs(meta["enable_internet"], False)
            self.assertIs(meta["enable_gpu"], name == "00_environment")
            for key in ("dataset_sources", "competition_sources", "kernel_sources", "model_sources"):
                self.assertEqual(meta[key], [])
            with self.assertRaises(FileExistsError):
                prepare.prepare(name, "example")

    def test_invalid_owner(self):
        with self.assertRaises(ValueError):
            prepare.prepare("00_environment", "../other")

    def test_reject_public_or_executed_notebook(self):
        name = "00_environment"
        meta_file = name + ".example.json"
        data = json.loads((prepare.SOURCE / meta_file).read_text())
        dest = self.root / meta_file
        with patch.object(prepare, "SOURCE", self.root):
            dest.write_text(json.dumps(dict(data, is_private=False)))
            with self.assertRaises(ValueError):
                prepare.prepare(name, "example")
            dest.write_text(json.dumps(data))
            (self.root / data["code_file"]).write_text(json.dumps({"cells": [{"execution_count": 1}]}))
            with self.assertRaises(ValueError):
                prepare.prepare(name, "example")


class ReportTests(unittest.TestCase):
    def setUp(self):
        self.events = [dict(unix=i, event=s) for i, s in enumerate(
            ("submit", "response", "QUEUED", "RUNNING", "RUNNING", "COMPLETE"))]
        self.raw = dict(kaggle_workdir=True, visible_gpus=0, cuda_available=False,
                        gpu=[], cgroup_v2={}, cpu_model="test", notes="discard",
                        ffmpeg="ffmpeg version 6.0 discard")

    def test_cpu_fallback_and_field_filter(self):
        result = report.summarize(self.raw, self.events)
        self.assertFalse(result["gpu_verified"])
        self.assertIsNone(result["matrix"]["cpu_fp32_median_ms"])
        self.assertNotIn("discard", json.dumps(result))
        self.assertEqual(result["ffmpeg"], "6.0")

    def test_polling_does_not_claim_queue_duration(self):
        result = report.timings(self.events)
        self.assertIsNone(result["exact_queue_s"])
        self.assertEqual(result["submit_to_complete_s"], 5)
        self.assertEqual(result["first_running_to_complete_s"], 2)
        with self.assertRaises(ValueError):
            report.timings(self.events[:-1])

    def test_reject_untrusted_strings_and_nonfinite_measurements(self):
        for key, value in [("cpu_model", "https://example.org"), ("torch", "secret"),
                           ("notebook_seconds", float("nan")), ("visible_gpus", 1)]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                report.summarize(dict(self.raw, **{key: value}), self.events)

    def test_smoke_alone_cannot_validate_gpu(self):
        row = dict(model="test", smoke="passed", index=0)
        raw = dict(self.raw, visible_gpus=1, cuda_available=True, gpu=[row])
        self.assertFalse(report.summarize(raw, self.events)["gpu_verified"])
        row["fp16"] = dict(passed=True, max_abs_error=1, median_ms=1)
        with self.assertRaises(ValueError):
            report.summarize(raw, self.events)
