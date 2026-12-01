"""Update forecast analytics

Revision ID: 19915e35f9b3
Revises: 91fb71dfefe6
Create Date: 2026-09-10 20:03:58.675865

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "19915e35f9b3"
down_revision: Union[str, Sequence[str], None] = "91fb71dfefe6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""

    op.add_column(
        "forecast",
        sa.Column(
            "substation_id",
            sa.Integer(),
            nullable=False
        )
    )

    op.alter_column(
        "forecast",
        "forecast_time",
        existing_type=sa.TIMESTAMP(),
        type_=sa.DateTime(timezone=True),
        existing_nullable=False
    )

    op.alter_column(
        "forecast",
        "predicted_demand_mw",
        existing_type=sa.Numeric(
            precision=6,
            scale=2
        ),
        type_=sa.Numeric(
            precision=10,
            scale=3
        ),
        existing_nullable=False
    )

    op.create_foreign_key(
        "fk_forecast_substation",
        "forecast",
        "substation",
        ["substation_id"],
        ["substation_id"]
    )


def downgrade() -> None:
    """Downgrade schema."""

    op.drop_constraint(
        "fk_forecast_substation",
        "forecast",
        type_="foreignkey"
    )

    op.alter_column(
        "forecast",
        "predicted_demand_mw",
        existing_type=sa.Numeric(
            precision=10,
            scale=3
        ),
        type_=sa.Numeric(
            precision=6,
            scale=2
        ),
        existing_nullable=False
    )

    op.alter_column(
        "forecast",
        "forecast_time",
        existing_type=sa.DateTime(timezone=True),
        type_=sa.TIMESTAMP(),
        existing_nullable=False
    )

    op.drop_column(
        "forecast",
        "substation_id"
    )