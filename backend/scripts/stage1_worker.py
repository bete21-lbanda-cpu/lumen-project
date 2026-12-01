"""Run replay clock, OCR, or unverified camera capture as separate processes."""
import argparse
from datetime import datetime, timezone
from pathlib import Path
import sys
import time
from urllib.error import URLError
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.database.session import SessionLocal
from app.models.replay_acquisition import ReplaySession
from app.services.acquisition_foundation import QueueFull, record_capture, run_ocr_worker
from app.services.replay_foundation import load_source, run_clock, set_camera_status


def camera_loop(session_id: str, camera_url: str, timeout: float = 3.0):
    """Capture bytes immediately. Physical source mapping remains unverified until synced."""
    last_sequence = None
    while True:
        with SessionLocal() as db:
            row = db.get(ReplaySession, session_id)
            if row is None or row.status in {"stopped", "completed"}:
                return
            if row.status != "running" or row.next_sequence == 0:
                time.sleep(0.2)
                continue
            sequence = row.next_sequence - 1
        if sequence == last_sequence:
            time.sleep(0.2)
            continue
        last_sequence = sequence
        started = datetime.now(timezone.utc)
        try:
            with urlopen(camera_url, timeout=timeout) as response:
                from app.services.acquisition_foundation import MAX_IMAGE_BYTES
                image = response.read(MAX_IMAGE_BYTES + 1)
            finished = datetime.now(timezone.utc)
            with SessionLocal() as db:
                current = db.get(ReplaySession, session_id)
                ambiguous = current.next_sequence - 1 != sequence
                attempt = record_capture(db, session_id, sequence, image, finished,
                                         timing_verified=False, transition_ambiguous=ambiguous)
                set_camera_status(db, session_id, "unverified_sync")
                print(f"saved image attempt={attempt.id} sequence={sequence} status={attempt.validation_status}")
        except (URLError, TimeoutError, ValueError, QueueFull) as exc:
            with SessionLocal() as db:
                set_camera_status(db, session_id, "backpressure" if isinstance(exc, QueueFull) else "unavailable")
            print(f"camera unavailable or capture not accepted for sequence={sequence}: {type(exc).__name__}", file=sys.stderr)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="worker", required=True)
    clock = sub.add_parser("clock")
    clock.add_argument("--session", required=True)
    sub.add_parser("ocr")
    camera = sub.add_parser("camera")
    camera.add_argument("--session", required=True)
    camera.add_argument("--url", required=True, help="ESP32-CAM JPEG /capture URL")
    args = parser.parse_args()
    if args.worker == "clock":
        run_clock(SessionLocal, args.session, load_source())
    elif args.worker == "ocr":
        run_ocr_worker(SessionLocal)
    else:
        camera_loop(args.session, args.url)


if __name__ == "__main__":
    main()
