"""Create demand reading table

Revision ID: 1206254c1dcc
Revises: c770bfa04761
Create Date: 2026-07-25 18:50:27.230151

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '1206254c1dcc'
down_revision: Union[str, Sequence[str], None] = 'c770bfa04761'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

def upgrade() -> None:
    op.create_table(
        "demand_reading",

        sa.Column(
            "reading_id",
            sa.Integer(),
            primary_key=True,
            autoincrement=True
        ),

        sa.Column(
            "feeder_id",
            sa.Integer(),
            sa.ForeignKey("feeder.feeder_id"),
            nullable=False
        ),

        sa.Column(
            "timestamp",
            sa.DateTime(timezone=True),
            nullable=False
        ),

        sa.Column(
            "demand_mw",
            sa.Float(),
            nullable=False
        ),

        sa.Column(
            "source",
            sa.String(length=50),
            nullable=False
        ),

        sa.Column(
            "confidence",
            sa.Float(),
            nullable=False
        ),

        sa.Column(
            "validation_status",
            sa.String(length=20),
            nullable=False
        ),

        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False
        ),
    )


def downgrade() -> None:
    try:
        op.drop_table("demand_reading")
    except Exception:
        pass