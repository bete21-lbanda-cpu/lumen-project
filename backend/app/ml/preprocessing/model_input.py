import pandas as pd


class ModelInputProcessor:

    FEATURE_COLUMNS = [
        "Total_MW",
        "hour",
        "day_of_week",
        "month",
        "is_weekend",
        "lag_1",
        "lag_2",
        "lag_4",
        "lag_96",
        "lag_672",
    ]

    @staticmethod
    def prepare(
        df: pd.DataFrame
    ) -> pd.DataFrame:
        """
        Prepare the feature dataframe for model inference.

        The output contains only the features used by the
        trained forecasting model.
        """

        missing_columns = [
            column
            for column in ModelInputProcessor.FEATURE_COLUMNS
            if column not in df.columns
        ]

        if missing_columns:
            raise ValueError(
                "Missing model features: "
                + ", ".join(missing_columns)
            )

        model_input = df[
            ModelInputProcessor.FEATURE_COLUMNS
        ].copy()

        # Ensure numerical values are numeric
        for column in ModelInputProcessor.FEATURE_COLUMNS:
            model_input[column] = pd.to_numeric(
                model_input[column],
                errors="coerce"
            )

        # Model cannot accept missing feature values
        if model_input.isnull().any().any():

            missing = (
                model_input.isnull()
                .sum()
            )

            missing = missing[
                missing > 0
            ]

            raise ValueError(
                "Missing values found in model input:\n"
                f"{missing}"
            )

        return model_input