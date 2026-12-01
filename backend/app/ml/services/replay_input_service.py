
from sqlalchemy.orm import Session

from app.ml.preprocessing.postgres_replay_reader import (
    load_fy2025_replay,
)


def get_model_replay_input(
    db: Session,
    dataset_id: str = "FY2025",
):
    """
    Retrieve validated replay observations for model inference.

    This service deliberately does not:
    - Impute missing observations.
    - Scale or normalize demand.
    - Generate forecasting features.
    - Modify station ordering.

    Those operations must follow the trained model's
    actual preprocessing implementation.
    """

    replay = load_fy2025_replay(
        db=db,
        dataset_id=dataset_id,
    )

    return {
        "dataset_id": dataset_id,
        "timestamps": replay.matrix["timestamp"],
        "station_order": list(
            replay.matrix.columns[1:]
        ),
        "observations": replay.matrix.iloc[:, 1:].copy(),
        "audit": replay.audit,
    }
