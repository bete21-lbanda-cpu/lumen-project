"""Compare selected issue-time forecasts with frozen archives, without scoring."""
from io import BytesIO
import json
from pathlib import Path
import time
import zipfile

import numpy as np
import pandas as pd

from historical_inference import HistoricalForecaster, ENDPOINT, HORIZONS, RUN, STEP

ISSUES = [str(ENDPOINT), "2024-05-01 05:00:00", "2024-07-24 17:00:00",
          "2024-08-18 22:00:00", "2024-11-20 12:00:00"]
COUNTS = [31, 31, 0, 31, 29]
INVALID = ["2024-04-30 23:30:00", "2024-05-01 05:01:00", "2024-05-01T05:00:00+10:00",
           "2025-05-01 00:00:00", "NaT", "invalid"]
RTOL, ATOL = 2e-6, 2e-5


def main():
    start = time.perf_counter()
    forecaster = HistoricalForecaster()
    startup = time.perf_counter() - start
    results = []
    for issue, count in zip(ISSUES, COUNTS, strict=True):
        result = forecaster.forecast(issue)
        eligible = [row["eligible"] for row in result["coverage"]]
        assert sum(eligible) == count
        result["eligible"] = eligible
        results.append(result)
        print(issue, "eligible", count, "preparation", round(result["preparation_seconds"], 3),
              "horizons", {k: round(v["seconds"], 3) for k, v in result["horizons"].items()},
              "total", round(result["total_seconds"], 3), flush=True)

    for invalid in INVALID:
        try:
            forecaster.forecast(invalid)
        except ValueError as error:
            print("Rejected", invalid, str(error))
        else:
            raise AssertionError(f"Invalid issue accepted: {invalid}")

    archive = Path.home() / "Downloads/dashboard_integration_pack.zip"
    comparisons = []
    with zipfile.ZipFile(archive) as outer:
        for horizon, steps in HORIZONS.items():
            entry = f"dashboard_integration_pack/heldout_evaluation/curves_h{steps}.npz"
            endpoint = RUN / "demonstrations/endpoint_forecast" / f"curves_h{steps}.npz"
            with np.load(BytesIO(outer.read(entry)), allow_pickle=False) as saved, np.load(endpoint, allow_pickle=False) as baseline:
                assert saved["station_names"].tolist() == baseline["station_names"].tolist() == forecaster.names
                origins = saved["forecast_origins"].tolist()
                for result in results:
                    issue = result["issue"]
                    index = origins.index(str(issue))
                    dates = pd.date_range(issue + STEP, periods=steps, freq=STEP)
                    outgoing = result["horizons"][horizon]
                    assert outgoing["timestamps"].equals(dates)
                    np.testing.assert_array_equal(result["eligible"], saved["history_eligible"][index])
                    if issue == ENDPOINT:
                        np.testing.assert_array_equal([str(t) for t in dates], baseline["forecast_timestamps"])
                    for role, curve in outgoing["curves_mw"].items():
                        reference = baseline[role] if issue == ENDPOINT else saved[role][index]
                        assert curve.shape == reference.shape == (steps, 31)
                        np.testing.assert_array_equal(np.isnan(curve), np.isnan(reference))
                        finite = np.isfinite(reference)
                        count = int(finite.sum())
                        max_difference = float(np.max(np.abs(curve[finite].astype(float) - reference[finite]))) if count else None
                        mismatches = int(np.count_nonzero(~np.isclose(curve[finite], reference[finite], atol=ATOL, rtol=RTOL)))
                        comparison = {"issue": str(issue), "horizon": horizon, "role": role, "values": count,
                                      "max_difference_mw": max_difference, "mismatches": mismatches}
                        print(comparison, flush=True)
                        comparisons.append(comparison)
                        assert mismatches == 0
    summaries = [{k: v for k, v in result.items() if k not in ("issue", "horizons")} |
                 {"issue": str(result["issue"]), "seconds_by_horizon": {k: v["seconds"] for k, v in result["horizons"].items()}}
                 for result in results]
    evidence = {"startup_seconds": startup, "atol_mw": ATOL, "rtol": RTOL,
                "issues": summaries, "comparisons": comparisons, "invalid_issues_rejected": INVALID}
    print("Setup seconds:", round(startup, 3))
    print(json.dumps(evidence), file=__import__("sys").stderr)


if __name__ == "__main__":
    main()
