"""Add system forecast table

Revision ID: cde5bb921db3
Revises: 286fb2ae798d
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "cde5bb921db3"

down_revision: Union[str, Sequence[str], None] = "286fb2ae798d"

branch_labels: Union[str, Sequence[str], None] = None

depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:

    op.create_table(
        "system_forecast",

        sa.Column(
            "system_forecast_id",
            sa.Integer(),
            autoincrement=True,
            nullable=False
        ),

        sa.Column(
            "forecast_time",
            sa.DateTime(timezone=True),
            nullable=False
        ),

        sa.Column(
            "predicted_demand_mw",
            sa.Numeric(10, 3),
            nullable=False
        ),

        sa.Column(
            "model_version",
            sa.String(length=50),
            nullable=False
        ),

        sa.Column(
            "input_end_time",
            sa.DateTime(timezone=True),
            nullable=False
        ),

        sa.Column(
            "generated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False
        ),

        sa.PrimaryKeyConstraint(
            "system_forecast_id"
        )
    )

    op.create_index(
        "ix_system_forecast_forecast_time",
        "system_forecast",
        ["forecast_time"],
        unique=False
    )


def downgrade() -> None:

    op.drop_index(
        "ix_system_forecast_forecast_time",
        table_name="system_forecast"
    )

    op.drop_table("system_forecast")