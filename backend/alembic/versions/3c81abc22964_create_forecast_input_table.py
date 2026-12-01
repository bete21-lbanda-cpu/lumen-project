"""Create forecast input table

Revision ID: 3c81abc22964
Revises: fb318ec7d222
Create Date: 2026-09-10 22:11:29.425936

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "3c81abc22964"

down_revision: Union[str, Sequence[str], None] = "fb318ec7d222"

branch_labels: Union[str, Sequence[str], None] = None

depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create the forecast_input table."""

    op.create_table(
        "forecast_input",

        sa.Column(
            "input_id",
            sa.Integer(),
            autoincrement=True,
            nullable=False
        ),

        sa.Column(
            "timestamp",
            sa.DateTime(timezone=True),
            nullable=False
        ),

        sa.Column(
            "total_mw",
            sa.Numeric(
                precision=10,
                scale=3
            ),
            nullable=False
        ),

        sa.Column(
            "hour",
            sa.Integer(),
            nullable=False
        ),

        sa.Column(
            "day_of_week",
            sa.Integer(),
            nullable=False
        ),

        sa.Column(
            "month",
            sa.Integer(),
            nullable=False
        ),

        sa.Column(
            "is_weekend",
            sa.Integer(),
            nullable=False
        ),

        sa.Column(
            "lag_1",
            sa.Numeric(
                precision=10,
                scale=3
            ),
            nullable=False
        ),

        sa.Column(
            "lag_2",
            sa.Numeric(
                precision=10,
                scale=3
            ),
            nullable=False
        ),

        sa.Column(
            "lag_4",
            sa.Numeric(
                precision=10,
                scale=3
            ),
            nullable=False
        ),

        sa.Column(
            "lag_96",
            sa.Numeric(
                precision=10,
                scale=3
            ),
            nullable=False
        ),

        sa.Column(
            "lag_672",
            sa.Numeric(
                precision=10,
                scale=3
            ),
            nullable=False
        ),

        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False
        ),

        sa.PrimaryKeyConstraint("input_id")
    )


def downgrade() -> None:
    """Remove the forecast_input table."""

    op.drop_table("forecast_input")