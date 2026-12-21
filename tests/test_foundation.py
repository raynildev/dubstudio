import contextlib
import io
import json
import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from apps.api.handlers import health, system
from packages.engine import system as probes
from packages.engine.contracts import Artifact, Device, Stage, Task


class ProbeTests(unittest.TestCase):
    def test_health_is_independent(self):
        with patch("apps.api.handlers.inventory", side_effect=AssertionError):
            self.assertEqual(health(), {"service": "dubstudio", "stage": "A0", "status": "ok"})

    def test_cpu_fallback(self):
        with patch.object(probes, "cuda_devices", return_value=None), patch("shutil.which", return_value=None):
            result = system()
        self.assertEqual(result["profile"], "cpu")
        self.assertIsNone(result["cuda_devices"])
        self.assertEqual(result["tools"], {"ffmpeg": None, "ffprobe": None})
        self.assertGreater(result["disk_bytes"]["total"], 0)
        json.dumps(result)

    def test_cuda_is_only_a_candidate(self):
        with patch.object(probes, "cuda_devices", return_value=[{"name": None, "vram_bytes": None}]), \
             patch.object(probes, "tool_version", return_value=None):
            self.assertEqual(system()["profile"], "cuda-candidate")

    def test_memory_units_and_missing_values(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "meminfo"
            self.assertIsNone(probes.memory_bytes(path)["total"])
            path.write_text("MemTotal: 1024 kB\nMemAvailable: 90 kB\n")
            self.assertEqual(probes.memory_bytes(path), {"total": 1048576, "available": 92160})

    @patch("shutil.which", return_value="/local/ffmpeg")
    @patch("subprocess.run")
    def test_tool_version_and_timeout(self, run, which):
        run.return_value.stdout = "ffmpeg version 7.0 build"
        self.assertEqual(probes.tool_version("ffmpeg"), "7.0")
        self.assertEqual(run.call_args.args[0], ["/local/ffmpeg", "-version"])
        run.return_value.stdout = "unexpected"
        self.assertIsNone(probes.tool_version("ffmpeg"))
        run.side_effect = subprocess.TimeoutExpired("ffmpeg", 3)
        self.assertIsNone(probes.tool_version("ffmpeg"))


class ContractTests(unittest.TestCase):
    def test_language_required(self):
        with self.assertRaisesRegex(ValueError, "language"):
            Task("j", "u", Stage.TRANSLATE, Device.CPU, (), "settings")

    def test_consent_reference_required(self):
        voice = Artifact("voice_reference", "id", "a" * 64)
        for stage, inputs in [(Stage.SYNTHESIZE, (voice,)), (Stage.LIP_SYNC, ())]:
            with self.assertRaisesRegex(ValueError, "consent"):
                Task("j", "u", stage, Device.CPU, inputs, "settings", target_language="tr")
            task = Task("j", "u", stage, Device.CPU, inputs, "settings",
                        target_language="tr", consent_id="grant")
            self.assertEqual(task.consent_id, "grant")


class NotebookTests(unittest.TestCase):
    def test_clean_notebooks_and_cpu_cells(self):
        for name in ("00_environment", "01_benchmark"):
            nb = json.loads(Path(f"research/kaggle/{name}.ipynb").read_text())
            self.assertEqual(nb["nbformat"], 4)
            ns = {}
            for cell in nb["cells"]:
                if cell["cell_type"] == "code":
                    self.assertIsNone(cell["execution_count"])
                    self.assertFalse(cell["outputs"])
                    with contextlib.redirect_stdout(io.StringIO()):
                        exec(compile("".join(cell["source"]), name, "exec"), ns)
            if name == "00_environment":
                self.assertIn("disk_free_bytes", ns["info"])
            else:
                with self.assertRaises(ValueError):
                    ns["measure"](lambda: None, audio_seconds=0)
                calls = []
                report = ns["measure"](lambda: calls.append(1), audio_seconds=1)
                self.assertEqual(len(calls), 3)
                self.assertIsNone(report["peak_torch_bytes"])
