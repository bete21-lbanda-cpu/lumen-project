"""Thin structured adapter for Project A's saved no-leading-zero OCR reader."""
from contextlib import redirect_stdout
from dataclasses import dataclass
from io import StringIO
from pathlib import Path
import importlib.util
import os
import re
import sys

from PIL import Image, ImageStat

PROJECT_A = Path(os.getenv("PROJECT_A_ROOT", r"C:\Users\bete2\Desktop\final year project"))
EXPERIMENT = PROJECT_A / "ocr_experiment"
MODEL = EXPERIMENT / "without_zeros" / "model.npz"
READER = EXPERIMENT / "ocr_template_system.py"


@dataclass(frozen=True)
class OCRResult:
    success: bool
    raw_text: str | None
    demand_mw: float | None
    reader_name: str = "project_a_no_leading_zero_template"
    reader_version: str = "saved_without_zeros_model"
    rejection_reason: str | None = None


def read_jpeg(path: Path) -> OCRResult:
    if not MODEL.is_file() or not READER.is_file():
        return OCRResult(False, None, None, rejection_reason="saved_reader_unavailable")
    try:
        with Image.open(path) as image:
            image.verify()
        with Image.open(path) as image:
            if image.format != "JPEG" or image.size != (800, 600):
                return OCRResult(False, None, None, rejection_reason="incompatible_jpeg")
            # A blank/out-of-frame patch must not be promoted into a station reading.
            crop = image.convert("L").crop((276, 407, 411, 457))
            if ImageStat.Stat(crop).stddev[0] < 8:
                return OCRResult(False, None, None, rejection_reason="display_not_visible")
        sys.path.insert(0, str(EXPERIMENT))
        try:
            spec = importlib.util.spec_from_file_location("project_a_ocr_template_system", READER)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            output = StringIO()
            with redirect_stdout(output):
                module.predict("without_zeros", MODEL, path)
        finally:
            sys.path.remove(str(EXPERIMENT))
        match = re.search(r"Displayed reading:\s*(\d{2}\.\d{2})\s*MW", output.getvalue())
        if not match:
            return OCRResult(False, None, None, rejection_reason="unreadable_display")
        raw = match.group(1)
        return OCRResult(True, raw, float(raw))
    except Exception:
        return OCRResult(False, None, None, rejection_reason="ocr_processing_error")
