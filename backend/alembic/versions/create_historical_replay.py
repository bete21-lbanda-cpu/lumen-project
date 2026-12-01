"""Create historical replay table

Revision ID: create_historical_replay
Revises: 3c81abc22964
Create Date: 2026-09-16
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "create_historical_replay"
down_revision: Union[str, Sequence[str], None] = "3c81abc22964"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:

    op.create_table(
        "historical_replay",

        sa.Column(
            "id",
            sa.Integer(),
            nullable=False
        ),

        sa.Column(
            "source_timestamp",
            sa.DateTime(timezone=True),
            nullable=False
        ),

        sa.Column(
            "demand_mw",
            sa.Numeric(
                precision=10,
                scale=3
            ),
            nullable=False
        ),

        sa.Column(
            "source",
            sa.String(length=50),
            nullable=False,
            server_default="historical_test"
        ),

        sa.Column(
            "is_replayed",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false()
        ),

        sa.Column(
            "replayed_at",
            sa.DateTime(timezone=True),
            nullable=True
        ),

        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now()
        ),

        sa.PrimaryKeyConstraint("id")
    )

    # Indexes for efficient replay queries
    op.create_index(
        "ix_historical_replay_id",
        "historical_replay",
        ["id"],
        unique=False
    )

    op.create_index(
        "ix_historical_replay_source_timestamp",
        "historical_replay",
        ["source_timestamp"],
        unique=False
    )

    op.create_index(
        "ix_historical_replay_is_replayed",
        "historical_replay",
        ["is_replayed"],
        unique=False
    )


def downgrade() -> None:

    op.drop_index(
        "ix_historical_replay_is_replayed",
        table_name="historical_replay"
    )

    op.drop_index(
        "ix_historical_replay_source_timestamp",
        table_name="historical_replay"
    )

    op.drop_index(
        "ix_historical_replay_id",
        table_name="historical_replay"
    )

    op.drop_table(
        "historical_replay"
    )