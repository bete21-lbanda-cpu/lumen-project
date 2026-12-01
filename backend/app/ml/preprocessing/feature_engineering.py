import numpy as np
import pandas as pd


class HourlyFeatureEngineer:
    """
    Creates forecasting features from cleaned hourly demand data.

    The model-specific feature selection is deliberately kept separate.
    This allows us to modify the final feature list once the 168-hour
    LSTM training files are available.
    """

    TIMESTAMP_COLUMN = "hour_timestamp"
    TARGET_COLUMN = "hourly_demand_mw"

    def __init__(
        self,
        include_lags=True,
        include_rolling=True,
        include_cyclical=True,
    ):
        self.include_lags = include_lags
        self.include_rolling = include_rolling
        self.include_cyclical = include_cyclical

    # ---------------------------------------------------------
    # TIME FEATURES
    # ---------------------------------------------------------

    def create_time_features(self, df):

        result = df.copy()

        timestamp = pd.to_datetime(
            result[self.TIMESTAMP_COLUMN]
        )

        result["hour"] = timestamp.dt.hour
        result["day_of_week"] = timestamp.dt.dayofweek
        result["day_of_month"] = timestamp.dt.day
        result["day_of_year"] = timestamp.dt.dayofyear
        result["week_of_year"] = (
            timestamp.dt.isocalendar().week.astype(int)
        )
        result["month"] = timestamp.dt.month

        result["is_weekend"] = (
            result["day_of_week"] >= 5
        ).astype(int)

        return result

    # ---------------------------------------------------------
    # CYCLICAL TIME FEATURES
    # ---------------------------------------------------------

    def create_cyclical_features(self, df):

        result = df.copy()

        # 24-hour daily cycle
        result["hour_sin"] = np.sin(
            2 * np.pi * result["hour"] / 24
        )

        result["hour_cos"] = np.cos(
            2 * np.pi * result["hour"] / 24
        )

        # Weekly cycle
        result["dow_sin"] = np.sin(
            2 * np.pi * result["day_of_week"] / 7
        )

        result["dow_cos"] = np.cos(
            2 * np.pi * result["day_of_week"] / 7
        )

        # Annual/monthly cycle
        result["month_sin"] = np.sin(
            2 * np.pi * result["month"] / 12
        )

        result["month_cos"] = np.cos(
            2 * np.pi * result["month"] / 12
        )

        return result

    # ---------------------------------------------------------
    # HOURLY LAGS
    # ---------------------------------------------------------

    def create_lag_features(self, df):

        result = df.copy()

        # IMPORTANT:
        # These are hourly lags.
        #
        # lag_1   = previous hour
        # lag_24  = same hour previous day
        # lag_168 = same hour previous week

        lag_periods = [
            1,
            2,
            3,
            6,
            12,
            24,
            48,
            72,
            168,
        ]

        for lag in lag_periods:
            result[f"lag_{lag}"] = (
                result[self.TARGET_COLUMN]
                .shift(lag)
            )

        return result

    # ---------------------------------------------------------
    # ROLLING FEATURES
    # ---------------------------------------------------------

    def create_rolling_features(self, df):

        result = df.copy()

        # Shift first so that the current demand is NOT
        # used to calculate its own historical statistics.
        previous_demand = (
            result[self.TARGET_COLUMN]
            .shift(1)
        )

        result["rolling_mean_24"] = (
            previous_demand
            .rolling(window=24)
            .mean()
        )

        result["rolling_std_24"] = (
            previous_demand
            .rolling(window=24)
            .std()
        )

        result["rolling_mean_168"] = (
            previous_demand
            .rolling(window=168)
            .mean()
        )

        result["rolling_std_168"] = (
            previous_demand
            .rolling(window=168)
            .std()
        )

        return result

    # ---------------------------------------------------------
    # COMPLETE FEATURE ENGINEERING
    # ---------------------------------------------------------

    def transform(self, df):

        result = df.copy()

        result = self.create_time_features(
            result
        )

        if self.include_cyclical:
            result = self.create_cyclical_features(
                result
            )

        if self.include_lags:
            result = self.create_lag_features(
                result
            )

        if self.include_rolling:
            result = self.create_rolling_features(
                result
            )

        return result