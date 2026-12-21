import contextlib
import io
import os
import shutil
import unittest
from pathlib import Path
from types import SimpleNamespace

import nbformat


class NotebookContractTests(unittest.TestCase):
    def test_notebook_schemas(self):
        for name in ("00_environment", "01_benchmark"):
            nb = nbformat.read(f"research/kaggle/{name}.ipynb", as_version=4)
            nbformat.validate(nb)

    def test_host_inventory(self):
        notebook = nbformat.read("research/kaggle/00_environment.ipynb", as_version=4)
        scope = {}
        with contextlib.redirect_stdout(io.StringIO()):
            exec(notebook.cells[1].source, scope)
        report = scope["info"]
        self.assertEqual(report["host_logical_cpus"], os.cpu_count())
        if hasattr(os, "sched_getaffinity"):
            self.assertEqual(report["affinity_cpus"], len(os.sched_getaffinity(0)))
        if Path("/proc/meminfo").exists():
            ram = int(Path("/proc/meminfo").read_text().split("MemTotal:")[1].split()[0]) * 1024
            self.assertEqual(report["host_ram_bytes"], ram)
        work = "/kaggle/working" if report["kaggle_workdir"] else "."
        self.assertEqual(report["disk_total_bytes"], shutil.disk_usage(work).total)

    def test_device_units_and_failure_reporting_with_stub(self):
        notebook = nbformat.read("research/kaggle/00_environment.ipynb", as_version=4)
        scope = {}
        with contextlib.redirect_stdout(io.StringIO()):
            exec(notebook.cells[1].source, scope)

        def unavailable(*args, **kwargs):
            raise RuntimeError("unable to run tensor")

        cuda = SimpleNamespace(is_available=lambda: True, device_count=lambda: 1,
                               get_device_properties=lambda i: SimpleNamespace(
                                   name="test device", total_memory=8 * 1024**3))
        stub = SimpleNamespace(cuda=cuda, __version__="fixture",
                               version=SimpleNamespace(cuda="fixture"), ones=unavailable)
        report = {"gpu": []}
        scope["inspect_torch"](report, stub)
        self.assertEqual(report["gpu"][0]["vram_gib"], 8)
        self.assertEqual(report["gpu"][0]["smoke"], "failed")
