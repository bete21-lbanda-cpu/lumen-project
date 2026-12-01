import pandas as pd


class LagFeatureProcessor:

    LAG_PERIODS = {
        "lag_1": 1,
        "lag_2": 2,
        "lag_4": 4,
        "lag_96": 96,
        "lag_672": 672,
    }

    @staticmethod
    def create_features(
        df: pd.DataFrame
    ) -> pd.DataFrame:
        """
        Create the lag features used by the trained model.

        The dataframe must contain:
            Time
            Total_MW

        Lag periods are based on 15-minute intervals:
            lag_1   = 15 minutes
            lag_2   = 30 minutes
            lag_4   = 1 hour
            lag_96  = 1 day
            lag_672 = 1 week
        """

        result = df.copy()

        result = result.sort_values(
            "Time"
        ).reset_index(drop=True)

        for feature_name, periods in (
            LagFeatureProcessor.LAG_PERIODS.items()
        ):

            result[feature_name] = (
                result["Total_MW"].shift(periods)
            )

        return result