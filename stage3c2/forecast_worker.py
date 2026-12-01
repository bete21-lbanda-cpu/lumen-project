"""Private, sequential stdio worker for the Stage 3C.1 forecast adapter."""
import json
import msvcrt
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "stage3c1"))
from historical_inference import HistoricalForecaster

MAX_REQUEST = 4096


def send(message):
    print(json.dumps(message, allow_nan=False, separators=(",", ":")), flush=True)


def predict(model, request):
    station = request["station"]
    horizon, variant = request["horizon"], request["variant"]
    allowed = {"next_hour": ("primary",), "next_day": ("primary", "peak_emphasis"),
               "next_week": ("primary", "peak_emphasis")}
    if horizon not in allowed or variant not in allowed[horizon]:
        raise ValueError("Unsupported horizon or variant.")
    if station is not None and station not in model.names:
        raise ValueError("Station is outside the frozen model inventory.")
    result = model.forecast(request["issue"])
    output = result["horizons"][horizon]
    curve = output["curves_mw"][variant]
    stations = []
    for index, coverage in enumerate(result["coverage"]):
        if station is None or coverage["station"] == station:
            stations.append({
                **coverage,
                "required_steps": 672,
                "predicted_mw": curve[:, index].astype(float).tolist() if coverage["eligible"] else [None] * len(curve),
            })
    return {
        "model": "weekly-damped ETS" if horizon == "next_hour" else "Extra Trees",
        "model_version": "final_refit_v1",
        "issue_timestamp": result["issue"].isoformat(),
        "source_time_convention": "Ausgrid publisher-local quarter-hour labels, offset unspecified",
        "horizon": horizon,
        "variant": variant,
        "unit": "MW",
        "target_timestamps": [t.isoformat() for t in output["timestamps"]],
        "stations": stations,
        "valid_station_count": sum(row["eligible"] for row in stations),
        "unavailable_station_count": sum(not row["eligible"] for row in stations),
        "inference_seconds": result["total_seconds"],
    }


def main():
    # Across backend instances, at most one process may load the frozen models.
    with (ROOT / "stage3b" / ".forecast-worker.lock").open("a+b") as lock:
        lock.seek(0)
        try:
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            send({"startup_error": "A forecast worker already holds the model lock."})
            return
        try:
            try:
                model = HistoricalForecaster()
            except Exception:
                send({"startup_error": "Frozen model or source validation failed."})
                return
            send({"ready": True, "stations": model.names})
            while line := sys.stdin.buffer.readline(MAX_REQUEST + 1):
                if len(line) > MAX_REQUEST:
                    return
                try:
                    send({"result": predict(model, json.loads(line))})
                except ValueError as exc:
                    send({"input_error": str(exc)})
                except Exception:
                    send({"inference_error": "Frozen inference failed."})
        finally:
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)


if __name__ == "__main__":
    main()
