"""Serve the verified Stage 4A adapter over LUMEN's private worker protocol."""
import json
from pathlib import Path
import sys
from time import perf_counter

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from stage4a_historical import HistoricalForecast
import numpy as np
import pandas as pd

LABELS = {"sarimax": "SARIMAX", "ets": "ETS", "xgboost": "XGBoost",
          "random_forest": "Random Forest", "extra_trees": "Extra Trees"}
POLICY = {"next_hour": ("sarimax", "ets"), "next_day": ("xgboost", "random_forest"),
          "next_week": ("xgboost", "extra_trees")}


def predict(adapter, request):
    issue, horizon, station = (request[k] for k in ("issue", "horizon", "station"))
    if station is not None and station not in adapter.engine.stations:
        raise ValueError("Station is outside the frozen model inventory.")
    start = perf_counter()
    output = adapter.predict(issue, horizon)["forecasts"][horizon]
    primary, fallback = POLICY[horizon]
    selection = output["selection"]
    if (output["primary_model"], output["alternative_model"]) != (primary, fallback) or (
        {"primary": primary, "alternative": fallback, "unavailable": None}[selection] != output["model"]
    ):
        raise RuntimeError("Stage 4A returned inconsistent model selection metadata")
    index = adapter.dates.get_loc(pd.Timestamp(issue))
    rows = []
    for col, entry in enumerate(output["station_input_availability"]):
        name = entry["station"]
        if station is not None and station != name:
            continue
        values = [point[col] for point in output["station_forecast_mw"]]
        observed = bool(np.isfinite(adapter.values[index, col]))
        eligible = observed and all(v is not None for v in values)
        rows.append(dict(station=name, eligible=eligible,
                         observed_issue=observed,
                         usable_steps=entry["accepted_observations"], required_steps=168,
                         predicted_mw=values if eligible else [None] * len(values)))
    count = sum(row["eligible"] for row in rows)
    return dict(model=LABELS.get(output["model"]), requested_model=LABELS[output["primary_model"]],
                selection=output["selection"], model_version="stage4a", issue_timestamp=output["issue_timestamp"],
                source_time_convention="Ausgrid publisher-local quarter-hour labels, offset unspecified",
                horizon=horizon, variant="primary", unit="MW", target_timestamps=output["target_timestamps"],
                stations=rows, valid_station_count=count, unavailable_station_count=len(rows)-count,
                inference_seconds=perf_counter()-start)


def send(message):
    print(json.dumps(message, allow_nan=False, separators=(",", ":")), flush=True)


if __name__ == "__main__":
    try:
        adapter = HistoricalForecast()
    except Exception:
        send({"startup_error": "Stage 4A model or historical source validation failed."})
        sys.exit(1)
    send({"ready": True, "stations": adapter.engine.stations})
    while line := sys.stdin.buffer.readline(4097):
        if len(line) > 4096:
            break
        try:
            send({"result": predict(adapter, json.loads(line))})
        except ValueError as exc:
            send({"input_error": str(exc)})
        except Exception:
            send({"inference_error": "Stage 4A inference failed."})
