"""Sequential, resumable Stage 2C.1 batch evaluator.

It calls the existing coordinator once per sequence and never starts itself
without explicit command-line arguments. Failed cycles remain in the CSV and
may be retried with --retry-errors.
"""
from __future__ import annotations

import argparse
import csv
import math
import os
import statistics
from dataclasses import asdict
from pathlib import Path

from coordinator import RecognitionEngine, run_cycle

CSV_FIELDS = [
    "sequence", "session_id", "command_id", "dataset_id", "historical_timestamp",
    "capture_timestamp", "boot_id", "render_counter", "image_path", "image_sha256",
    "expected_mw", "raw_ocr_text", "raw_ocr_output", "ocr_confidence", "parsed_mw",
    "absolute_error_mw", "state_verified", "status", "success", "error",
    "command_issue_ms", "acknowledgement_ms", "camera_capture_ms", "ocr_inference_ms", "total_cycle_ms", "model_initialization_ms",
]


def read_rows(path: Path):
    if not path.exists():
        return {}
    with path.open(newline="", encoding="utf-8") as stream:
        return {int(row["sequence"]): row for row in csv.DictReader(stream)}


def metrics(rows):
    attempted = len(rows)
    captured = [r for r in rows if r.get("image_path") and r.get("image_sha256")]
    accepted = [r for r in captured if r.get("parsed_mw") not in ("", None)]
    exact = [r for r in accepted if float(r["parsed_mw"]) == float(r["expected_mw"])]
    errors = [abs(float(r["parsed_mw"]) - float(r["expected_mw"])) for r in accepted]
    totals = [float(r["total_cycle_ms"]) for r in rows if r.get("total_cycle_ms") not in ("", None)]
    ocr_times = [float(r["ocr_inference_ms"]) for r in rows if r.get("ocr_inference_ms") not in ("", None)]
    processing = [float(r["ocr_inference_ms"]) for r in rows if r.get("ocr_inference_ms") not in ("", None)]
    totals_sorted = sorted(totals)
    p95 = totals_sorted[max(0, math.ceil(0.95 * len(totals_sorted)) - 1)] if totals_sorted else None
    return {
        "attempted": attempted,
        "capture_success": len(captured),
        "capture_success_pct": (100 * len(captured) / attempted) if attempted else 0,
        "accepted": len(accepted),
        "rejected": len(captured) - len(accepted),
        "rejected_pct_of_attempted": (100 * (captured.__len__() - len(accepted)) / attempted) if attempted else 0,
        "incorrect_acceptance": len(accepted) - len(exact),
        "exact_matches": len(exact),
        "exact_accuracy_of_attempted_pct": (100 * len(exact) / attempted) if attempted else 0,
        "exact_accuracy_of_accepted_pct": (100 * len(exact) / len(accepted)) if accepted else 0,
        "mae_accepted_mw": (sum(errors) / len(errors)) if errors else None,
        "rmse_accepted_mw": (math.sqrt(sum(e * e for e in errors) / len(errors))) if errors else None,
        "total_timing_samples": len(totals),
        "total_cycle_ms_mean": statistics.mean(totals) if totals else None,
        "total_cycle_ms_median": statistics.median(totals) if totals else None,
        "total_cycle_ms_min": min(totals) if totals else None,
        "total_cycle_ms_max": max(totals) if totals else None,
        "total_cycle_ms_p95": p95,
        "ocr_inference_timing_samples": len(ocr_times),
        "ocr_inference_ms_mean": statistics.mean(ocr_times) if ocr_times else None,
        "ocr_inference_ms_median": statistics.median(ocr_times) if ocr_times else None,
        "processing_ms_mean": statistics.mean(processing) if processing else None,
        "processing_ms_median": statistics.median(processing) if processing else None,
    }


def result_row(result):
    row = asdict(result)
    row["raw_ocr_output"] = "" if row["raw_ocr_output"] is None else str(row["raw_ocr_output"])
    return {field: "" if row.get(field) is None else row.get(field) for field in CSV_FIELDS}


def run_batch(base_url: str, key: str, camera_url: str, output_dir: Path,
              start: int, end: int, maximum: int | None, retry_errors: bool = False):
    output_dir.mkdir(parents=True, exist_ok=True)
    csv_path = output_dir / "stage2c1_results.csv"
    existing = read_rows(csv_path)
    try:
        recognition_engine = RecognitionEngine()
    except Exception as exc:
        raise RuntimeError(f"PaddleOCR model initialization failed: {exc}") from exc
    sequences = list(range(start, min(end + 1, start + maximum if maximum else end + 1)))
    for sequence in sequences:
        old = existing.get(sequence)
        if old and old.get("status") not in {"error", "capture_error"}:
            continue
        if old and not retry_errors:
            continue
        result = run_cycle(base_url, key, camera_url, sequence, output_dir / "evidence",
                           recognition_engine=recognition_engine)
        existing[sequence] = result_row(result)
        with csv_path.open("w", newline="", encoding="utf-8") as stream:
            writer = csv.DictWriter(stream, fieldnames=CSV_FIELDS)
            writer.writeheader()
            writer.writerows(existing[k] for k in sorted(existing))
    rows = [existing[k] for k in sorted(existing) if start <= k <= end]
    summary = metrics(rows)
    (output_dir / "stage2c1_metrics.json").write_text(__import__("json").dumps(summary, indent=2), encoding="utf-8")
    return summary


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default=os.getenv("LUMEN_BASE_URL"), required=not os.getenv("LUMEN_BASE_URL"))
    parser.add_argument("--device-key", default=os.getenv("LUMEN_DEVICE_KEY"), required=not os.getenv("LUMEN_DEVICE_KEY"))
    parser.add_argument("--camera-url", default=os.getenv("CAMERA_CAPTURE_URL"), required=not os.getenv("CAMERA_CAPTURE_URL"))
    parser.add_argument("--output", type=Path, default=Path("evidence_batch"))
    parser.add_argument("--start", type=int, default=0)
    parser.add_argument("--end", type=int, default=95)
    parser.add_argument("--max", type=int, default=None)
    parser.add_argument("--retry-errors", action="store_true")
    args = parser.parse_args()
    if not 0 <= args.start <= args.end < 96:
        parser.error("sequence range must be within 0..95")
    print(run_batch(args.base_url, args.device_key, args.camera_url, args.output,
                    args.start, args.end, args.max, args.retry_errors))


if __name__ == "__main__":
    main()
