"""Offline HTTP and real OCR integration test against temporary evidence."""
import asyncio
import hashlib
import json
import tempfile
import time
import unittest
from pathlib import Path
from run import load_web_packages

load_web_packages()
import httpx
from receiver import create_app, RecognitionEngine, LIMIT, connect, process_one
from contextlib import closing


class PushTest(unittest.TestCase):
    def test_receipt_to_ocr(self):
        asyncio.run(self.check())

    async def check(self):
        evidence = Path(__file__).resolve().parents[1] / "ocr_experiment/stage2c_sync_test/batch_96/evidence"
        samples = [next(evidence.glob(f"*/seq_{i:03}_*.jpg")) for i in (0, 52)]
        models = []
        def factory():
            models.append(RecognitionEngine())
            return models[-1]
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            app = create_app(root, "test-camera", "test-only", factory)
            async with app.router.lifespan_context(app), httpx.AsyncClient(
                    transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
                h = {"content-type":"image/jpeg", "x-device-id":"test-camera", "x-device-key":"test-only",
                     "x-boot-id":"a"*32, "x-capture-seq":"1", "x-uptime-ms":"5000"}
                async def send(data, **overrides):
                    return await client.post("/api/acquisition/image", content=data, headers=h | overrides)
                a, b = [path.read_bytes() for path in samples]
                for override in ({"x-device-key":"invalid"}, {"x-device-id":"other"}):
                    self.assertEqual((await send(a, **override)).status_code, 401)
                self.assertEqual((await send(b"broken")).status_code, 422)
                self.assertEqual((await send(bytes(LIMIT+1))).status_code, 413)
                self.assertEqual((await send(a, **{"content-type":"text/plain"})).status_code, 415)
                first = await send(a)
                self.assertEqual(first.status_code, 202)
                duplicate = await send(a)
                self.assertEqual(duplicate.status_code, 200)
                self.assertEqual(duplicate.json(), first.json())
                self.assertEqual((await send(b)).status_code, 409)
                for seq, data in ((2, a), (3, b)):
                    self.assertEqual((await send(data, **{"x-capture-seq":str(seq)})).status_code, 202)
                deadline = time.monotonic() + 120
                while len(list(root.glob("*.json"))) < 3 and time.monotonic() < deadline:
                    await asyncio.sleep(0.1)
                records = sorted((json.loads(p.read_text()) for p in root.glob("*.json")),
                                 key=lambda r:r["capture_sequence"])
                self.assertEqual(len(models), 1)
                self.assertEqual([r["demand_mw"] for r in records], [32.58,32.58,64.84])
                for r, data in zip(records, (a,a,b)):
                    self.assertEqual((root/r["image_filename"]).read_bytes(), data)
                    self.assertEqual(r["sha256"], hashlib.sha256(data).hexdigest())
                    self.assertEqual(r["status"], "accepted")
                    print(r["raw_text"], r["inference_ms"], r["server_elapsed_ms"])

    def test_rejection_and_worker_error(self):
        from unittest.mock import Mock
        import sqlite3
        from PIL import Image
        import io
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            data = io.BytesIO()
            Image.new("RGB", (800, 600)).save(data, "JPEG")
            with closing(connect(root)) as db, db:
                db.execute("CREATE TABLE captures(id,device,boot,seq,uptime,received,digest,jpeg,status,result)")
                for seq in (1, 2):
                    db.execute("INSERT INTO captures VALUES(?, 'cam', 'boot', ?, 5, '2026-11-23T00:00:00+00:00', '', ?, 'queued', NULL)",
                               (str(seq), seq, data.getvalue()))
            engine = Mock()
            engine.recognize.side_effect = [([], "46.", 0.84, 2), RuntimeError("test inference failure")]
            for seq, status in [(1,"rejected"), (2,"ocr_error")]:
                self.assertTrue(process_one(root, engine))
                record = json.loads((root/f"{seq}.json").read_text())
                self.assertEqual(record["status"], status)
                self.assertIsNone(record["demand_mw"])
            self.assertFalse(process_one(root, engine))


if __name__ == "__main__":
    unittest.main()
