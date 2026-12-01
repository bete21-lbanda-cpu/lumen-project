import numpy as np
import pandas as pd


class TimeSeriesSequenceBuilder:
    """
    Builds supervised sequences for multi-step time-series forecasting.

    Example:

        Input sequence:
            previous N hours

        Target:
            next H hours

    Both N and H are configurable because the exact
    architecture of the final trained model will be
    loaded later.
    """

    def __init__(
        self,
        feature_columns,
        target_column="hourly_demand_mw",
        input_sequence_length=24,
        forecast_horizon=168,
    ):
        self.feature_columns = feature_columns
        self.target_column = target_column
        self.input_sequence_length = input_sequence_length
        self.forecast_horizon = forecast_horizon

    # ---------------------------------------------------------
    # VALIDATE DATA
    # ---------------------------------------------------------

    def validate(self, df):

        required_columns = (
            self.feature_columns
            + [self.target_column]
        )

        missing_columns = [
            column
            for column in required_columns
            if column not in df.columns
        ]

        if missing_columns:
            raise ValueError(
                "Missing required columns: "
                + ", ".join(missing_columns)
            )

        if df.empty:
            raise ValueError(
                "Input dataframe is empty."
            )

    # ---------------------------------------------------------
    # REMOVE INCOMPLETE FEATURE ROWS
    # ---------------------------------------------------------

    def prepare(self, df):

        result = df.copy()

        result = result.sort_values(
            "hour_timestamp"
        ).reset_index(drop=True)

        required_columns = (
            self.feature_columns
            + [self.target_column]
        )

        before = len(result)

        result = result.dropna(
            subset=required_columns
        ).reset_index(drop=True)

        removed = before - len(result)

        return result, removed

    # ---------------------------------------------------------
    # BUILD SEQUENCES
    # ---------------------------------------------------------

    def build(self, df):

        self.validate(df)

        prepared, removed = self.prepare(df)

        X = []
        y = []

        timestamps = []

        input_length = (
            self.input_sequence_length
        )

        horizon = self.forecast_horizon

        feature_values = (
            prepared[
                self.feature_columns
            ].to_numpy(
                dtype=np.float32
            )
        )

        target_values = (
            prepared[
                self.target_column
            ].to_numpy(
                dtype=np.float32
            )
        )

        time_values = (
            prepared[
                "hour_timestamp"
            ].to_numpy()
        )

        max_start = (
            len(prepared)
            - input_length
            - horizon
            + 1
        )

        if max_start <= 0:

            raise ValueError(
                "Not enough data to create "
                "sequences with the requested "
                f"input length ({input_length}) "
                f"and forecast horizon ({horizon})."
            )

        for start in range(max_start):

            input_end = (
                start + input_length
            )

            target_end = (
                input_end + horizon
            )

            X.append(
                feature_values[
                    start:input_end
                ]
            )

            y.append(
                target_values[
                    input_end:target_end
                ]
            )

            timestamps.append(
                time_values[input_end]
            )

        X = np.asarray(X)

        y = np.asarray(y)

        timestamps = np.asarray(
            timestamps
        )

        report = {
            "rows_before_cleaning": len(df),
            "rows_removed": removed,
            "rows_after_cleaning": len(prepared),
            "samples": len(X),
            "input_sequence_length": input_length,
            "forecast_horizon": horizon,
            "number_of_features": len(
                self.feature_columns
            ),
            "X_shape": X.shape,
            "y_shape": y.shape,
        }

        return X, y, timestamps, report