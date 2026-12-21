"""Run from repo root on Linux after building the web app. No external services."""

import contextlib
import os
from pathlib import Path
import select
import shutil
import socket
import subprocess
import sys
import time
import unittest

import httpx
from playwright.sync_api import expect, sync_playwright


ROOT = Path(__file__).resolve().parents[1]


def launch(stack, *command, **kwargs):
    proc = subprocess.Popen(command, **kwargs)

    def stop():
        proc.terminate()
        try:
            proc.wait(10)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
        if proc.stdout:
            proc.stdout.close()

    stack.callback(stop)
    return proc


class LiveTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        stack = contextlib.ExitStack()
        cls.addClassCleanup(stack.close)
        listener = stack.enter_context(socket.socket())
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
        api = launch(stack, sys.executable, "-m", "uvicorn", "apps.api.main:app",
                     "--fd", str(listener.fileno()), "--log-level", "warning",
                     cwd=ROOT, pass_fds=(listener.fileno(),))
        cls.client = stack.enter_context(httpx.Client(
            base_url=f"http://127.0.0.1:{port}", trust_env=False, timeout=10))
        for _ in range(100):
            if api.poll() is not None:
                raise RuntimeError("Uvicorn exited before readiness")
            try:
                if cls.client.get("/health").is_success:
                    break
            except httpx.ConnectError:
                pass
            time.sleep(.1)
        else:
            raise TimeoutError("Uvicorn readiness")
        cls.urls = {}
        for mode in ("preview", "dev"):
            web = launch(stack, "node", "tests/preview.mjs", mode, cwd=ROOT / "apps/web",
                         env=dict(os.environ, DUBSTUDIO_API_PORT=str(port)),
                         stdout=subprocess.PIPE, text=True)
            if not select.select([web.stdout], [], [], 20)[0]:
                raise TimeoutError(f"Vite {mode} readiness")
            cls.urls[mode] = f"http://127.0.0.1:{int(web.stdout.readline())}"
        pw = stack.enter_context(sync_playwright())
        cls.browser = stack.enter_context(pw.chromium.launch())
        print("Chromium", cls.browser.version, flush=True)

    def test_health_over_http(self):
        response = self.client.get("/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"service": "dubstudio", "stage": "A0", "status": "ok"})

    def test_system_over_http(self):
        response = self.client.get("/api/system")
        self.assertEqual(response.status_code, 200)
        info = response.json()
        self.assertGreater(info["logical_cpus"], 0)
        self.assertGreater(info["disk_bytes"]["free"], 0)
        self.assertGreater(info["memory_bytes"]["total"], 0)
        self.assertEqual(info["profile"], "cuda-candidate" if info["cuda_devices"] else "cpu")
        for tool in ("ffmpeg", "ffprobe"):
            self.assertTrue(shutil.which(tool), f"{tool} is required for integration")
            expected = subprocess.check_output([tool, "-version"], text=True, timeout=5).split()[2]
            self.assertEqual(info["tools"][tool], expected)
        print("HTTP 200", info["profile"], info["tools"], flush=True)

    def check_viewport(self, width, height, mobile, mode="preview"):
        url = self.urls[mode]
        context = self.browser.new_context(viewport={"width": width, "height": height},
                                           is_mobile=mobile, has_touch=mobile)
        self.addCleanup(context.close)
        page = context.new_page()
        errors, calls = [], []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.on("console", lambda msg: errors.append(msg.text) if msg.type == "error" else None)
        page.on("requestfailed", lambda request: errors.append(request.url))

        def observe(response):
            if response.status >= 400:
                errors.append((response.url, response.status))
            if response.status == 200:
                calls.append(response.url)

        page.on("response", observe)
        page.goto(url)
        expect(page.get_by_role("status")).to_have_text("API online", timeout=15000)
        with page.expect_response(url + "/api/system") as updated:
            page.get_by_role("button", name="Refresh").click()
        info = updated.value.json()
        expect(page.get_by_role("status")).to_have_text("API online")
        expect(page.locator("article strong").first).to_have_text(
            "CPU" if info["profile"] == "cpu" else "CUDA candidate")
        for name in ("ffmpeg", "ffprobe"):
            self.assertTrue(info["tools"][name])
            expect(page.locator("dl")).to_contain_text(info["tools"][name])
        self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), width)
        self.assertEqual(page.evaluate("window.innerWidth"), width)
        for route in ("/health", "/api/system"):
            self.assertEqual(calls.count(url + route), 2)
        if mode == "preview" and os.environ.get("DUBSTUDIO_SCREENSHOTS") == "1":
            out = ROOT / ".local" / "check"
            out.mkdir(parents=True, exist_ok=True)
            page.screenshot(path=out / f"dashboard-{width}.png", full_page=True)
        self.assertEqual(errors, [])
        print(f"{width}x{height} load and refresh, 0 errors", flush=True)

    def test_dev_proxy(self):
        self.check_viewport(1280, 800, False, mode="dev")

    def test_desktop(self):
        self.check_viewport(1440, 900, False)

    def test_mobile(self):
        self.check_viewport(390, 844, True)


if __name__ == "__main__":
    unittest.main(verbosity=2)
