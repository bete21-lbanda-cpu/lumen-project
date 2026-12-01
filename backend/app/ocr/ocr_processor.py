"""
OCR Processor — ESCOM Meter Reader
===================================
Loads the trained YOLOv8 model and reads MW values
from images captured by the ESP32-CAM.
"""

import cv2
import numpy as np
from pathlib import Path
from ultralytics import YOLO
import logging

import pytesseract
pytesseract.pytesseract.tesseract_cmd = r'C:\Program Files\Tesseract-OCR\tesseract.exe'

logger = logging.getLogger(__name__)

# ── Path to your trained model weights ──────────────────────────
# Download best_meter_model.pt from Google Drive and place it here
MODEL_PATH = Path(__file__).parent / "best_meter_model.pt"

# ── Singleton model instance (loaded once at startup) ────────────
_model = None

def get_model():
    global _model
    if _model is None:
        if not MODEL_PATH.exists():
            raise FileNotFoundError(
                f"YOLOv8 model not found at {MODEL_PATH}. "
                "Download best_meter_model.pt from Google Drive "
                "and place it in app/ocr/"
            )
        logger.info(f"Loading YOLO model from {MODEL_PATH}")
        _model = YOLO(str(MODEL_PATH))
        logger.info("Model loaded successfully.")
    return _model


def read_meter_from_bytes(image_bytes: bytes) -> dict:
    """
    Takes raw image bytes (from ESP32-CAM or uploaded file),
    runs YOLO inference, and returns the MW reading.

    Returns:
        {
            "success": True,
            "mw_reading": 61.97,
            "confidence": 0.995,
            "message": "OK"
        }
        or
        {
            "success": False,
            "mw_reading": None,
            "confidence": None,
            "message": "No meter detected"
        }
    """
    try:
        # Decode image bytes to OpenCV format
        arr = np.frombuffer(image_bytes, np.uint8)
        img = cv2.imdecode(arr, cv2.IMREAD_COLOR)

        if img is None:
            return {
                "success": False,
                "mw_reading": None,
                "confidence": None,
                "message": "Could not decode image"
            }

        # Run YOLO inference
        model   = get_model()
        results = model(img, verbose=False)
        boxes   = results[0].boxes

        if len(boxes) == 0:
            return {
                "success": False,
                "mw_reading": None,
                "confidence": None,
                "message": "No meter display detected in image"
            }

        # Get the highest confidence detection
        best_idx  = boxes.conf.argmax().item()
        conf      = boxes.conf[best_idx].item()
        xyxy      = boxes.xyxy[best_idx].tolist()

        # Crop the detected LCD region
        x1, y1, x2, y2 = [int(v) for v in xyxy]
        lcd_crop = img[y1:y2, x1:x2]

        # Read the MW value using OCR on the cropped region
        mw_value = _ocr_crop(lcd_crop)

        if mw_value is None:
            return {
                "success": False,
                "mw_reading": None,
                "confidence": conf,
                "message": "Display detected but could not read value"
            }

        return {
            "success": True,
            "mw_reading": round(mw_value, 2),
            "confidence": round(conf, 4),
            "message": "OK"
        }

    except Exception as e:
        logger.error(f"OCR processing error: {e}")
        return {
            "success": False,
            "mw_reading": None,
            "confidence": None,
            "message": str(e)
        }


def _ocr_crop(lcd_crop) -> float | None:
    """
    Runs Tesseract OCR on the cropped LCD region to extract
    the numeric MW value.
    """
    import pytesseract
    import re

    gray      = cv2.cvtColor(lcd_crop, cv2.COLOR_BGR2GRAY)
    stretched = cv2.normalize(gray, None, 0, 255, cv2.NORM_MINMAX)
    binary    = cv2.adaptiveThreshold(
        stretched, 255,
        cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
        cv2.THRESH_BINARY_INV,
        blockSize=31, C=5
    )
    kernel  = np.ones((2, 2), np.uint8)
    cleaned = cv2.morphologyEx(binary, cv2.MORPH_OPEN, kernel)
    scaled  = cv2.resize(
        cleaned,
        (cleaned.shape[1] * 4, cleaned.shape[0] * 4),
        interpolation=cv2.INTER_CUBIC
    )

    config = "--psm 6 -c tessedit_char_whitelist=0123456789. MW"
    raw    = pytesseract.image_to_string(scaled, config=config).strip()
    match  = re.search(r'(\d+\.\d+|\d+)', raw)

    return float(match.group(1)) if match else None