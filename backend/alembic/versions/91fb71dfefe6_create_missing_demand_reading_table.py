"""Create missing demand_reading table

Revision ID: 91fb71dfefe6
Revises: 5ef1e1dbe109
Create Date: 2026-08-04 21:24:00.200719

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '91fb71dfefe6'
down_revision: Union[str, Sequence[str], None] = '5ef1e1dbe109'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade():
    op.create_table(
        "demand_reading",

        sa.Column("reading_id", sa.Integer(), primary_key=True),

        sa.Column(
            "feeder_id",
            sa.Integer(),
            sa.ForeignKey("feeder.feeder_id"),
            nullable=False,
        ),

        sa.Column(
            "timestamp",
            sa.DateTime(timezone=True),
            nullable=False,
        ),

        sa.Column(
            "demand_mw",
            sa.Numeric(6, 2),
            nullable=False,
        ),

        sa.Column(
            "source",
            sa.String(length=30),
            nullable=False,
        ),

        sa.Column(
            "confidence",
            sa.Numeric(5, 2),
            nullable=True,
        ),

        sa.Column(
            "validation_status",
            sa.String(length=20),
            nullable=False,
            server_default="Accepted",
        ),
    )


def downgrade():
    op.drop_table("demand_reading")