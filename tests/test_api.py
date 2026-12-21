import unittest

from fastapi.testclient import TestClient

from apps.api.main import app


class ApiTests(unittest.TestCase):
    def test_liveness(self):
        with TestClient(app) as client:
            response = client.get("/health")
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json(), {"stage": "A0", "service": "dubstudio", "status": "ok"})
            self.assertEqual(client.post("/health").status_code, 405)

    def test_inventory(self):
        with TestClient(app) as client:
            response = client.get("/api/system")
            self.assertEqual(response.status_code, 200)
            self.assertEqual(set(response.json()["tools"]), {"ffmpeg", "ffprobe"})
