import json
import os
import sys
import unittest
from pathlib import Path

os.environ.setdefault("LUMEN_DEVICE_KEY", "test-device-key")
sys.path.insert(0, str(Path(__file__).parents[1]))

from fastapi.testclient import TestClient
from app.main import app


class DeviceDisplayServiceTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)
        self.headers = {"X-Device-Key": "test-device-key"}
        import app.api.routes.device_display as service
        with service.lock:
            service.pending = None
            service.history.clear()
            service.acknowledged.clear()
            service.last_sequence_by_session.clear()

    def issue(self, sequence, session="test-session"):
        response = self.client.post("/api/device/display/test/issue", headers=self.headers,
                                    json={"sequence": sequence, "session_id": session})
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def ack(self, command, boot="boot-a", counter=1):
        body = {"session_id": command["session_id"], "command_id": command["command_id"],
                "dataset_id": command["dataset_id"], "source_timestamp": command["source_timestamp"],
                "sequence": command["sequence"], "displayed_mw": command["expected_display_mw"],
                "boot_id": boot, "render_counter": counter, "status": "rendered"}
        return self.client.post("/api/device/display/ack", headers=self.headers,
                                content=json.dumps(body, separators=(",", ":")))

    def test_sequences_and_duplicate_ack(self):
        for sequence in (0, 24, 52):
            command = self.issue(sequence, f"session-{sequence}")
            self.assertEqual(self.client.get("/api/device/display/next", headers=self.headers).json(), command)
            first = self.ack(command)
            self.assertEqual(first.status_code, 200, first.text)
            duplicate = self.ack(command, counter=2)
            self.assertEqual(duplicate.status_code, 200)
            self.assertEqual(duplicate.json()["command_id"], command["command_id"])

    def test_auth_and_validation(self):
        self.assertEqual(self.client.get("/api/device/display/next").status_code, 401)
        self.assertEqual(self.client.post("/api/device/display/test/issue", headers=self.headers,
                                          json={"sequence": 96, "session_id": "x"}).status_code, 422)
        command = self.issue(0)
        bad = dict(command, source_timestamp="2024-05-01 00:15:00")
        response = self.client.post("/api/device/display/ack", headers=self.headers,
                                    json={"session_id": command["session_id"], "command_id": command["command_id"],
                                          "dataset_id": command["dataset_id"], "source_timestamp": bad["source_timestamp"],
                                          "sequence": command["sequence"], "displayed_mw": command["expected_display_mw"],
                                          "boot_id": "b", "render_counter": 1, "status": "rendered"})
        self.assertEqual(response.status_code, 422)

    def test_conflicting_and_stale_commands(self):
        command = self.issue(24, "s")
        conflict = self.client.post("/api/device/display/test/issue", headers=self.headers,
                                    json={"sequence": 52, "session_id": "other"})
        self.assertEqual(conflict.status_code, 409)
        self.assertEqual(self.ack(command).status_code, 200)
        stale = self.client.post("/api/device/display/test/issue", headers=self.headers,
                                 json={"sequence": 24, "session_id": "s"})
        self.assertEqual(stale.status_code, 409)


if __name__ == "__main__":
    unittest.main()
