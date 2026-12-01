"""Offline Stage 4A adapter for LUMEN's archived publisher-clock observations."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent
PACKAGE = ROOT.parent / "LUMEN_Forecasting_Integration"
SOURCE = ROOT.parent / "Load_Forecast_FYP_v2.0/backend/data/source/observations.npz"
sys.path.insert(0, str(PACKAGE))
from lumen_forecast.engine import ForecastEngine


class HistoricalForecast:
    def __init__(self):
        spec = json.loads((ROOT / "stage3b/heldout/specification.json").read_text(encoding="utf-8"))
        if hashlib.sha256(SOURCE.read_bytes()).hexdigest() != spec["fingerprint"]["observations_sha256"]:
            raise ValueError("Archived observation fingerprint mismatch")
        self.engine = ForecastEngine(root=PACKAGE)
        if tuple(spec["station_names"]) != self.engine.stations:
            raise ValueError("Fitted station roster differs from the verified LUMEN roster")
        endpoint = pd.Timestamp(self.engine.registry["fitted_through"])
        tail = pd.read_csv(PACKAGE / "demo/historical_inputs.csv", float_precision="round_trip")
        dates = pd.DatetimeIndex(pd.to_datetime(tail.pop("timestamp")))
        if tuple(tail.columns) != self.engine.stations:
            raise ValueError("Development tail station roster differs from fitted roster")
        keep = dates <= endpoint
        with np.load(SOURCE, allow_pickle=False) as archive:
            names = archive["station_names"].tolist()
            if len(names) != 31 or set(names) != set(self.engine.stations):
                raise ValueError("Archived station roster differs from fitted roster")
            columns = [names.index(name) for name in self.engine.stations]
            post_dates = pd.to_datetime(
                archive["timestamp_ticks"] * 900, unit="s", origin="1899-12-30"
            )
            post = archive["demand_mw"][:, columns]
        self.dates = dates[keep].append(pd.DatetimeIndex(post_dates))
        if not self.dates.equals(pd.date_range(self.dates[0], self.dates[-1], freq="15min")):
            raise ValueError("Archived history is missing or repeats a quarter-hour")
        self.values = np.vstack((tail.to_numpy()[keep], post))
        self.endpoint = endpoint

    def predict(self, issue, horizon):
        stamp = pd.Timestamp(issue)
        if pd.isna(stamp) or stamp.tzinfo is not None or stamp < self.endpoint or stamp not in self.dates:
            raise ValueError("Choose an exact archived publisher-local quarter-hour")
        stop = self.dates.get_loc(stamp) + 1
        return self.engine.forecast(
            self.dates[:stop], self.engine.stations, self.values[:stop], horizons=(horizon,)
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("issue")
    parser.add_argument("horizon", choices=("next_hour", "next_day", "next_week"))
    args = parser.parse_args()
    print(json.dumps(HistoricalForecast().predict(args.issue, args.horizon), allow_nan=False))
