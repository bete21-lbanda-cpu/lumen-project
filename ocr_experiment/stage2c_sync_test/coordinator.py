"""Supervised Stage 2C synchronized display/camera/OCR coordinator.

This module is inert until ``run_cycle`` is called. It never writes PostgreSQL
and never substitutes the known source value for an OCR result.
"""
from __future__ import annotations

import hashlib
import json
import time
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from PIL import Image

from optional_unit_parser import parse_optional_mw

ROOT = Path(__file__).resolve().parents[2]
CROP = (340, 310, 595, 365)
DATASET_ID = "FY2025_CITY_SOUTH_20240501_96"


class RecognitionEngine:
    """One cached PP-OCRv5 recognizer, reusable across sequential cycles."""
    def __init__(self, model_name: str = "PP-OCRv5_server_rec", device: str = "cpu", factory=None):
        started = time.monotonic()
        if factory is None:
            from paddleocr import TextRecognition
            factory = TextRecognition
        self.model = factory(model_name=model_name, device=device)
        self.initialization_ms = (time.monotonic() - started) * 1000
        self.initializations = 1

    def recognize(self, crop_image):
        started = time.monotonic()
        import numpy as np
        outputs = self.model.predict(input=np.asarray(crop_image.convert("RGB")), batch_size=1)
        elapsed_ms = (time.monotonic() - started) * 1000
        raw = [item.json for item in outputs]
        result = raw[0].get("res", {}) if len(raw) == 1 else {}
        return raw, result.get("rec_text", ""), result.get("rec_score"), elapsed_ms


@dataclass
class CycleResult:
    success: bool
    status: str
    error: str = ""
    image_path: str = ""
    image_sha256: str = ""
    session_id: str = ""
    command_id: str = ""
    dataset_id: str = ""
    sequence: int | None = None
    historical_timestamp: str = ""
    capture_timestamp: str = ""
    boot_id: str = ""
    render_counter: int | None = None
    raw_ocr_text: str = ""
    raw_ocr_output: Any = None
    ocr_confidence: float | None = None
    parsed_mw: float | None = None
    expected_mw: float | None = None
    absolute_error_mw: float | None = None
    state_verified: bool = False
    command_issue_ms: float | None = None
    acknowledgement_ms: float | None = None
    camera_capture_ms: float | None = None
    ocr_inference_ms: float | None = None
    total_cycle_ms: float | None = None
    model_initialization_ms: float | None = None


