from pathlib import Path

import numpy as np
import pandas as pd


class HourlyDemandPipeline:
    """
    Prepares raw 15-minute substation data for hourly forecasting.

    Pipeline:
        15-minute raw data
            ↓
        timestamp validation
            ↓
        missing-value handling
            ↓
        system-demand validation
            ↓
        hourly aggregation
            ↓
        hourly time features

    The forecasting-model-specific features are deliberately kept
    separate because the final 168-hour LSTM feature definition
    will be loaded from its training configuration later.
    """

    TIMESTAMP_COLUMN = "Time"
    TOTAL_COLUMN = "Total_MW"

    EXPECTED_INTERVAL_MINUTES = 15
    READINGS_PER_HOUR = 4

    def __init__(self, imputation_method="ffill"):
        """
        imputation_method:
            'ffill'       - causal/real-time friendly
            'interpolate' - useful for offline historical preparation
        """
        self.imputation_method = imputation_method

    # ---------------------------------------------------------
    # 1. LOAD DATA
    # ---------------------------------------------------------

    def load(self, filepath):
        filepath = Path(filepath)

        if not filepath.exists():
            raise FileNotFoundError(
                f"Dataset not found: {filepath}"
            )

        if filepath.suffix.lower() in [".xlsx", ".xls"]:
            df = pd.read_excel(filepath)

        elif filepath.suffix.lower() == ".csv":
            df = pd.read_csv(filepath)

        else:
            raise ValueError(
                "Unsupported file format. "
                "Use CSV or Excel."
            )

        if self.TIMESTAMP_COLUMN not in df.columns:
            raise ValueError(
                f"Missing required column: {self.TIMESTAMP_COLUMN}"
            )

        df[self.TIMESTAMP_COLUMN] = pd.to_datetime(
            df[self.TIMESTAMP_COLUMN],
            errors="coerce"
        )

        return df

    # ---------------------------------------------------------
    # 2. VALIDATE TIMESTAMPS
    # ---------------------------------------------------------

    def validate_timestamps(self, df):
        result = df.copy()

        invalid_timestamps = (
            result[self.TIMESTAMP_COLUMN]
            .isna()
            .sum()
        )

        if invalid_timestamps > 0:
            raise ValueError(
                f"Found {invalid_timestamps} invalid timestamps."
            )

        result = (
            result
            .sort_values(self.TIMESTAMP_COLUMN)
            .reset_index(drop=True)
        )

        duplicate_count = (
            result[self.TIMESTAMP_COLUMN]
            .duplicated()
            .sum()
        )

        if duplicate_count > 0:
            result = (
                result
                .drop_duplicates(
                    subset=[self.TIMESTAMP_COLUMN],
                    keep="last"
                )
                .reset_index(drop=True)
            )

        expected_delta = pd.Timedelta(
            minutes=self.EXPECTED_INTERVAL_MINUTES
        )

        timestamp_deltas = (
            result[self.TIMESTAMP_COLUMN]
            .diff()
            .dropna()
        )

        irregular_intervals = (
            timestamp_deltas != expected_delta
        ).sum()

        return result, {
            "invalid_timestamps": int(
                invalid_timestamps
            ),
            "duplicate_timestamps": int(
                duplicate_count
            ),
            "irregular_intervals": int(
                irregular_intervals
            )
        }

    # ---------------------------------------------------------
    # 3. IDENTIFY SUBSTATION COLUMNS
    # ---------------------------------------------------------

    def get_substation_columns(self, df):

        excluded = {
            self.TIMESTAMP_COLUMN,
            self.TOTAL_COLUMN
        }

        return [
            column
            for column in df.columns
            if column not in excluded
        ]

    # ---------------------------------------------------------
    # 4. IMPUTE MISSING SUBSTATION READINGS
    # ---------------------------------------------------------

    def impute_substation_values(self, df):

        result = df.copy()

        substation_columns = (
            self.get_substation_columns(result)
        )

        before_missing = (
            result[substation_columns]
            .isna()
            .sum()
            .sum()
        )

        if self.imputation_method == "interpolate":

            result[substation_columns] = (
                result[substation_columns]
                .interpolate(
                    method="linear",
                    limit_direction="both"
                )
            )

        elif self.imputation_method == "ffill":

            # Forward-fill is preferable for the
            # real-time replay because it does not
            # depend on future observations.
            result[substation_columns] = (
                result[substation_columns]
                .ffill()
                .bfill()
            )

        else:
            raise ValueError(
                "Unknown imputation method. "
                "Use 'ffill' or 'interpolate'."
            )

        after_missing = (
            result[substation_columns]
            .isna()
            .sum()
            .sum()
        )

        return result, {
            "missing_before": int(before_missing),
            "missing_after": int(after_missing),
            "imputed_values": int(
                before_missing - after_missing
            )
        }

    # ---------------------------------------------------------
    # 5. VALIDATE / BUILD TOTAL DEMAND
    # ---------------------------------------------------------

    def prepare_total_demand(self, df):

        result = df.copy()

        substation_columns = (
            self.get_substation_columns(result)
        )

        # Calculate the sum of the 31 substations
        # where data is available.
        calculated_total = (
            result[substation_columns]
            .sum(axis=1, min_count=1)
        )

        # Total_MW is retained as the authoritative
        # system-level value when it already exists.
        #
        # If Total_MW is missing, use the calculated
        # substation total.
        if self.TOTAL_COLUMN not in result.columns:

            result[self.TOTAL_COLUMN] = (
                calculated_total
            )

        else:

            result[self.TOTAL_COLUMN] = (
                pd.to_numeric(
                    result[self.TOTAL_COLUMN],
                    errors="coerce"
                )
            )

            result[self.TOTAL_COLUMN] = (
                result[self.TOTAL_COLUMN]
                .fillna(calculated_total)
            )

        return result

    # ---------------------------------------------------------
    # 6. AGGREGATE 15-MINUTE → HOURLY
    # ---------------------------------------------------------

    def aggregate_hourly(self, df):

        result = df.copy()

        result["hour_timestamp"] = (
            result[self.TIMESTAMP_COLUMN]
            .dt.floor("h")
        )

        hourly = (
            result
            .groupby("hour_timestamp")
            .agg(
                hourly_demand_mw=(
                    self.TOTAL_COLUMN,
                    "mean"
                ),
                valid_15min_readings=(
                    self.TOTAL_COLUMN,
                    "count"
                )
            )
            .reset_index()
        )

        hourly["complete_hour"] = (
            hourly["valid_15min_readings"]
            == self.READINGS_PER_HOUR
        )

        return hourly

    # ---------------------------------------------------------
    # 7. CREATE TIME FEATURES
    # ---------------------------------------------------------

    def create_time_features(self, hourly):

        result = hourly.copy()

        result["hour"] = (
            result["hour_timestamp"]
            .dt.hour
        )

        result["day_of_week"] = (
            result["hour_timestamp"]
            .dt.dayofweek
        )

        result["month"] = (
            result["hour_timestamp"]
            .dt.month
        )

        result["is_weekend"] = (
            result["day_of_week"] >= 5
        ).astype(int)

        return result

    # ---------------------------------------------------------
    # 8. COMPLETE PIPELINE
    # ---------------------------------------------------------

    def run(self, filepath):

        # Load
        df = self.load(filepath)

        # Timestamp validation
        df, timestamp_report = (
            self.validate_timestamps(df)
        )

        # Imputation
        df, imputation_report = (
            self.impute_substation_values(df)
        )

        # Total demand
        df = self.prepare_total_demand(df)

        # Hourly aggregation
        hourly = self.aggregate_hourly(df)

        # Time features
        hourly = self.create_time_features(
            hourly
        )

        # Final ordering
        hourly = (
            hourly
            .sort_values("hour_timestamp")
            .reset_index(drop=True)
        )

        report = {
            "raw_rows": len(df),
            "raw_start": df[
                self.TIMESTAMP_COLUMN
            ].min(),

            "raw_end": df[
                self.TIMESTAMP_COLUMN
            ].max(),

            "substations": len(
                self.get_substation_columns(df)
            ),

            **timestamp_report,
            **imputation_report,

            "hourly_rows": len(hourly),

            "complete_hours": int(
                hourly["complete_hour"].sum()
            ),

            "incomplete_hours": int(
                (~hourly["complete_hour"]).sum()
            )
        }

        return df, hourly, report