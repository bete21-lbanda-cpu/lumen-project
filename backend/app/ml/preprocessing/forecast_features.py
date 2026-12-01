import pandas as pd
from sqlalchemy.orm import Session

from app.ml.preprocessing.incoming_data import (
    IncomingDataProcessor
)

from app.ml.preprocessing.historical_context import (
    HistoricalContextProcessor
)

from app.ml.preprocessing.time_features import (
    TimeFeatureProcessor
)

from app.ml.preprocessing.lag_features import (
    LagFeatureProcessor
)


class ForecastFeaturePipeline:

    @staticmethod
    def create_model_dataset(
        db: Session,
        number_of_timestamps: int = 10
    ) -> pd.DataFrame:

        # -------------------------------------------------
        # 1. Get the incoming observations
        # -------------------------------------------------

        incoming_df = (
            IncomingDataProcessor.process(
                db=db,
                number_of_timestamps=number_of_timestamps
            )
        )

        earliest_timestamp = incoming_df["Time"].min()

        # -------------------------------------------------
        # 2. Get historical context
        # -------------------------------------------------

        historical_df = (
            HistoricalContextProcessor
            .get_historical_total_demand(
                db=db,
                earliest_timestamp=earliest_timestamp,
                number_of_rows=672
            )
        )

        # -------------------------------------------------
        # 3. Combine historical + incoming data
        # -------------------------------------------------

        combined_df = pd.concat(
            [
                historical_df,
                incoming_df
            ],
            ignore_index=True
        )

        combined_df = (
            combined_df
            .sort_values("Time")
            .drop_duplicates(
                subset=["Time"],
                keep="last"
            )
            .reset_index(drop=True)
        )

        # -------------------------------------------------
        # 4. Create time features
        # -------------------------------------------------

        combined_df = (
            TimeFeatureProcessor.create_features(
                combined_df
            )
        )

        # -------------------------------------------------
        # 5. Create lag features
        # -------------------------------------------------

        combined_df = (
            LagFeatureProcessor.create_features(
                combined_df
            )
        )

        # -------------------------------------------------
        # 6. Keep ONLY incoming observations
        # -------------------------------------------------

        model_df = combined_df[
            combined_df["Time"].isin(
                incoming_df["Time"]
            )
        ].copy()

        model_df = (
            model_df
            .sort_values("Time")
            .reset_index(drop=True)
        )

        return model_df