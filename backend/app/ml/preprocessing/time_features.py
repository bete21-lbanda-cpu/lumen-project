import pandas as pd


class TimeFeatureProcessor:

    @staticmethod
    def create_features(
        df: pd.DataFrame
    ) -> pd.DataFrame:

        result = df.copy()

        result["hour"] = result["Time"].dt.hour

        result["day_of_week"] = (
            result["Time"].dt.dayofweek
        )

        result["month"] = (
            result["Time"].dt.month
        )

        result["is_weekend"] = (
            result["day_of_week"] >= 5
        ).astype(int)

        return result