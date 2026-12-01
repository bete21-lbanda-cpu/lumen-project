import os
import sys
import unittest
from pathlib import Path
from fastapi.testclient import TestClient

os.environ["LUMEN_DEVICE_KEY"] = "test-device-key"
sys.path.insert(0, str(Path(__file__).parents[1]))
from app.stage2b_device_main import app
import app.api.routes.device_display as service


class IsolatedStage2BTests(unittest.TestCase):
    def setUp(self):
        with service.lock:
            service.pending = None
            service.history.clear()
            service.acknowledged.clear()
            service.last_sequence_by_session.clear()
        self.client = TestClient(app)
        self.h = {"X-Device-Key": "test-device-key"}

    def test_issue_ack_and_auth(self):
        self.assertEqual(self.client.get("/api/device/display/next", headers=self.h).status_code, 204)
        self.assertEqual(self.client.get("/api/device/display/test/state").status_code, 401)
        command = self.client.post("/api/device/display/test/issue", headers=self.h,
                                   json={"session_id": "s", "sequence": 0}).json()
        ack = {"session_id": command["session_id"], "command_id": command["command_id"],
               "dataset_id": command["dataset_id"], "source_timestamp": command["source_timestamp"],
               "sequence": command["sequence"], "displayed_mw": command["expected_display_mw"],
               "boot_id": "b", "render_counter": 1, "status": "rendered"}
        self.assertEqual(self.client.post("/api/device/display/ack", headers=self.h, json=ack).status_code, 200)
        self.assertEqual(self.client.post("/api/device/display/ack", headers=self.h, json=ack).status_code, 200)
        self.assertEqual(self.client.get("/api/device/display/test/state", headers=self.h).status_code, 200)


if __name__ == "__main__":
    unittest.main()