def request_json(base_url: str, path: str, key: str, method: str = "GET", body: dict | None = None):
    data = None if body is None else json.dumps(body).encode()
    request = urllib.request.Request(base_url.rstrip("/") + path, data=data, method=method,
                                     headers={"X-Device-Key": key, "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            payload = response.read()
            return response.status, json.loads(payload) if payload else None
    except urllib.error.HTTPError as exc:
        payload = exc.read().decode(errors="replace")
        raise RuntimeError(f"HTTP {exc.code}: {payload}") from exc


def wait_for_ack(base_url: str, key: str, command: dict, timeout_s: float, poll_s: float):
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        _, state = request_json(base_url, "/api/device/display/test/state", key)
        for ack in state.get("acknowledgements", []):
            if (ack.get("command_id") == command["command_id"] and
                    ack.get("session_id") == command["session_id"]):
                return ack
        time.sleep(poll_s)
    raise TimeoutError("no matching ESP32-S3 acknowledgement before timeout")


def recognize(crop_image):
    """Run the existing cached PaddleOCR recognition model lazily."""
    engine = RecognitionEngine()
    raw, text, confidence, _ = engine.recognize(crop_image)
    return raw, text, confidence


def capture_jpeg(camera_url: str, destination: Path):
    request = urllib.request.Request(camera_url, method="GET")
    with urllib.request.urlopen(request, timeout=15) as response:
        payload = response.read()
    if not payload.startswith(b"\xff\xd8\xff"):
        raise ValueError("camera response is not a JPEG")
    destination.write_bytes(payload)
    with Image.open(destination) as image:
        image.load()
        if image.format != "JPEG" or image.size != (800, 600):
            raise ValueError(f"expected 800x600 JPEG, got {image.format} {image.size}")
    return hashlib.sha256(payload).hexdigest()


def run_cycle(base_url: str, device_key: str, camera_url: str, sequence: int,
              output_dir: Path, settle_s: float = 2.0, ack_timeout_s: float = 30.0,
              poll_s: float = 0.5, recognition_engine: RecognitionEngine | None = None) -> CycleResult:
    session_id = f"stage2c-{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')}"
    output_dir = output_dir / session_id
    output_dir.mkdir(parents=True, exist_ok=False)
    result = CycleResult(False, "started", session_id=session_id, sequence=sequence)
    total_start = time.monotonic()
    try:
        phase_start = time.monotonic()
        _, command = request_json(base_url, "/api/device/display/test/issue", device_key, "POST",
                                  {"session_id": session_id, "sequence": sequence})
        result.command_issue_ms = (time.monotonic() - phase_start) * 1000
        result.command_id = command["command_id"]
        result.dataset_id = command["dataset_id"]
        result.historical_timestamp = command["source_timestamp"]
        result.expected_mw = float(command["expected_display_mw"])
        if result.dataset_id != DATASET_ID:
            raise ValueError("unexpected dataset identity")
        phase_start = time.monotonic()
        ack = wait_for_ack(base_url, device_key, command, ack_timeout_s, poll_s)
        result.acknowledgement_ms = (time.monotonic() - phase_start) * 1000
        required = ("command_id", "session_id", "dataset_id", "sequence", "source_timestamp", "boot_id", "render_counter")
        if any(not ack.get(field) and field not in {"sequence", "render_counter"} for field in required):
            raise ValueError("acknowledgement missing identity fields")
        if (ack["dataset_id"], ack["sequence"], ack["source_timestamp"]) != (result.dataset_id, sequence, result.historical_timestamp):
            raise ValueError("acknowledgement identity mismatch")
        result.boot_id = ack["boot_id"]
        result.render_counter = ack["render_counter"]
        time.sleep(settle_s)
        _, state = request_json(base_url, "/api/device/display/test/state", device_key)
        result.state_verified = any(a.get("command_id") == result.command_id and a.get("boot_id") == result.boot_id
                                    for a in state.get("acknowledgements", [])) and state.get("pending") is None
        if not result.state_verified:
            raise ValueError("display state could not be verified immediately before capture")
        filename = f"seq_{sequence:03d}_{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')}.jpg"
        destination = output_dir / filename
        phase_start = time.monotonic()
        result.image_sha256 = capture_jpeg(camera_url, destination)
        result.camera_capture_ms = (time.monotonic() - phase_start) * 1000
        result.image_path = str(destination)
        result.capture_timestamp = datetime.now(timezone.utc).isoformat()
        with Image.open(destination) as image:
            crop = image.crop(CROP)
            phase_start = time.monotonic()
            if recognition_engine is None:
                local_engine = RecognitionEngine()
                result.model_initialization_ms = local_engine.initialization_ms
                raw, text, confidence, result.ocr_inference_ms = local_engine.recognize(crop)
            else:
                raw, text, confidence, result.ocr_inference_ms = recognition_engine.recognize(crop)
        result.raw_ocr_text = text
        result.raw_ocr_output = raw
        result.ocr_confidence = confidence
        result.parsed_mw = parse_optional_mw(text)
        if result.parsed_mw is None:
            result.status = "ocr_rejected"
        else:
            result.absolute_error_mw = abs(result.parsed_mw - result.expected_mw)
            result.status = "ocr_match" if result.parsed_mw == result.expected_mw else "ocr_mismatch"
        result.success = result.status == "ocr_match"
        result.total_cycle_ms = (time.monotonic() - total_start) * 1000
        (output_dir / (Path(result.image_path).stem + ".json")).write_text(
            json.dumps(asdict(result), indent=2), encoding="utf-8")
        return result
    except Exception as exc:
        result.total_cycle_ms = (time.monotonic() - total_start) * 1000
        result.status = "error"
        result.error = str(exc)
        (output_dir / f"sequence_{sequence:03d}_error.json").write_text(json.dumps(asdict(result), indent=2), encoding="utf-8")
        return result


if __name__ == "__main__":
    raise SystemExit("Import run_cycle and invoke it explicitly for a supervised hardware test.")
