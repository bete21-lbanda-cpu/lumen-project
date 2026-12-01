"""Strict bottom-up aggregation for the fixed Ausgrid model inventory."""
from datetime import timedelta
from math import fsum, isfinite

STEPS = {"next_hour": 4, "next_day": 96, "next_week": 672}
SCOPE = "Ausgrid selected-station aggregate"


def aggregate_forecast(result, stations, issue, horizon, variant):
    steps = STEPS[horizon]
    targets = [(issue + timedelta(minutes=15 * lead)).isoformat() for lead in range(1, steps + 1)]
    stage4 = result.get("model_version") == "stage4a"
    model = "weekly-damped ETS" if horizon == "next_hour" else "Extra Trees"
    if stage4:
        model = result.get("model")
    expected_metadata = {
        "issue_timestamp": issue.isoformat(), "horizon": horizon, "variant": variant,
        "unit": "MW", "model": model, "model_version": "stage4a" if stage4 else "final_refit_v1", "target_timestamps": targets,
        "source_time_convention": "Ausgrid publisher-local quarter-hour labels, offset unspecified",
    }
    if any(result.get(key) != value for key, value in expected_metadata.items()):
        raise ValueError("Forecast metadata or target grid does not match the request.")

    rows = result.get("stations")
    if not isinstance(rows, list) or len(rows) != len(stations):
        raise ValueError("Forecast does not include exactly the frozen station inventory.")
    indexed = {}
    for row in rows:
        name = row["station"]
        if name not in stations or name in indexed:
            raise ValueError("Unexpected or duplicate station identity.")
        indexed[name] = row

    available, unavailable, coverage = [], [], []
    for name in stations:
        row = indexed[name]
        eligible, observed, usable, required = (row[k] for k in ("eligible", "observed_issue", "usable_steps", "required_steps"))
        if (type(eligible) is not bool or type(observed) is not bool or type(usable) is not int
                or required != (168 if stage4 else 672) or not 0 <= usable <= 672
                or (eligible and (not observed or usable < required) if stage4 else eligible != (observed and usable == required))):
            raise ValueError("Invalid or inconsistent station eligibility.")
        values = row["predicted_mw"]
        if not isinstance(values, list) or len(values) != steps:
            raise ValueError("Unexpected station forecast length.")
        if eligible:
            if any(type(value) not in (int, float) or not isfinite(value) for value in values):
                raise ValueError("Eligible station has a missing or non-finite prediction.")
            available.append(values)
            status = "available"
        else:
            if any(value is not None for value in values):
                raise ValueError("Ineligible station unexpectedly has predictions.")
            unavailable.append(name)
            status = "insufficient_usable_history" if observed else "missing_issue_observation"
        coverage.append({"station_name": name, "eligible": eligible, "observed_issue": observed,
                         "usable_steps": usable, "required_steps": required, "status": status})

    count = len(available)
    if (result.get("valid_station_count"), result.get("unavailable_station_count")) != (count, len(unavailable)):
        raise ValueError("Worker coverage counts disagree with station eligibility.")
    complete = count == len(stations)
    curve = [fsum(values) for values in zip(*available, strict=True)] if complete else [None] * steps
    peak = None
    if complete:
        index = max(range(steps), key=curve.__getitem__)
        peak = {"target_timestamp": targets[index], "demand_mw": curve[index]}
    return {
        **expected_metadata,
        **{k: result[k] for k in ("requested_model", "selection") if k in result},
        "scope": SCOPE,
        "status": "complete" if complete else "partial" if count else "unavailable",
        "expected_station_count": len(stations),
        "valid_station_count": count,
        "unavailable_station_count": len(unavailable),
        "unavailable_stations": unavailable,
        "station_coverage": coverage,
        "predicted_mw": curve,
        "peak": peak,
        "inference_seconds": result["inference_seconds"],
    }
